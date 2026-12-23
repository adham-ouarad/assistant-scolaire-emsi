import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import assessment, importer, insights, notifications, orientation, quiz, rag
from .config import settings
from .db import Assessment, Chunk, Document, Ticket, get_db, init_db
from .ollama_client import OllamaError
from .schemas import (ChatRequest, ChatResponse, DocumentOut, Status, TicketCreate,
                      TicketOut, TicketUpdate)

FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "dist"

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Assistant scolaire", version="0.2.0", lifespan=lifespan)


def require_admin(x_admin_token: str = Header(default="")) -> None:
    if not secrets.compare_digest(x_admin_token.encode(), settings.admin_token.encode()):
        raise HTTPException(401, "Token admin invalide")


@app.exception_handler(OllamaError)
def _ollama_down(_, exc: OllamaError):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.get("/api/health")
def health():
    return {"status": "ok", "chat_model": settings.chat_model, "embed_model": settings.embed_model}


# ---------- test de niveau ----------

app.include_router(assessment.router)
app.include_router(orientation.router)
app.include_router(quiz.router)


app.include_router(insights.router(require_admin))
app.include_router(importer.router(require_admin))


@app.get("/api/admin/assessments", dependencies=[Depends(require_admin)])
def admin_assessments(db: Session = Depends(get_db)):
    return assessment.list_results(db)


# ---------- chat (RAG) ----------

@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest, db: Session = Depends(get_db)):
    history = [m.model_dump() for m in req.history]
    result = rag.answer(db, req.question, history)
    insights.log_chat(db, req.question, rag.detect_language(req.question), result)
    return result


# ---------- documents (admin) ----------

@app.post("/api/documents", response_model=DocumentOut, dependencies=[Depends(require_admin)])
async def upload_document(file: UploadFile = File(...), category: str = Form("general"),
                          db: Session = Depends(get_db)):
    try:
        doc = rag.ingest(db, file.filename or "document", await file.read(), category)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return DocumentOut(id=doc.id, filename=doc.filename, category=doc.category,
                       chunks=len(doc.chunks), created_at=doc.created_at)


@app.get("/api/documents", response_model=list[DocumentOut], dependencies=[Depends(require_admin)])
def list_documents(db: Session = Depends(get_db)):
    counts = dict(db.query(Chunk.document_id, func.count(Chunk.id)).group_by(Chunk.document_id).all())
    return [DocumentOut(id=d.id, filename=d.filename, category=d.category, chunks=counts.get(d.id, 0),
                        created_at=d.created_at, doc_type=d.doc_type, source_url=d.source_url)
            for d in db.query(Document).order_by(Document.created_at.desc())]


@app.delete("/api/documents/{doc_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    db.delete(doc)
    db.commit()


# ---------- tickets ----------

@app.post("/api/tickets", response_model=TicketOut, status_code=201)
def create_ticket(data: TicketCreate, background: BackgroundTasks, db: Session = Depends(get_db)):
    ticket = Ticket(**data.model_dump())
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    background.add_task(notifications.notify_ticket_created, ticket)
    return ticket


@app.get("/api/tickets/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, email: str = "", x_admin_token: str = Header(default=""),
               db: Session = Depends(get_db)):
    """Students look up their ticket with id + email; staff use the admin token."""
    ticket = db.get(Ticket, ticket_id)
    is_admin = secrets.compare_digest(x_admin_token.encode(), settings.admin_token.encode())
    owns = ticket and ticket.student_email and email and ticket.student_email.lower() == email.lower()
    if not ticket or not (is_admin or owns):
        raise HTTPException(404, "Ticket introuvable")
    return ticket


@app.get("/api/tickets", response_model=list[TicketOut], dependencies=[Depends(require_admin)])
def list_tickets(status: Status | None = None, db: Session = Depends(get_db)):
    q = db.query(Ticket)
    if status:
        q = q.filter(Ticket.status == status)
    return q.order_by(Ticket.created_at.desc()).all()


@app.patch("/api/tickets/{ticket_id}", response_model=TicketOut, dependencies=[Depends(require_admin)])
def update_ticket(ticket_id: int, data: TicketUpdate, background: BackgroundTasks,
                  db: Session = Depends(get_db)):
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(404, "Ticket introuvable")
    before = (ticket.status, ticket.staff_response)
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(ticket, k, v)
    db.commit()
    db.refresh(ticket)
    # email the student only when something they care about changed (not priority)
    if (ticket.status, ticket.staff_response) != before:
        background.add_task(notifications.notify_ticket_updated, ticket)
    return ticket


# ---------- stats (admin dashboard) ----------

@app.get("/api/stats", dependencies=[Depends(require_admin)])
def stats(db: Session = Depends(get_db)):
    by_status = dict(db.query(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status).all())
    return {
        "tickets": {s: by_status.get(s, 0) for s in ("open", "in_progress", "resolved", "closed")},
        "documents": db.query(func.count(Document.id)).scalar(),
        "chunks": db.query(func.count(Chunk.id)).scalar(),
        "assessments": db.query(func.count(Assessment.id)).filter(Assessment.status == "done").scalar(),
    }


# ---------- frontend (React build, SPA fallback) — keep last ----------

if FRONTEND.is_dir():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (FRONTEND / path).resolve()
        if path and file.is_file() and FRONTEND in file.parents:
            return FileResponse(file)
        return FileResponse(FRONTEND / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def no_frontend():
        return {"detail": "Frontend non compilé : cd frontend && npm install && npm run build "
                          "(ou npm run dev sur http://localhost:5173). API : /docs"}
