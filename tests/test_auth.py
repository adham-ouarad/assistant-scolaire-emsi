import os
import re
import tempfile
from datetime import timedelta
from unittest.mock import patch

import pytest

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import auth  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import LoginCode, SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client(monkeypatch):
    init_db()
    db = SessionLocal(); db.query(LoginCode).delete(); db.commit(); db.close()
    monkeypatch.setattr(settings, "require_login", True)
    monkeypatch.setattr(settings, "allowed_email_domains", "")
    monkeypatch.setattr(settings, "auth_show_code", False)
    sent = []
    monkeypatch.setattr(auth.notifications, "send_email", lambda to, subject, body: sent.append((to, subject, body)) or True)
    c = TestClient(app)
    c.sent = sent
    return c


def code_of(client):
    return re.search(r"\b(\d{6})\b", client.sent[-1][2]).group(1)


def test_student_api_needs_login(client):
    assert client.post("/api/chat", json={"question": "Bonjour ?"}).status_code == 401
    assert client.get("/api/quiz/modules").status_code == 401
    assert client.get("/api/orientation").status_code == 401
    assert client.get("/api/auth/config").json()["require_login"] is True


def test_full_sign_in(client):
    r = client.post("/api/auth/request", json={"email": " Etudiant@Exemple.MA "})
    assert r.status_code == 200 and r.json()["sent"] and "dev_code" not in r.json()
    assert client.sent[-1][0] == ["etudiant@exemple.ma"]
    code = code_of(client)
    r = client.post("/api/auth/verify", json={"email": "etudiant@exemple.ma", "code": code})
    assert r.status_code == 200 and r.json()["email"] == "etudiant@exemple.ma"
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/auth/me", headers=h).json() == {"email": "etudiant@exemple.ma"}
    assert client.get("/api/quiz/modules", headers=h).status_code == 200
    # the code works once
    assert client.post("/api/auth/verify", json={"email": "etudiant@exemple.ma", "code": code}).status_code == 400


def test_wrong_codes_and_limits(client):
    client.post("/api/auth/request", json={"email": "a@exemple.ma"})
    good = code_of(client)
    bad = "000000" if good != "000000" else "111111"
    msgs = [client.post("/api/auth/verify", json={"email": "a@exemple.ma", "code": bad}).json()["detail"] for _ in range(5)]
    assert "4 essais restants" in msgs[0] and "Trop d'essais" in msgs[-1]
    assert client.post("/api/auth/verify", json={"email": "a@exemple.ma", "code": good}).status_code == 429  # locked
    # one code a minute
    r = client.post("/api/auth/request", json={"email": "a@exemple.ma"})
    assert r.status_code == 429 and "Patientez" in r.json()["detail"]


def test_expired_code(client):
    client.post("/api/auth/request", json={"email": "b@exemple.ma"})
    code = code_of(client)
    db = SessionLocal()
    row = db.query(LoginCode).filter_by(email="b@exemple.ma").one()
    row.expires_at = row.expires_at - timedelta(minutes=11)
    db.commit(); db.close()
    r = client.post("/api/auth/verify", json={"email": "b@exemple.ma", "code": code})
    assert r.status_code == 400 and "expiré" in r.json()["detail"]


def test_school_domain_only(client, monkeypatch):
    monkeypatch.setattr(settings, "allowed_email_domains", "emsi-edu.ma")
    r = client.post("/api/auth/request", json={"email": "moi@gmail.com"})
    assert r.status_code == 403 and "@emsi-edu.ma" in r.json()["detail"]
    assert client.post("/api/auth/request", json={"email": "moi@emsi-edu.ma"}).status_code == 200
    assert client.post("/api/auth/request", json={"email": "pas-un-email"}).status_code == 422


def test_email_failure(client, monkeypatch):
    monkeypatch.setattr(auth.notifications, "send_email", lambda *a: False)
    assert client.post("/api/auth/request", json={"email": "c@exemple.ma"}).status_code == 503
    monkeypatch.setattr(settings, "auth_show_code", True)  # demo mode
    r = client.post("/api/auth/request", json={"email": "d@exemple.ma"})
    assert r.status_code == 200 and re.fullmatch(r"\d{6}", r.json()["dev_code"])


def test_tokens_cannot_be_forged(client):
    t = auth.make_token("x@exemple.ma")
    assert auth.read_token(t) == "x@exemple.ma"
    body, sig = t.split(".")
    assert auth.read_token(body + "." + "0" * len(sig)) is None
    assert auth.read_token(auth.make_token("x@exemple.ma", days=-1)) is None
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer n.importe.quoi"}).status_code == 401


def test_ticket_uses_signed_in_email(client):
    client.post("/api/auth/request", json={"email": "e@exemple.ma"})
    tok = client.post("/api/auth/verify", json={"email": "e@exemple.ma", "code": code_of(client)}).json()["token"]
    with patch("app.main.notifications.notify_ticket_created"):
        r = client.post("/api/tickets", headers={"Authorization": f"Bearer {tok}"},
                        json={"student_name": "E", "student_email": "autre@exemple.ma", "subject": "s", "question": "q"})
    assert r.status_code == 201 and r.json()["student_email"] == "e@exemple.ma"
