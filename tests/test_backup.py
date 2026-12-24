"""Daily backup (app/backup.py)."""
import os
import zipfile

from fastapi.testclient import TestClient

from app import backup
from app.config import settings
from app.main import app


def test_backup_zip_contains_the_database_and_old_ones_are_pruned(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "backup_dir", str(tmp_path))
    monkeypatch.setattr(settings, "backup_keep_days", 2)
    with TestClient(app) as c:  # creates the tables
        for day in ("20260101", "20260102", "20260103"):
            (tmp_path / f"assistant-{day}-030000.zip").write_bytes(b"old")
        r = c.post("/api/admin/backups", headers={"X-Admin-Token": settings.admin_token})
        assert r.status_code == 201
        names = sorted(os.listdir(tmp_path))
        assert r.json()["name"] in names and len(names) == 2  # today + the newest old day
        with zipfile.ZipFile(tmp_path / r.json()["name"]) as z:
            assert "assistant.db" in z.namelist()
        assert backup.has_backup_today()
        assert c.get("/api/admin/backups").status_code == 401
        assert len(c.get("/api/admin/backups", headers={"X-Admin-Token": settings.admin_token}).json()["backups"]) == 2
