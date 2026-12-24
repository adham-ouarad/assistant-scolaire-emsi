"""Protections for a server open to the internet (app/security.py)."""
import pytest
from fastapi.testclient import TestClient

from app import ollama_client, rag, security
from app.config import settings
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(ollama_client, "embed", lambda texts: [[1.0, 0.0, 0.0] for _ in texts])
    with TestClient(app) as c:
        yield c


def test_security_headers_and_no_api_docs(client):
    r = client.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY" and r.headers["x-content-type-options"] == "nosniff"
    assert client.get("/docs").status_code in (404, 200) and "swagger" not in client.get("/docs").text.lower()
    assert client.get("/openapi.json").headers.get("content-type", "").startswith("text/html") or \
        client.get("/openapi.json").status_code == 404


def test_wrong_admin_tokens_lock_the_address_out(client):
    for _ in range(security.ADMIN_MAX_FAILS):
        assert client.get("/api/stats", headers={"X-Admin-Token": "devine"}).status_code == 401
    r = client.get("/api/stats", headers={"X-Admin-Token": settings.admin_token})
    assert r.status_code == 429  # even the right token waits: the address is locked out


def test_chat_is_rate_limited(client, monkeypatch):
    monkeypatch.setattr(settings, "chat_per_minute", 3)
    monkeypatch.setattr(rag, "answer", lambda db, q, h=None: {"answer": "ok", "sources": [], "confident": True,
                                                               "suggest_ticket": False})
    codes = [client.post("/api/chat", json={"question": "Quel est le menu de la cantine ?"}).status_code for _ in range(4)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429


def test_oversized_requests_are_refused(client):
    assert client.post("/api/chat", json={"question": "x" * 2001}).status_code == 422
    huge = [{"role": "user", "content": "a"}] * 41
    assert client.post("/api/chat", json={"question": "salut", "history": huge}).status_code == 422


def _clear_access():
    from app.db import AllowedEmail, AppSetting, SessionLocal
    from app import access
    with SessionLocal() as db:
        db.query(AllowedEmail).delete(); db.query(AppSetting).delete(); db.commit()
    access._cache.clear()


def test_invitation_code_and_email_list(client, monkeypatch):
    from app import access, auth, notifications
    monkeypatch.setattr(notifications, "send_email", lambda *a, **k: True)
    _clear_access()
    admin = {"X-Admin-Token": settings.admin_token}
    try:
        # open by default
        assert client.post("/api/auth/request", json={"email": "a@ecole.ma"}).status_code == 200
        # invitation code required
        assert client.put("/api/admin/access/code", headers=admin, json={"code": "emsi2026"}).status_code == 200
        assert client.get("/api/auth/config").json()["invite_required"] is True
        assert client.post("/api/auth/request", json={"email": "b@ecole.ma", "invite": "faux"}).status_code == 403
        assert client.post("/api/auth/request", json={"email": "b@ecole.ma", "invite": " EMSI2026 "}).status_code == 200
        # list of emails: others refused even with the right code
        assert client.post("/api/admin/access", headers=admin, json={"emails": ["c@ecole.ma, d@ecole.ma"]}).json()["added"] == ["c@ecole.ma", "d@ecole.ma"]
        assert client.post("/api/auth/request", json={"email": "e@ecole.ma", "invite": "emsi2026"}).status_code == 403
        assert client.post("/api/auth/request", json={"email": "c@ecole.ma", "invite": "emsi2026"}).status_code == 200
        # removing an address ends its session
        monkeypatch.setattr(settings, "require_login", True)
        token = auth.make_token("d@ecole.ma")
        assert client.get("/api/orientation", headers={"Authorization": f"Bearer {token}"}).status_code == 200
        assert client.delete("/api/admin/access/d@ecole.ma", headers=admin).status_code == 204
        assert client.get("/api/orientation", headers={"Authorization": f"Bearer {token}"}).status_code == 401
        # only the admin manages access
        assert client.get("/api/admin/access").status_code == 401
    finally:
        _clear_access()
