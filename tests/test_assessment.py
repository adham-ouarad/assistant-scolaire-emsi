"""Adaptive level test (Ollama mocked)."""
import pytest
from fastapi.testclient import TestClient

from app import assessment, ollama_client
from app.main import app

from .test_app import ADMIN  # noqa: F401 - also sets the test env vars before app import


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(ollama_client, "chat", lambda msgs: "Plan IA : revoir les équations.")
    with TestClient(app) as c:
        yield c


def run_test(client, subject, strategy):
    """Answer every question with strategy(question_id) -> choice. Returns (last response, questions seen)."""
    r = client.post("/api/assessments", json={"student_name": "Amine", "subject": subject})
    assert r.status_code == 201
    data = r.json()
    tid, q = data["id"], data["question"]
    seen = []
    while True:
        assert "answer" not in q  # the correct answer is never sent before answering
        seen.append(q)
        r = client.post(f"/api/assessments/{tid}/answer", json={"question_id": q["id"], "choice": strategy(q["id"])})
        assert r.status_code == 200, r.text
        body = r.json()
        if body["finished"]:
            return tid, body, seen
        q = body["next_question"]


def right(qid):
    return assessment.bank()["maths"]["by_id"][qid]["answer"]


def wrong(qid):
    q = assessment.bank()["maths"]["by_id"][qid]
    return (q["answer"] + 1) % len(q["choices"])


def test_subjects(client):
    ids = {s["id"] for s in client.get("/api/assessments/subjects").json()}
    assert {"maths", "francais"} <= ids


def test_bank_is_valid():
    for s in assessment.bank().values():
        assert len(s["questions"]) >= assessment.N_QUESTIONS
        assert len({q["id"] for q in s["questions"]}) == len(s["questions"])
        for q in s["questions"]:
            assert q["topic"] in s["topics"] and q["difficulty"] in (1, 2, 3)
            assert 0 <= q["answer"] < len(q["choices"])


def test_all_right_is_advanced_and_difficulty_rises(client):
    tid, body, seen = run_test(client, "maths", right)
    assert len(seen) == assessment.N_QUESTIONS
    res = body["result"]
    assert res["level"] == "Avancé" and res["score"] == 100
    assert seen[0]["difficulty"] == 2 and seen[-1]["difficulty"] == 3
    assert len(res["topic_scores"]) == 5  # every topic was tested
    assert "Très bon travail" in res["plan"]  # nothing weak: no LLM call needed
    assert client.get(f"/api/assessments/{tid}").json()["level"] == "Avancé"


def test_mixed_answers_plan_targets_weak_topics(client, monkeypatch):
    prompts = []
    monkeypatch.setattr(ollama_client, "chat", lambda msgs: prompts.append(msgs[-1]["content"]) or "Plan IA")
    by = assessment.bank()["maths"]["by_id"]
    _, body, _ = run_test(client, "maths", lambda qid: right(qid) if by[qid]["topic"] != "equations" else wrong(qid))
    res = body["result"]
    assert res["plan"] == "Plan IA" and res["topic_scores"]["equations"]["percent"] == 0
    todo = prompts[0].split("CHAPITRES À TRAVAILLER")[1].split("Chapitres déjà réussis")[0]
    assert "Équations" in todo and "Géométrie" not in todo


def test_all_wrong_is_beginner_with_fallback_plan(client, monkeypatch):
    def down(msgs):
        raise ollama_client.OllamaError("down")
    monkeypatch.setattr(ollama_client, "chat", down)
    _, body, seen = run_test(client, "maths", wrong)
    res = body["result"]
    assert res["level"] == "Débutant" and res["score"] == 0
    assert seen[-1]["difficulty"] == 1
    assert "Chapitres à travailler" in res["plan"]  # rule-based plan when Ollama is down


def test_answer_checks(client):
    r = client.post("/api/assessments", json={"student_name": "A", "subject": "maths"}).json()
    tid, qid = r["id"], r["question"]["id"]
    assert client.post(f"/api/assessments/{tid}/answer", json={"question_id": "m-xxx", "choice": 0}).status_code == 409
    assert client.post(f"/api/assessments/{tid}/answer", json={"question_id": qid, "choice": 9}).status_code == 422
    assert client.post("/api/assessments", json={"student_name": "A", "subject": "chimie"}).status_code == 404


def test_admin_results(client):
    run_test(client, "maths", right)
    assert client.get("/api/admin/assessments").status_code == 401
    rows = client.get("/api/admin/assessments", headers=ADMIN).json()
    assert rows and rows[0]["status"] == "done"
