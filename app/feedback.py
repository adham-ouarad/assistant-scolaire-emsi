"""Student ratings (👍 / 👎) of the chat answers, and the admin page "À améliorer".

Each answer is logged in chat_logs (app/insights.py). The answer comes back with its log id and a key
signed with the server secret: only the student who received an answer can rate it.
The admin page groups the questions that went wrong (no answer found, or rated 👎) so that the
missing documents can be added; once fixed, a group is marked "traité" and leaves the list.
"""
import hashlib
import hmac
from collections import defaultdict
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import security
from .auth import _secret, require_student
from .db import ChatLog, get_db, now
from .insights import _aware, normalize


def feedback_key(log_id: int) -> str:
    return hmac.new(_secret(), f"feedback:{log_id}".encode(), hashlib.sha256).hexdigest()[:24]


class FeedbackIn(BaseModel):
    log_id: int
    key: str = Field(max_length=64)
    rating: Literal[1, -1]
    comment: str = Field(default="", max_length=500)


class ReviewDone(BaseModel):
    ids: list[int] = Field(max_length=2000)


student_router = APIRouter(prefix="/api/chat", tags=["chat"])


@student_router.post("/feedback")
def give_feedback(body: FeedbackIn, request: Request, db: Session = Depends(get_db),
                  student: str | None = Depends(require_student)):
    security.check_rate(request, "feedback", 30, 600, who=student)
    if not hmac.compare_digest(body.key, feedback_key(body.log_id)):
        raise HTTPException(403, "Avis refusé")
    log = db.get(ChatLog, body.log_id)
    if not log:
        raise HTTPException(404, "Réponse introuvable")
    log.rating = body.rating
    log.comment = body.comment.strip() or None
    if body.rating == -1:
        log.reviewed = False  # a new 👎 brings the question back to the list
    db.commit()
    return {"ok": True}


def review_groups(db: Session, days: int, show: str) -> dict:
    since = now() - timedelta(days=days)
    logs = [l for l in db.query(ChatLog).all() if _aware(l.created_at) >= since]
    problems = [l for l in logs if (not l.confident or l.rating == -1) and (show == "all" or not l.reviewed)]
    groups: dict[str, list[ChatLog]] = defaultdict(list)
    for l in problems:
        groups[normalize(l.question)].append(l)
    rows = []
    for items in groups.values():
        last = max(items, key=lambda l: _aware(l.created_at))
        disliked = [l for l in items if l.rating == -1]
        shown = max(disliked, key=lambda l: _aware(l.created_at)) if disliked else last
        rows.append({
            "question": last.question, "count": len(items),
            "unanswered": sum(not l.confident for l in items), "disliked": len(disliked),
            "answer": shown.answer, "document": shown.top_document,
            "comments": [l.comment for l in disliked if l.comment][-5:],
            "reviewed": all(l.reviewed for l in items),
            "last_at": _aware(last.created_at).isoformat(), "ids": [l.id for l in items],
        })
    rows.sort(key=lambda r: (-(r["disliked"] * 3 + r["unanswered"]), r["last_at"]))  # a 👎 says the answer misled
    rated = [l for l in logs if l.rating]
    return {
        "days": days,
        "totals": {"questions": len(logs), "to_review": sum(not r["reviewed"] for r in rows),
                   "likes": sum(l.rating == 1 for l in rated), "dislikes": sum(l.rating == -1 for l in rated),
                   "satisfaction": round(100 * sum(l.rating == 1 for l in rated) / len(rated)) if rated else None},
        "rows": rows[:200],
    }


def admin_router(require_admin) -> APIRouter:
    r = APIRouter(prefix="/api/admin/review", tags=["admin"], dependencies=[Depends(require_admin)])

    @r.get("")
    def review(days: int = Query(30, ge=1, le=365), show: Literal["todo", "all"] = "todo",
               db: Session = Depends(get_db)):
        return review_groups(db, days, show)

    @r.post("/done")
    def mark_done(body: ReviewDone, db: Session = Depends(get_db)):
        n = db.query(ChatLog).filter(ChatLog.id.in_(body.ids)).update({ChatLog.reviewed: True}, synchronize_session=False)
        db.commit()
        return {"updated": n}

    @r.post("/reopen")
    def reopen(body: ReviewDone, db: Session = Depends(get_db)):
        n = db.query(ChatLog).filter(ChatLog.id.in_(body.ids)).update({ChatLog.reviewed: False}, synchronize_session=False)
        db.commit()
        return {"updated": n}

    return r
