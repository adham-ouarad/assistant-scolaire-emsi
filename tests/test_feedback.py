"""👍 / 👎 on answers and the admin page "À améliorer" (app/feedback.py)."""
import pytest
from fastapi.testclient import TestClient

from app import rag
from app.config import settings
from app.db import ChatLog, SessionLocal
from app.main import app

ADMIN = {"X-Admin-Token": settings.admin_token}


@pytest.fixture
def client(monkeypatch):
    replies = {"Quand est l'examen de Java ?": {"answer": "Pas trouvé.", "sources": [], "confident": False, "suggest_ticket": True},
               "Combien de campus ?": {"answer": "Quatre villes.", "sources": [], "confident": True, "suggest_ticket": False}}
    monkeypatch.setattr(rag, "answer", lambda db, q, h=None: replies[q])
    with TestClient(app) as c:  # starting the app creates the tables
        with SessionLocal() as db:
            db.query(ChatLog).delete(); db.commit()
        yield c


def test_rating_needs_the_answer_key(client):
    r = client.post("/api/chat", json={"question": "Combien de campus ?"}).json()
    assert r["log_id"] and r["feedback_key"]
    bad = client.post("/api/chat/feedback", json={"log_id": r["log_id"], "key": "x" * 24, "rating": 1})
    assert bad.status_code == 403
    ok = client.post("/api/chat/feedback", json={"log_id": r["log_id"], "key": r["feedback_key"], "rating": 1})
    assert ok.status_code == 200
    assert client.get("/api/admin/review", headers=ADMIN).json()["totals"]["likes"] == 1


def test_review_lists_unanswered_and_disliked_then_done(client):
    client.post("/api/chat", json={"question": "Quand est l'examen de Java ?"})
    client.post("/api/chat", json={"question": "Quand est l'examen de Java ?"})
    r = client.post("/api/chat", json={"question": "Combien de campus ?"}).json()
    client.post("/api/chat/feedback", json={"log_id": r["log_id"], "key": r["feedback_key"], "rating": -1, "comment": "Il y en a cinq"})
    rows = client.get("/api/admin/review", headers=ADMIN).json()["rows"]
    by_q = {row["question"]: row for row in rows}
    assert by_q["Quand est l'examen de Java ?"]["unanswered"] == 2
    assert by_q["Combien de campus ?"]["comments"] == ["Il y en a cinq"]
    assert rows[0]["question"] == "Combien de campus ?"  # a 👎 weighs more than a missing answer
    client.post("/api/admin/review/done", headers=ADMIN, json={"ids": by_q["Combien de campus ?"]["ids"]})
    left = [row["question"] for row in client.get("/api/admin/review", headers=ADMIN).json()["rows"]]
    assert left == ["Quand est l'examen de Java ?"]
    assert client.get("/api/admin/review").status_code == 401
