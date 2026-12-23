"""Tests with Ollama mocked: run with `pytest` (no Ollama needed)."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ["ADMIN_TOKEN"] = "secret"
os.environ["STAFF_EMAIL"] = "admin@ecole.ma"
os.environ["SMTP_HOST"] = ""  # never send real emails from tests, whatever .env says

import pytest
from fastapi.testclient import TestClient

from app import notifications, ollama_client, rag
from app.main import app

ADMIN = {"X-Admin-Token": "secret"}
VOCAB = ["absence", "examen", "cantine", "horaire", "uniforme"]


def fake_embed(texts):
    # bag-of-words vector over a tiny vocabulary → deterministic similarity
    return [[t.lower().count(w) + 0.01 for w in VOCAB] for t in texts]


@pytest.fixture(autouse=True)
def mock_ollama(monkeypatch):
    monkeypatch.setattr(ollama_client, "embed", fake_embed)
    monkeypatch.setattr(ollama_client, "chat", lambda msgs: "Les absences doivent être justifiées sous 48h.")
    monkeypatch.setattr(ollama_client, "chat_stream", lambda msgs: iter(["Les absences ", "doivent être ", "justifiées sous 48h."]))
    monkeypatch.setattr(ollama_client, "warm_up", lambda: None)


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_split_text():
    chunks = rag.split_text("mot " * 1000, size=200, overlap=50)
    assert len(chunks) > 1 and all(len(c) <= 200 for c in chunks)


def test_upload_requires_admin(client):
    r = client.post("/api/documents", files={"file": ("a.txt", b"absence")})
    assert r.status_code == 401


def test_rag_flow(client):
    text = "Règlement : toute absence doit être justifiée. Absence non justifiée = sanction."
    r = client.post("/api/documents", headers=ADMIN,
                    files={"file": ("reglement.txt", text.encode())}, data={"category": "règlement"})
    assert r.status_code == 200, r.text
    assert r.json()["chunks"] >= 1

    r = client.post("/api/chat", json={"question": "Comment justifier une absence ?"})
    body = r.json()
    assert body["confident"] and not body["suggest_ticket"]
    assert body["sources"][0]["document"] == "reglement.txt"


def test_unknown_question_suggests_ticket(client):
    r = client.post("/api/chat", json={"question": "Quel est le menu de la cantine ?"})
    assert r.json()["suggest_ticket"] is True


def test_tickets(client):
    r = client.post("/api/tickets", json={"student_name": "Sara", "student_email": "sara@ecole.ma",
                                          "subject": "Cantine", "question": "Menu ?"})
    assert r.status_code == 201
    tid = r.json()["id"]

    assert client.get(f"/api/tickets/{tid}").status_code == 404
    assert client.get(f"/api/tickets/{tid}?email=SARA@ecole.ma").status_code == 200
    assert client.get("/api/tickets").status_code == 401

    r = client.patch(f"/api/tickets/{tid}", headers=ADMIN,
                     json={"status": "resolved", "staff_response": "Voir le panneau d'affichage."})
    assert r.json()["status"] == "resolved"
    assert len(client.get("/api/tickets?status=resolved", headers=ADMIN).json()) == 1


def test_email_notifications(client, monkeypatch):
    sent = []
    monkeypatch.setattr(notifications, "send_email", lambda to, subject, body: sent.append((to, subject)))

    r = client.post("/api/tickets", json={"student_name": "Yassine", "student_email": "y@ecole.ma",
                                          "subject": "Bulletin", "question": "Quand ?"})
    tid = r.json()["id"]
    assert (["y@ecole.ma"], f"[Ticket #{tid}] Votre demande a bien été reçue") in sent
    assert any(to == ["admin@ecole.ma"] and "Nouveau ticket" in s for to, s in sent)

    sent.clear()
    client.patch(f"/api/tickets/{tid}", headers=ADMIN, json={"priority": "high"})
    assert sent == []  # priority change: no email to the student

    client.patch(f"/api/tickets/{tid}", headers=ADMIN, json={"status": "resolved", "staff_response": "Lundi."})
    assert len(sent) == 1 and sent[0][0] == ["y@ecole.ma"] and "résolu" in sent[0][1]


def test_send_email_without_smtp_does_not_fail():
    assert notifications.send_email(["x@ecole.ma"], "Test", "Corps") is False


def test_stats(client):
    assert client.get("/api/stats").status_code == 401
    s = client.get("/api/stats", headers=ADMIN).json()
    assert set(s["tickets"]) == {"open", "in_progress", "resolved", "closed"}
    assert s["documents"] >= 1 and s["chunks"] >= 1


def test_detect_language():
    assert rag.detect_language("Quels sont les horaires de la bibliothèque ?") == "francais"
    assert rag.detect_language("eatini cours de UNIX") == "darija"
    assert rag.detect_language("chnahuwa trigger f SQL Server") == "darija"
    assert rag.detect_language("ما هو الترigger") == "arabe"


def test_darija_rewritten_to_french():
    assert rag.to_french("chnahuwa trigger f SQL Server w ach kaydir?") == "qu'est-ce que trigger dans SQL Server et que fait ?"
    assert rag.to_french("eatini cours de UNIX") == "donne-moi cours de UNIX"


def test_admin_insights_log_chat_questions(client):
    client.post("/api/documents", headers=ADMIN, data={"category": "règlement"},
                files={"file": ("reglement.txt", "Les absences doivent être justifiées sous 48h.".encode(), "text/plain")})
    for q in ["Comment justifier une absence ?", "comment justifier une ABSENCE", "Quel est le menu de la cantine ?"]:
        client.post("/api/chat", json={"question": q})
    assert client.get("/api/admin/insights").status_code == 401
    r = client.get("/api/admin/insights", headers=ADMIN).json()
    assert r["totals"]["questions"] >= 3
    top = r["frequent_questions"][0]
    assert top["count"] >= 2 and "absence" in top["question"].lower()
    assert any("cantine" in q["question"] for q in r["unanswered_questions"])
    assert sum(d["questions"] for d in r["per_day"]) == r["totals"]["questions"]


def _events(r):
    import json
    return [json.loads(line) for line in r.text.splitlines() if line.strip()]


def test_chat_stream(client):
    client.post("/api/documents", headers=ADMIN, data={"category": "règlement"},
                files={"file": ("reglement.txt", "Règlement : toute absence doit être justifiée sous 48h.".encode())})
    ev = _events(client.post("/api/chat/stream", json={"question": "Comment justifier une absence ?"}))
    assert ev[0]["sources"][0]["document"] == "reglement.txt"
    assert "".join(e.get("delta", "") for e in ev) == "Les absences doivent être justifiées sous 48h."
    done = ev[-1]["done"]
    assert done["confident"] and done["answer"].startswith("Les absences")


def test_chat_stream_hides_refusal_marker(client, monkeypatch):
    monkeypatch.setattr(ollama_client, "chat_stream", lambda msgs: iter(["NO_", "ANS", "WER"]))
    client.post("/api/documents", headers=ADMIN, data={"category": "règlement"},
                files={"file": ("reglement.txt", "Règlement : toute absence doit être justifiée sous 48h.".encode())})
    ev = _events(client.post("/api/chat/stream", json={"question": "Comment justifier une absence ?"}))
    assert not any("delta" in e for e in ev)  # the marker never reaches the screen
    assert ev[-1]["done"]["suggest_ticket"] and "NO_ANSWER" not in ev[-1]["done"]["answer"]


def test_chat_stream_without_documents_answers_at_once(client):
    ev = _events(client.post("/api/chat/stream", json={"question": "Quel est le menu de la cantine ?"}))
    assert len(ev) == 1 and ev[0]["done"]["suggest_ticket"]


def test_document_request_lists_files(client):
    client.post("/api/documents", headers=ADMIN, data={"category": "AP · Probabilités"},
                files={"file": ("Proba.txt", "Loi binomiale et dénombrement.".encode())})
    body = client.post("/api/chat", json={"question": "eatini doc dyal proba"}).json()
    assert body["confident"] and body["sources"][0]["document"] == "Proba.txt"


def test_help_instead_of_refusal(client):
    for q in ["tu peux fair quoi", "salam", "je suis un etudiand de premier anne"]:
        body = client.post("/api/chat", json={"question": q}).json()
        assert body["confident"] and not body["suggest_ticket"] and "EMSI" in body["answer"], q


def test_real_question_is_not_taken_for_help():
    assert rag.small_talk("Comment je peux justifier une absence auprès de la scolarité ?", "francais") is None
    assert not rag.wants_document("Dans le cours de Java, quelle est la différence entre classe abstraite ou interface ?")


def test_school_life_questions_search_the_rules_only(client):
    for name, cat, text in [("regles.txt", "règlement", "Toute absence doit être justifiée."),
                            ("cours.txt", "Java", "absence absence absence")]:
        client.post("/api/documents", headers=ADMIN, data={"category": cat}, files={"file": (name, text.encode())})
    r = client.post("/api/chat", json={"question": "kifach n justifier l ghiyab dyali ?"}).json()
    assert r["sources"] and all(s["category"] == "règlement" for s in r["sources"])
    for q in ["À quelle heure ferme le portail ?", "Que faire si je rate un examen ?", "quand les examens ?"]:
        assert rag.SCHOOL_LIFE.search(q), q
    for q in ["absence de collision dans un réseau", "Examen Java avec correction", "Explique les triggers"]:
        assert not rag.SCHOOL_LIFE.search(q), q


def test_school_facts_get_more_passages(client):
    text = " ".join(f"Le campus numéro {i} de l'uniforme est ouvert toute la semaine." for i in range(80))
    client.post("/api/documents", headers=ADMIN, data={"category": "EMSI · Informations générales"},
                files={"file": ("fiche.txt", text.encode())})
    body = client.post("/api/chat", json={"question": "Combien de campus uniforme ?"}).json()
    assert len(body["sources"]) == rag.SCHOOL_TOP_K
