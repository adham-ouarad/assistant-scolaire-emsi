"""Daily backup of everything the assistant knows, kept for a few days.

Each backup is one zip in data/backups (or BACKUP_DIR): the database copied with SQLite's own backup
(safe while the server is answering), the original files of the documents, and the small settings
files (secret.key keeps students signed in, watch.json the folder watcher). .env is never copied:
it holds passwords.

To restore: stop the server (restart-server.ps1 restarts it), unzip the backup into the data folder,
replacing assistant.db, then start the server again.
"""
import logging
import sqlite3
import tempfile
import threading
import zipfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from .config import settings

log = logging.getLogger("backup")
CHECK_EVERY = 3600  # seconds: one backup a day, checked every hour


def db_path() -> Path | None:
    url = settings.database_url
    return Path(url.replace("sqlite:///", "")) if url.startswith("sqlite:///") else None


def backup_dir() -> Path:
    if settings.backup_dir:
        return Path(settings.backup_dir)
    db = db_path()
    return (db.parent if db else Path("data")) / "backups"


def list_backups() -> list[dict]:
    d = backup_dir()
    files = sorted(d.glob("assistant-*.zip"), reverse=True) if d.is_dir() else []
    return [{"name": f.name, "size_mb": round(f.stat().st_size / 1e6, 1),
             "created_at": datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds")} for f in files]


def make_backup(label: str = "") -> Path:
    db = db_path()
    if not db or not db.is_file():
        raise RuntimeError("Base SQLite introuvable")
    out_dir = backup_dir()
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"assistant-{datetime.now():%Y%m%d-%H%M%S}{'-' + label if label else ''}.zip"
    target = out_dir / name
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "assistant.db"
        src, dst = sqlite3.connect(db), sqlite3.connect(copy)
        try:
            src.backup(dst)  # consistent copy even while the server writes
        finally:
            dst.close()
            src.close()
        partial = target.with_suffix(".part")
        with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(copy, "assistant.db")
            for extra in ("secret.key", "watch.json"):
                if (db.parent / extra).is_file():
                    z.write(db.parent / extra, extra)
            files = db.parent / "files"
            if files.is_dir():
                for f in files.iterdir():
                    if f.is_file():
                        z.write(f, f"files/{f.name}")
        with zipfile.ZipFile(partial) as z:  # never keep a broken backup
            if z.testzip() is not None:
                partial.unlink(missing_ok=True)
                raise RuntimeError("Sauvegarde corrompue")
        partial.replace(target)
    prune()
    log.warning("sauvegarde écrite : %s", target)
    return target


def prune() -> None:
    """Keeps the backups of the last BACKUP_KEEP_DAYS days that have one; older ones are deleted."""
    files = sorted(backup_dir().glob("assistant-*.zip"), reverse=True)
    days = sorted({f.name[len("assistant-"):][:8] for f in files}, reverse=True)[:settings.backup_keep_days]
    for f in files:
        if f.name[len("assistant-"):][:8] not in days:
            f.unlink(missing_ok=True)


def has_backup_today() -> bool:
    return any(b["name"].startswith(f"assistant-{datetime.now():%Y%m%d}") for b in list_backups())


class Scheduler:
    def __init__(self):
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.last_error: str | None = None

    def start(self) -> None:
        if not settings.backup_enabled or self._thread:
            return
        self._thread = threading.Thread(target=self._run, daemon=True, name="backup")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        if self._stop.wait(120):  # let the server start first
            return
        while True:
            try:
                if not has_backup_today():
                    make_backup()
                self.last_error = None
            except Exception as e:  # noqa: BLE001 - never stop the server for a failed backup
                self.last_error = str(e)
                log.warning("sauvegarde impossible : %s", e)
            if self._stop.wait(CHECK_EVERY):
                return


scheduler = Scheduler()


def make_router(require_admin) -> APIRouter:
    r = APIRouter(prefix="/api/admin/backups", tags=["admin"], dependencies=[Depends(require_admin)])

    @r.get("")
    def show():
        return {"enabled": settings.backup_enabled, "keep_days": settings.backup_keep_days,
                "folder": str(backup_dir().resolve()), "last_error": scheduler.last_error, "backups": list_backups()}

    @r.post("", status_code=201)
    def now():
        try:
            return {"name": make_backup("manuel").name}
        except Exception as e:  # noqa: BLE001
            raise HTTPException(500, f"Sauvegarde impossible : {e}")

    return r
