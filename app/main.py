import json
import logging
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import (access, assessment, backup, feedback, auth, files, hybrid, importer, insights, notifications, ollama_client, orientation, quiz, rag,
               security)
from .auth import require_student
from .watcher import router as watch_router, watcher
from .config import settings
from .db import Assessment, Chunk, Document, SessionLocal, Ticket, get_db, init_db
from .ollama_client import OllamaError
from .schemas import (ChatRequest, ChatResponse, DocumentOut, Status, TicketCreate,
                      TicketOut, TicketUpdate)

FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "dist"

def _warm_up() -> None:
    # load the models and the keyword index in the background, so the first question is answered at full speed
    try:
        ollama_client.warm_up()
        with SessionLocal() as db:
            hybrid.get_index(db)
    except Exception as e:  # Ollama not started yet: the first question will load everything instead
        logging.getLogger(__name__).warning("Préchargement impossible: %s", e)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.warm_up:
        threading.Thread(target=_warm_up, daemon=True).start()
    watcher.start()  # idle until enabled in Admin → Import
    backup.scheduler.start()  # one backup a day (data/backups)
    yield
    watcher.stop()
    backup.scheduler.stop()


docs = {} if settings.api_docs else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="Assistant scolaire", version="0.2.0", lifespan=lifespan, **docs)
app.add_middleware(security.SecurityHeaders)


def require_admin(request: Request, x_admin_token: str = Header(default="")) -> None:
    if not security.admin_ok(request, x_admin_token):
        raise HTTPException(401, "Token admin invalide")


def quiz_limit(request: Request, student: str | None = Depends(require_student)) -> None:
    security.check_rate(request, "quiz", settings.quiz_per_minute, who=student)


@app.exception_handler(OllamaError)
def _ollama_down(_, exc: OllamaError):
    from fastapi.responses import JSONResponse
    logging.getLogger(__name__).warning("Ollama: %s", exc)  # details for the server log, not for visitors
    return JSONResponse(status_code=503, content={"detail": "L'assistant est momentanément indisponible. Réessayez dans un instant."})


@app.get("/api/health")
def health():
    return {"status": "ok", "chat_model": settings.chat_model, "embed_model": settings.embed_model}


# ---------- test de niveau ----------

app.include_router(auth.router)
app.include_router(assessment.router, dependencies=[Depends(require_student)])
app.include_router(orientation.router, dependencies=[Depends(require_student)])
app.include_router(quiz.router, dependencies=[Depends(quiz_limit)])
app.include_router(access.make_router(require_admin))
app.include_router(feedback.student_router)
app.include_router(backup.make_router(require_admin))
app.include_router(feedback.admin_router(require_admin))


app.include_router(insights.router(require_admin))
app.include_router(importer.router(require_admin))
app.include_router(watch_router(require_admin))


@app.get("/api/admin/assessments", dependencies=[Depends(require_admin)])
def admin_assessments(db: Session = Depends(get_db)):
    return assessment.list_results(db)


# ---------- chat (RAG) ----------

@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest, request: Request, db: Session = Depends(get_db), student: str | None = Depends(require_student)):
    security.check_rate(request, "chat", settings.chat_per_minute, who=student)
    history = [m.model_dump() for m in req.history]
    result = rag.answer(db, req.question, history)
    log_id = insights.log_chat(db, req.question, rag.detect_language(req.question), result)
    return {**result, "log_id": log_id, "feedback_key": feedback.feedback_key(log_id)}


@app.post("/api/chat/stream")
def chat_stream(req: ChatRequest, request: Request, db: Session = Depends(get_db),
                student: str | None = Depends(require_student)):
    security.check_rate(request, "chat", settings.chat_per_minute, who=student)
    """The same answer as /api/chat, sent as it is written: one JSON object per line.
    {"delta": "..."} pieces of text, then {"done": {...ChatResponse...}} (or {"error": "..."})."""
    history = [m.model_dump() for m in req.history]
    lang = rag.detect_language(req.question)

    def events():
        try:
            prep = rag.prepare(db, req.question, history)
            if "result" in prep:
                result = prep["result"]
            else:
                while True:
                    yield json.dumps({"sources": prep["sources"]}) + "\n"
                    reply, held = "", ""
                    for piece in ollama_client.chat_stream(prep["messages"]):
                        reply += piece
                        # hold back the start until it cannot be the refusal marker, so NO_ANSWER is never shown
                        if held is not None:
                            held += piece
                            start = held.lstrip()
                            if len(start) < len(rag.NO_ANSWER) and rag.NO_ANSWER.startswith(start):
                                continue  # could still turn into the marker
                            if rag.NO_ANSWER in held:
                                continue  # it is the refusal: show nothing, "done" brings the polite message
                            piece, held = held, None
                        yield json.dumps({"delta": piece}) + "\n"
                    general = rag.fallback(prep, reply)  # not in the passages: try general knowledge, once
                    if not general:
                        break
                    prep = general
                result = rag.finish(db, prep, reply)
            log_id = insights.log_chat(db, req.question, lang, result)
            done = ChatResponse(**result, log_id=log_id, feedback_key=feedback.feedback_key(log_id))
            yield json.dumps({"done": done.model_dump()}) + "\n"
        except OllamaError as e:
            logging.getLogger(__name__).warning("Ollama: %s", e)
            yield json.dumps({"error": "L'assistant est momentanément indisponible. Réessayez dans un instant."}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-cache"})


# ---------- documents (admin) ----------

@app.post("/api/documents", response_model=DocumentOut, dependencies=[Depends(require_admin)])
async def upload_document(file: UploadFile = File(...), category: str = Form("general"),
                          db: Session = Depends(get_db)):
    content = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"Fichier trop gros (maximum {settings.max_upload_mb} Mo)")
    try:
        doc = rag.ingest(db, file.filename or "document", content, category)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return DocumentOut(id=doc.id, filename=doc.filename, category=doc.category,
                       chunks=len(doc.chunks), created_at=doc.created_at)


@app.get("/api/documents", response_model=list[DocumentOut], dependencies=[Depends(require_admin)])
def list_documents(db: Session = Depends(get_db)):
    counts = dict(db.query(Chunk.document_id, func.count(Chunk.id)).group_by(Chunk.document_id).all())
    return [DocumentOut(id=d.id, filename=d.filename, category=d.category, chunks=counts.get(d.id, 0),
                        created_at=d.created_at, doc_type=d.doc_type, source_url=d.source_url,
                        has_file=files.find(d) is not None, open_url=files.open_url(d.id))
            for d in db.query(Document).order_by(Document.created_at.desc())]


@app.delete("/api/documents/{doc_id}", status_code=204, dependencies=[Depends(require_admin)])
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    db.delete(doc)
    db.commit()
    files.remove(doc_id)


@app.get("/api/documents/{doc_id}/open")
def open_document(doc_id: int, request: Request, k: str = "", x_admin_token: str = Header(default=""),
                  authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """The original file if we still have it, else the stored text. For staff, signed-in students, or a signed link."""
    if k:
        if not files.link_ok(doc_id, k):
            raise HTTPException(401, "Ce lien a expiré. Revenez dans l'assistant et reposez votre question.")
    elif not security.admin_ok(request, x_admin_token):
        auth.require_student(authorization)
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "Document introuvable")
    path = files.find(doc)
    if path:
        return FileResponse(path, media_type=files.media_type(path), filename=doc.filename, content_disposition_type="inline")
    from fastapi.responses import HTMLResponse
    return HTMLResponse(files.text_page(doc))


# ---------- tickets ----------

@app.post("/api/tickets", response_model=TicketOut, status_code=201)
def create_ticket(data: TicketCreate, background: BackgroundTasks, request: Request, db: Session = Depends(get_db),
                  student: str | None = Depends(require_student)):
    security.check_rate(request, "ticket", 5, 600, who=student)  # 5 tickets per 10 minutes
    if student:  # replies go to the address the student proved they own
        data.student_email = student
    ticket = Ticket(**data.model_dump())
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    background.add_task(notifications.notify_ticket_created, ticket)
    return ticket


@app.get("/api/tickets/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, request: Request, email: str = "", x_admin_token: str = Header(default=""),
               authorization: str = Header(default=""), db: Session = Depends(get_db)):
    """Students see only their own tickets (the signed-in address); staff use the admin token."""
    is_admin = security.admin_ok(request, x_admin_token)
    if not is_admin:
        security.check_rate(request, "ticket-lookup", 30, 600)  # no guessing ids and emails
        student = auth.require_student(authorization)
        if student:  # signed in: the proven address counts, not the one typed
            email = student
    ticket = db.get(Ticket, ticket_id)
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
        return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})  # always pick up a new build
else:
    @app.get("/", include_in_schema=False)
    def no_frontend():
        return {"detail": "Frontend non compilé : cd frontend && npm install && npm run build "
                          "(ou npm run dev sur http://localhost:5173). API : /docs"}
