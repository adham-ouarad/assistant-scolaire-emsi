import os
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

from app.db import Chunk, Document, SessionLocal, init_db  # noqa: E402
from app.importer import detect_filiere  # noqa: E402
from app.quiz import module_name, semester  # noqa: E402
from app.watcher import Watcher  # noqa: E402
from tests.pdfgen import course_lines, make_pdf  # noqa: E402


def fake_embed(texts):
    return [[1.0, 0.0, 0.5]] * len(texts)


def test_first_and_second_year_detection():
    for name in ["2AP - Analyse 3.pdf", "Cours Algebre CP1.pdf", "Physique 1ere annee.pdf", "Classes préparatoires - Mécanique.pdf", "AP2 Thermo.pdf"]:
        assert detect_filiere(name) == "AP", name
    assert detect_filiere("4IIR S7 Oracle.pdf") == "IIR"
    assert semester("AP S2 · Analyse") == "AP S2" and module_name("AP S2 · Analyse") == "Analyse"
    assert semester("GC S5 · Béton armé") == "GC S5" and semester("Bases de données") == "IIR S5"


def test_watcher_imports_only_finished_files_once(tmp_path):
    init_db()
    db = SessionLocal()
    db.query(Chunk).delete(); db.query(Document).delete(); db.commit(); db.close()
    folder = tmp_path / "EMSI"
    w = Watcher(tmp_path / "watch.json")
    w.configure(True, str(folder), "AP")
    assert folder.is_dir() and (tmp_path / "watch.json").is_file()
    assert Watcher(tmp_path / "watch.json").enabled  # setting survives a restart

    (folder / "S1 Analyse 1 - chapitre 2.pdf").write_bytes(make_pdf([course_lines("Les suites numeriques", 30)]))
    (folder / "en cours.pdf.crdownload").write_bytes(b"%PDF-1.4 partiel")
    (folder / "personnel.docx").write_bytes(b"pas un pdf")
    with patch("app.importer.ollama_client.embed", side_effect=fake_embed):
        assert w.scan(now=1000) == []          # first sight: wait until the size has settled
        done = w.scan(now=1004)
        assert [d["status"] for d in done] == ["importé"]
        assert done[0]["category"].startswith("AP S1") and done[0]["doc_type"] == "Cours"
        assert w.scan(now=1010) == []          # never imported twice
        # same content saved again under another name -> duplicate, nothing written
        (folder / "copie.pdf").write_bytes((folder / "S1 Analyse 1 - chapitre 2.pdf").read_bytes())
        w.scan(now=2000)
        assert [d["status"] for d in w.scan(now=2004)] == ["doublon"]
    db = SessionLocal()
    assert db.query(Document).count() == 1
    db.close()
    snap = w.snapshot()
    assert snap["counts"] == {"importé": 1, "doublon": 1} and snap["exists"]


def test_watch_api(client_admin=None):
    from fastapi.testclient import TestClient
    from app.config import settings
    from app.main import app
    c = TestClient(app)
    assert c.get("/api/admin/watch").status_code == 401
    r = c.get("/api/admin/watch", headers={"X-Admin-Token": settings.admin_token})
    assert r.status_code == 200 and "folder" in r.json()
