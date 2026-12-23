import os
import tempfile

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

from fastapi.testclient import TestClient  # noqa: E402

from app import files  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import Chunk, Document, SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402


def make_doc(name):
    init_db()
    db = SessionLocal()
    d = Document(filename=name, category="AP · Test")
    d.chunks = [Chunk(position=0, text="Bonjour <b>tout</b> le monde", embedding=[1.0, 0.0])]
    db.add(d); db.commit(); i = d.id; db.close()
    return i


def test_open_original_or_text(monkeypatch, tmp_path):
    monkeypatch.setattr(files, "FILES_DIR", tmp_path / "files")
    c = TestClient(app)
    h = {"X-Admin-Token": settings.admin_token}
    i = make_doc("cours.pdf")
    r = c.get(f"/api/documents/{i}/open", headers=h)   # no file kept: readable, escaped text
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "&lt;b&gt;tout&lt;/b&gt;" in r.text and "non disponible" in r.text
    files.keep(i, "cours.pdf", b"%PDF-1.4 test")
    r = c.get(f"/api/documents/{i}/open", headers=h)
    assert r.content == b"%PDF-1.4 test" and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline")
    assert c.delete(f"/api/documents/{i}", headers=h).status_code == 204
    assert not list((tmp_path / "files").iterdir())  # copy removed with the document


def test_open_needs_login(monkeypatch):
    monkeypatch.setattr(settings, "require_login", True)
    i = make_doc("x.md")
    assert TestClient(app).get(f"/api/documents/{i}/open").status_code == 401
