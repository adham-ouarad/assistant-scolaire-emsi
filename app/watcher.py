"""Download watcher: every PDF that appears in one chosen folder is imported into the assistant.

The student downloads course PDFs themself (browser, their own account) and saves them in that folder;
the watcher hands each finished file to the folder importer, which skips duplicates and verifies the
ingestion in the base. Only that folder is read, never the rest of Downloads (personal files stay out).
"""
import json
import logging
import threading
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from . import importer
from .config import settings

log = logging.getLogger("watcher")
POLL_SECONDS = 4
SETTLE_SECONDS = 3      # a file must keep the same size this long: the browser has finished writing it
HISTORY = 100
PARTIAL = (".crdownload", ".part", ".download", ".tmp")


def default_folder() -> str:
    return str(Path.home() / "Downloads" / "EMSI")


class Watcher:
    def __init__(self, state_file: str | Path):
        self.state_file = Path(state_file)
        self.enabled, self.folder, self.default_filiere = False, default_folder(), "AP"
        self._load()
        self.seen: dict[str, tuple[int, float]] = {}    # path -> (size, mtime) already handled
        self.pending: dict[str, tuple[int, float]] = {}  # path -> (size, first time seen at that size)
        self.history: list[dict] = []
        self.current = ""
        self.error = ""
        self.last_scan: float | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ---- settings kept between restarts
    def _load(self) -> None:
        try:
            d = json.loads(self.state_file.read_text(encoding="utf-8"))
            self.enabled = bool(d.get("enabled", False))
            self.folder = d.get("folder") or self.folder
            self.default_filiere = d.get("default_filiere", self.default_filiere) or None
        except FileNotFoundError:
            pass
        except Exception:
            log.exception("watch settings unreadable, using defaults")

    def save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps({"enabled": self.enabled, "folder": self.folder,
                                               "default_filiere": self.default_filiere}, ensure_ascii=False, indent=1),
                                   encoding="utf-8")

    def configure(self, enabled: bool, folder: str | None, default_filiere: str | None) -> None:
        folder = str(Path(folder).expanduser()) if folder else self.folder
        if enabled:
            Path(folder).mkdir(parents=True, exist_ok=True)
        if folder != self.folder:
            self.seen.clear()
            self.pending.clear()
        self.enabled, self.folder = enabled, folder
        self.default_filiere = (default_filiere or "").strip().upper() or None
        self.error = ""
        self.save()

    # ---- background loop
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="download-watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(POLL_SECONDS):
            if self.enabled:
                try:
                    self.scan()
                except Exception as e:  # keep watching even if one scan fails
                    self.error = str(e)
                    log.exception("watch scan failed")

    def ready_files(self, now: float | None = None) -> list[Path]:
        """PDFs in the folder that are new or changed and whose size has settled."""
        now = now or time.time()
        root = Path(self.folder).resolve()
        if not root.is_dir():
            self.error = f"Dossier introuvable : {root}"
            return []
        self.error = ""
        ready = []
        for p in root.rglob("*"):
            if not p.is_file() or p.suffix.lower() != ".pdf" or p.name.lower().endswith(PARTIAL):
                continue
            try:
                st = p.stat()
            except OSError:
                continue  # being renamed or deleted right now
            key, sig = str(p), (st.st_size, st.st_mtime)
            if self.seen.get(key) == sig or st.st_size == 0:
                continue
            size, since = self.pending.get(key, (None, now))
            if size != st.st_size:
                self.pending[key] = (st.st_size, now)
            elif now - since >= SETTLE_SECONDS:
                ready.append(p)
        return ready

    def scan(self, now: float | None = None) -> list[dict]:
        self.last_scan = time.time()
        files = self.ready_files(now)
        if not files:
            return []
        job = importer.ImportJob(self.folder, default_filiere=self.default_filiere, files=files, write_report=False,
                                 on_progress=lambda j: setattr(self, "current", j.current))
        job.run()
        self.current = ""
        out = []
        for p, item in zip(sorted(files), job.items):
            try:
                st = p.stat()
                self.seen[str(p)] = (st.st_size, st.st_mtime)
            except OSError:
                pass
            self.pending.pop(str(p), None)
            out.append({**asdict(item), "at": datetime.now().strftime("%d/%m %H:%M:%S")})
        self.history = (out + self.history)[:HISTORY]
        return out

    def snapshot(self) -> dict:
        counts: dict[str, int] = {}
        for h in self.history:
            counts[h["status"]] = counts.get(h["status"], 0) + 1
        return {"enabled": self.enabled, "folder": self.folder, "default_filiere": self.default_filiere,
                "exists": Path(self.folder).is_dir(), "current": self.current, "error": self.error,
                "waiting": len(self.pending), "counts": counts, "history": self.history[:50],
                "last_scan": datetime.fromtimestamp(self.last_scan).strftime("%H:%M:%S") if self.last_scan else None}


watcher = Watcher(Path(settings.database_url.replace("sqlite:///", "")).parent / "watch.json"
                  if settings.database_url.startswith("sqlite:///") else Path("data/watch.json"))


class WatchIn(BaseModel):
    enabled: bool
    folder: str | None = Field(None, max_length=500)
    default_filiere: str | None = Field(None, max_length=10)


def router(require_admin) -> APIRouter:
    r = APIRouter(prefix="/api/admin/watch", tags=["watch"], dependencies=[Depends(require_admin)])

    @r.get("")
    def status():
        return watcher.snapshot()

    @r.put("")
    def update(body: WatchIn):
        try:
            watcher.configure(body.enabled, body.folder, body.default_filiere)
        except OSError as e:
            raise HTTPException(400, f"Dossier inutilisable : {e}")
        return watcher.snapshot()

    return r
