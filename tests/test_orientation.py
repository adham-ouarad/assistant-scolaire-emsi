import pytest
from fastapi.testclient import TestClient

from .test_app import ADMIN  # noqa: F401 - first: sets the test env vars before app is imported

from app import ollama_client, orientation
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(ollama_client, "chat", lambda msgs: "Conseil IA")
    with TestClient(app) as c:  # "with" runs the startup, which creates the tables
        yield c


def test_every_choice_points_to_known_options():
    d = orientation.data()
    ids = {o["id"] for o in d["options"]}
    for q in d["questions"]:
        for c in q["choices"]:
            assert set(c["w"]) <= ids, (q["id"], c["id"])


def test_public_hides_weights(client):
    body = client.get("/api/orientation").json()
    assert body["options"] and body["questions"]
    assert all("w" not in c for q in body["questions"] for c in q["choices"])


def test_coder_profile_ranks_iir_first(client):
    answers = {"q1": "a", "q2": "a", "q3": "a", "q4": "a", "q5": "a", "q6": "a", "q7": "b", "q8": "a"}
    r = client.post("/api/orientation", json={"student_name": "Test", "answers": answers}).json()
    assert r["ranking"][0]["id"] == "iir"
    assert r["advice"] == "Conseil IA"


def test_builder_profile_ranks_civil_first(client):
    answers = {"q1": "d", "q2": "c", "q3": "b", "q4": "b", "q5": "d", "q6": "b", "q7": "a", "q8": "c"}
    assert client.post("/api/orientation", json={"answers": answers}).json()["ranking"][0]["id"] == "gcbtp"


def test_missing_answer_is_rejected(client):
    assert client.post("/api/orientation", json={"answers": {"q1": "a"}}).status_code == 422
