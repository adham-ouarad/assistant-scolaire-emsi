"""Keep a copy of each document's original file so it can be opened later from Admin or a chat source.

Copies live in data/files/<document id><extension>. Documents imported before this existed have only
their extracted text; for those /api/documents/{id}/open shows that text instead of the file.
"""
import hashlib
import hmac
import html
import mimetypes
import shutil
import time
from pathlib import Path

from .config import settings
from .db import Document

FILES_DIR = (Path(settings.database_url.replace("sqlite:///", "")).parent
             if settings.database_url.startswith("sqlite:///") else Path("data")) / "files"


def _target(doc_id: int, filename: str) -> Path:
    return FILES_DIR / f"{doc_id}{Path(filename).suffix.lower()}"


def keep(doc_id: int, filename: str, source: Path | bytes) -> None:
    """Store the original file for a document. Never fails the import: a copy is a convenience."""
    try:
        FILES_DIR.mkdir(parents=True, exist_ok=True)
        dest = _target(doc_id, filename)
        if isinstance(source, bytes):
            dest.write_bytes(source)
        else:
            shutil.copy2(source, dest)
    except OSError:
        pass


def remove(doc_id: int) -> None:
    for p in FILES_DIR.glob(f"{doc_id}.*"):
        p.unlink(missing_ok=True)


def find(doc: Document) -> Path | None:
    p = _target(doc.id, doc.filename)
    if p.is_file():
        return p
    if doc.original_path and Path(doc.original_path).is_file():
        return Path(doc.original_path)
    return None


SAFE_INLINE = {"application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp"}


def media_type(path: Path) -> str:
    """PDFs and pictures open as they are; every other file is shown as plain text or downloaded,
    so an .html or .svg file can never run a script on the assistant's address."""
    kind = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if kind in SAFE_INLINE:
        return kind
    if kind.startswith("text/") or path.suffix.lower() in {".md", ".txt", ".csv", ".html", ".htm", ".svg", ".xml", ".json"}:
        return "text/plain; charset=utf-8"
    return "application/octet-stream"


LINK_SECONDS = 24 * 3600


def _link_sig(doc_id: int, expires: int) -> str:
    from .auth import _secret
    return hmac.new(_secret(), f"document:{doc_id}:{expires}".encode(), hashlib.sha256).hexdigest()[:32]


def open_url(doc_id: int) -> str:
    """A signed address for one document, valid 24 hours. Phones need a real link: many of their browsers
    refuse a tab opened by script or a PDF shown from memory, and none of them sends our login header."""
    expires = int(time.time()) + LINK_SECONDS
    return f"/api/documents/{doc_id}/open?k={expires}.{_link_sig(doc_id, expires)}"


def link_ok(doc_id: int, key: str) -> bool:
    from . import access
    expires, _, sig = key.partition(".")
    if not (expires.isascii() and expires.isdigit() and len(expires) <= 12 and sig.isascii()):
        return False
    if not hmac.compare_digest(sig, _link_sig(doc_id, int(expires))):
        return False
    return int(expires) > time.time() and int(expires) - LINK_SECONDS >= access.sessions_since()


def text_page(doc: Document) -> str:
    """Readable HTML of the stored text, for documents whose file is gone."""
    from . import hybrid
    body = "\n\n".join(hybrid.clean(c.text) for c in sorted(doc.chunks, key=lambda c: c.position))
    title = html.escape(doc.filename)
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{{font:16px/1.6 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#1e293b}}
h1{{font-size:1.3rem}}.note{{background:#fef3c7;color:#78350f;padding:.6rem .9rem;border-radius:.6rem;font-size:.9rem}}
pre{{white-space:pre-wrap;font:inherit}}@media(prefers-color-scheme:dark){{body{{background:#0f172a;color:#e2e8f0}}.note{{background:#451a03;color:#fde68a}}}}</style>
</head><body><h1>{title}</h1><p class="note">Fichier original non disponible : voici le texte du document tel que l'assistant l'a lu ({html.escape(doc.category)}).</p>
<pre>{html.escape(body)}</pre></body></html>"""
