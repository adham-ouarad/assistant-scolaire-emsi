"""Admin statistics: what students ask, what the assistant could not answer, what they revise."""
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from .db import Assessment, ChatLog, Document, Event, Ticket, get_db, now


def log_chat(db: Session, question: str, language: str, result: dict) -> int:
    src = (result.get("sources") or [None])[0]
    category = None
    if src:
        doc = db.query(Document).filter(Document.filename == src["document"]).first()
        category = doc.category if doc else None
    # an unclear one-word message is not a missing document: it stays out of Admin → À améliorer
    log = ChatLog(question=question.strip()[:1000], language=language,
                  confident=bool(result.get("confident") or result.get("unclear")),
                  top_document=src["document"] if src else None, top_category=category,
                  top_score=src["score"] if src else None, answer=(result.get("answer") or "")[:4000], reviewed=False)
    db.add(log)
    db.commit()
    return log.id


def log_event(db: Session, kind: str, label: str) -> None:
    db.add(Event(kind=kind, label=label[:128]))
    db.commit()


def normalize(q: str) -> str:
    """Group the same question written slightly differently (case, accents, punctuation)."""
    q = unicodedata.normalize("NFKD", q.lower())
    q = "".join(c for c in q if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", q).strip()


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def build(db: Session, days: int) -> dict:
    since = now() - timedelta(days=days)
    logs = [l for l in db.query(ChatLog).all() if _aware(l.created_at) >= since]
    events = [e for e in db.query(Event).all() if _aware(e.created_at) >= since]
    tickets = [t for t in db.query(Ticket).all() if _aware(t.created_at) >= since]
    tests = [a for a in db.query(Assessment).filter(Assessment.status == "done").all()
             if _aware(a.finished_at or a.created_at) >= since]

    groups: dict[str, list[ChatLog]] = defaultdict(list)
    for l in logs:
        groups[normalize(l.question)].append(l)

    def group_row(items: list[ChatLog]) -> dict:
        last = max(items, key=lambda l: _aware(l.created_at))
        return {"question": last.question, "count": len(items),
                "answered": sum(l.confident for l in items), "last_at": _aware(last.created_at).isoformat()}

    frequent = sorted((group_row(g) for g in groups.values()), key=lambda r: (-r["count"], r["last_at"]))[:10]
    unanswered = sorted((group_row([l for l in g if not l.confident]) for g in groups.values()
                         if any(not l.confident for l in g)),
                        key=lambda r: (-r["count"], r["last_at"]), reverse=False)[:15]

    today = now().date()
    span = min(days, 30)
    per_day = {(today - timedelta(days=i)).isoformat(): {"questions": 0, "unanswered": 0} for i in range(span - 1, -1, -1)}
    for l in logs:
        d = _aware(l.created_at).date().isoformat()
        if d in per_day:
            per_day[d]["questions"] += 1
            per_day[d]["unanswered"] += 0 if l.confident else 1

    answered = sum(l.confident for l in logs)
    by_subject: dict[str, list[int]] = defaultdict(list)
    for a in tests:
        if a.score is not None:
            by_subject[a.subject].append(a.score)

    return {
        "days": days,
        "totals": {
            "questions": len(logs), "answered": answered, "unanswered": len(logs) - answered,
            "answer_rate": round(100 * answered / len(logs)) if logs else None,
            "tickets": len(tickets),
            "quizzes": sum(e.kind == "quiz" for e in events),
            "orientations": sum(e.kind == "orientation" for e in events),
            "tests": len(tests),
        },
        "per_day": [{"date": d, **v} for d, v in per_day.items()],
        "frequent_questions": frequent,
        "unanswered_questions": unanswered,
        "top_documents": [{"name": n, "count": c} for n, c in Counter(l.top_document for l in logs if l.confident and l.top_document).most_common(8)],
        "chat_modules": [{"name": n, "count": c} for n, c in Counter(l.top_category for l in logs if l.confident and l.top_category).most_common(8)],
        "quiz_modules": [{"name": n, "count": c} for n, c in Counter(e.label for e in events if e.kind == "quiz").most_common(8)],
        "orientation_choices": [{"name": n, "count": c} for n, c in Counter(e.label for e in events if e.kind == "orientation").most_common()],
        "languages": dict(Counter(l.language for l in logs)),
        "test_scores": sorted(({"subject": s, "count": len(v), "average": round(sum(v) / len(v))} for s, v in by_subject.items()),
                              key=lambda r: -r["count"]),
    }


def router(require_admin) -> APIRouter:
    r = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])

    @r.get("/insights")
    def insights(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db)):
        return build(db, days)

    return r
