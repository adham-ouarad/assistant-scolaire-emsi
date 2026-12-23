import os
import tempfile

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

from pathlib import Path

import pytest

from app import importer, ollama_client
from app.db import Chunk, Document, SessionLocal, init_db
from tests.pdfgen import course_lines, make_pdf


def fake_embed(texts):
    return [[float(len(t) % 7), 1.0, float(t.count("e") % 5)] for t in texts]


@pytest.fixture(autouse=True)
def setup(monkeypatch, tmp_path):
    monkeypatch.setattr(ollama_client, "embed", fake_embed)
    monkeypatch.setattr(importer, "REPORTS_DIR", tmp_path / "reports")
    init_db()
    db = SessionLocal()
    db.query(Chunk).delete()
    db.query(Document).delete()
    db.commit(); db.close()


def write(folder: Path, rel: str, pages) -> Path:
    p = folder / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(make_pdf(pages) if isinstance(pages, list) else pages)
    return p


def by_file(snap):
    return {i["path"]: i for i in snap["items"]}


def test_detection_rules():
    assert importer.detect_filiere("3IIR", "cours.pdf") == "IIR"
    assert importer.detect_filiere("Genie Civil") == "GC"
    assert importer.detect_semester("EMSI 4IIR S7") == "S7"
    assert importer.detect_semester("Semestre 9") == "S9"
    assert importer.detect_doc_type("Examen SQL 2024 AVEC CORRECTION.pdf", "") == "Examen corrigé"
    assert importer.detect_doc_type("TD3 Réseaux.pdf", "") == "TD"
    assert importer.detect_doc_type("x.pdf", "Chapitre 2 : les curseurs") == "Cours"
    assert importer.module_from_folders(["IIR", "S6", "Programmation Java"]) == "Programmation Java"
    assert importer.module_from_folders(["IIR", "S6"]) is None
    assert importer.category_of("IIR", "S6", "UML") == "IIR S6 · UML"


def test_full_workflow(tmp_path):
    src = tmp_path / "docs"
    write(src, "IIR/S6/Programmation Java/Cours Java chapitre 1.pdf", [course_lines("Héritage Java")])
    write(src, "IIR/S6/Programmation Java/copie du cours.pdf", [course_lines("Héritage Java")])  # same bytes
    write(src, "IIR/S7/TD1 Android.pdf", [course_lines("Activity Android")])
    write(src, "sans_infos.pdf", [course_lines("Recherche opérationnelle Dijkstra")])
    write(src, "scan.pdf", [["page scannee"]])                       # no extractable text
    write(src, "casse.pdf", b"%PDF-1.4 ceci n'est pas un vrai pdf")  # damaged
    (src / "notes.txt").write_text("ignoré")
    (src / "metadata.csv").write_text(
        "fichier;filiere;semestre;module;type;source_url\n"
        "sans_infos.pdf;IIR;S7;Recherche opérationnelle;Cours;https://exemple.ma/ro\n", encoding="utf-8")

    snap = importer.ImportJob(src).run()
    items = by_file(snap)
    assert snap["state"] == "terminé" and snap["total"] == 6
    pair = [items["IIR/S6/Programmation Java/Cours Java chapitre 1.pdf"], items["IIR/S6/Programmation Java/copie du cours.pdf"]]
    assert sorted(i["status"] for i in pair) == ["doublon", "importé"]  # same bytes: only one goes in
    java = next(i for i in pair if i["status"] == "importé")
    assert java["category"] == "IIR S6 · Programmation Java" and java["doc_type"] == "Cours"
    td = items["IIR/S7/TD1 Android.pdf"]
    assert td["status"] == "importé" and td["doc_type"] == "TD" and td["category"] == "IIR S7 · Android"  # module from the file name
    csv_item = items["sans_infos.pdf"]
    assert csv_item["category"] == "IIR S7 · Recherche opérationnelle" and csv_item["source_url"] == "https://exemple.ma/ro"
    assert items["scan.pdf"]["status"] == "erreur" and "scanné" in items["scan.pdf"]["message"]
    assert items["casse.pdf"]["status"] == "erreur"

    # verified in the database, with metadata and every chunk
    db = SessionLocal()
    doc = db.get(Document, csv_item["doc_id"])
    assert doc.source_url == "https://exemple.ma/ro" and doc.file_hash and doc.text_hash
    assert db.query(Chunk).filter(Chunk.document_id == doc.id).count() == csv_item["chunks"]
    db.close()

    # reports
    rep = importer.REPORTS_DIR / snap["report"]
    assert (rep / "rapport.csv").read_text(encoding="utf-8-sig").count("\n") == 7
    assert "Rapport d'import" in (rep / "rapport.html").read_text(encoding="utf-8")

    # second run: everything already there -> duplicates only, nothing written
    again = importer.ImportJob(src).run()
    assert again["counts"].get("importé") is None and again["counts"]["doublon"] == 4


def test_legacy_documents_are_recognised(tmp_path):
    """Documents imported before hashes existed (like the first 68) are detected by their content."""
    from app import rag
    data = make_pdf([course_lines("Triggers SQL Server")])
    text, _, _ = importer.extract_pdf(data)
    db = SessionLocal()
    legacy = Document(filename="ancien.pdf", category="IIR S6 · SQL Server (T-SQL)")
    legacy.chunks = [Chunk(position=i, text=t, embedding=[1.0, 1.0, 1.0]) for i, t in enumerate(rag.split_text(text))]
    db.add(legacy); db.commit(); legacy_id = legacy.id; db.close()

    write(tmp_path / "d", "nouveau nom.pdf", data)
    snap = importer.ImportJob(tmp_path / "d").run()
    item = snap["items"][0]
    assert item["status"] == "doublon" and item["doc_id"] == legacy_id
    db = SessionLocal()
    assert db.get(Document, legacy_id).text_hash  # fingerprint stored for next time
    assert db.query(Document).count() == 1
    db.close()


def test_name_conflict_and_update(tmp_path):
    d = tmp_path / "d"
    write(d, "IIR/S6/UML/cours.pdf", [course_lines("Diagramme de classes")])
    importer.ImportJob(d).run()
    write(d, "IIR/S6/UML/cours.pdf", [course_lines("Diagramme de séquence")])
    s = importer.ImportJob(d).run()
    assert s["items"][0]["status"] == "conflit"
    s = importer.ImportJob(d, update=True).run()
    assert s["items"][0]["status"] == "importé" and "remplace" in s["items"][0]["message"]
    db = SessionLocal()
    assert db.query(Document).filter(Document.filename == "cours.pdf").count() == 1
    db.close()


def test_dry_run_writes_nothing(tmp_path):
    write(tmp_path / "d", "IIR/S9/Deep Learning/cours.pdf", [course_lines("Réseaux de neurones")])
    s = importer.ImportJob(tmp_path / "d", dry_run=True).run()
    assert s["items"][0]["status"] == "serait importé"
    db = SessionLocal()
    assert db.query(Document).count() == 0
    db.close()


def test_ollama_failure_is_per_file(tmp_path, monkeypatch):
    monkeypatch.setattr(importer, "EMBED_RETRIES", (0,))
    calls = {"n": 0}

    def flaky(texts):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise ollama_client.OllamaError("down")
        return fake_embed(texts)
    monkeypatch.setattr(ollama_client, "embed", flaky)
    write(tmp_path / "d", "a.pdf", [course_lines("Premier cours")])
    write(tmp_path / "d", "b.pdf", [course_lines("Second cours")])
    s = importer.ImportJob(tmp_path / "d").run()
    st = {i["file"]: i["status"] for i in s["items"]}
    assert st == {"a.pdf": "erreur", "b.pdf": "importé"}


def test_admin_api(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.config import settings
    h = {"X-Admin-Token": settings.admin_token}
    write(tmp_path / "d", "IIR/S5/Unix/cours unix.pdf", [course_lines("Processus Unix")])
    with TestClient(app) as c:
        assert c.post("/api/admin/import", json={"folder": str(tmp_path / "d")}).status_code == 401
        assert c.post("/api/admin/import", json={"folder": str(tmp_path / "nope")}, headers=h).status_code == 400
        assert c.post("/api/admin/import", json={"folder": str(tmp_path / "d")}, headers=h).status_code == 202
        import time
        for _ in range(50):
            s = c.get("/api/admin/import/status", headers=h).json()
            if s["state"] != "en cours":
                break
            time.sleep(0.1)
        assert s["state"] == "terminé" and s["counts"] == {"importé": 1}
        reps = c.get("/api/admin/import/reports", headers=h).json()
        assert reps and reps[0]["id"] == s["report"]
        assert c.get(f"/api/admin/import/reports/{s['report']}/rapport.html", headers=h).status_code == 200
        assert c.get("/api/admin/import/reports/../secret/rapport.html", headers=h).status_code == 404
