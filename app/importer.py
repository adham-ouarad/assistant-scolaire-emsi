"""Folder importer: brings every PDF of a local folder into the existing knowledge base.

For each PDF it extracts the text, detects filière / semester / module / document type (folder names,
file name, first page, or a CSV metadata file), checks the database for duplicates (same bytes, same
text, or a document imported before hashes existed), embeds the chunks with the same RAG pipeline as
the admin upload, then VERIFIES the rows in the database before reporting the file as imported.
One failing file never stops the run. Every run writes a CSV and an HTML report.

CLI:  python -m app.importer <folder> [--csv metadata.csv] [--dry-run] [--update] [--filiere IIR]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import logging
import re
import sys
import threading
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from pypdf import PdfReader
from sqlalchemy.orm import Session

from . import files, hybrid, ollama_client, rag
from .db import Chunk, Document, SessionLocal, init_db, now

log = logging.getLogger("importer")
logging.getLogger("pypdf").setLevel(logging.ERROR)  # damaged PDFs are reported per file, not as warnings
REPORTS_DIR = Path(__file__).resolve().parent.parent / "data" / "import_reports"
EMBED_RETRIES = (5, 15, 30)  # seconds to wait before each retry when Ollama fails
RUN_LOCK = threading.Lock()
MIN_TEXT_CHARS = 200          # below this the PDF is probably scanned (images only)

# ---------------------------------------------------------------- detection rules

FILIERES = {  # canonical code -> patterns (matched on normalized, accent-free lower text)
    "IIR": [r"\biir\b", r"\d\s?iir\b", r"informatique et reseaux"],
    "GC": [r"\bgc\b", r"\bgcbtp\b", r"\bbtp\b", r"genie civil"],
    "GI": [r"\bgi\b", r"\d\s?gi\b", r"genie industriel"],
    "IAII": [r"\biaii\b", r"\baii\b", r"automatismes?"],
    "GESI": [r"\bgesi\b", r"genie electrique"],
    "GF": [r"\bgf\b", r"genie financier"],
    "AP": [r"\b[12]\s?ap\b", r"\bap\s?[12]\b", r"\bcp\s?[12]\b", r"\bprepas?\b", r"cycle preparatoire",
           r"classes? preparatoires?", r"\b[12]\s?(ere|eme|er|e)?\s?annee\b"],
}
YEAR_RE = re.compile(r"(?<![a-z0-9])([1-5])\s?(iir|gc|gi|iaii|gesi|gf|ap)(?![a-z])")
SEM_RE = re.compile(r"(?<![a-z0-9])(?:s|semestre\s?)(10|[1-9])(?![0-9])")
DOC_TYPES = [  # first match wins, checked on the file name then on the first page
    ("Correction", r"corrig|correction|solution"),
    ("Examen", r"examen|\bexam\b|controle|rattrapage|\bds\s?\d|\bpartiel\b|epreuve"),
    ("TD", r"\btd\s?\d*\b|travaux diriges"),
    ("TP", r"\btp\s?\d*\b|travaux pratiques"),
    ("Résumé", r"resume|synthese|fiche de revision|revision"),
    ("Cours", r"\bcours\b|chapitre|\bchap\b|support|polycopie|lecture"),
]
CSV_ALIASES = {
    "file": ["fichier", "filename", "file", "nom", "chemin", "path"],
    "filiere": ["filiere", "filière", "branch"],
    "semester": ["semestre", "semester", "sem"],
    "module": ["module", "matiere", "matière", "subject"],
    "doc_type": ["type", "doc_type", "type_document"],
    "source_url": ["source_url", "url", "source", "lien"],
}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c)).replace("_", " ").replace("-", " ")


def detect_filiere(*texts: str, strict: bool = False) -> str | None:
    """strict=True (page text): only long, unambiguous patterns, so a stray « gi » in a sentence is ignored."""
    blob = " ".join(norm(t) for t in texts if t)
    for code, pats in FILIERES.items():
        if any(re.search(p, blob) for p in pats if not strict or len(p) > 10):
            return code
    return None


def detect_semester(*texts: str) -> str | None:
    for t in texts:
        if t and (m := SEM_RE.search(norm(t))):
            return f"S{m.group(1)}"
    return None


def detect_doc_type(name: str, first_page: str) -> str | None:
    for src in (norm(name), norm(first_page[:1500])):
        found = [label for label, pat in DOC_TYPES if re.search(pat, src)]
        if found:
            if "Examen" in found and "Correction" in found:
                return "Examen corrigé"
            return found[0]
    return None


def is_structural(part: str) -> bool:
    """A folder named after a filière, year or semester is not a module name."""
    n = norm(part).strip()
    return bool(SEM_RE.fullmatch(n) or YEAR_RE.fullmatch(n) or n.upper() in FILIERES
                or n in {"cours", "td", "tp", "examens", "exams", "corrections", "resumes", "divers"}
                or re.fullmatch(r"semestre ?\d+|annee ?\d|\d(e|eme)? annee", n))


def module_from_folders(rel_parts: list[str]) -> str | None:
    for part in reversed(rel_parts):  # deepest meaningful folder wins
        if part and not is_structural(part):
            return part.strip()
    return None


def module_from_keywords(name: str, text: str, known: list[str]) -> str | None:
    """Match against module names already present in the base for the same filière/semester."""
    blob = norm(name + " " + text[:2000])
    best, best_hits = None, 0
    for mod in known:
        words = [w for w in re.findall(r"[a-z0-9+#.]{3,}", norm(mod)) if w not in {"des", "les", "and", "avec"}]
        hits = sum(1 for w in words if re.search(rf"(?<![a-z]){re.escape(w)}", blob))
        if words and hits > best_hits and hits >= max(1, len(words) // 2):
            best, best_hits = mod, hits
    return best


FILENAME_NOISE = [  # words of a file name that say nothing about the module
    r"\b[1-5]\s?(iir|gc|gi|iaii|gesi|gf|ap)\b", r"\b(iir|gc|gi|iaii|gesi|gf|ap|cp)\s?[12]?\b", r"\bemsi\b",
    r"\bs(emestre)?\s?\d{1,2}\b", r"\b[12]\s?(ere|ère|eme|ème|er|e)?\s?ann[ée]e\b", r"classes? pr[ée]paratoires?",
    r"\bpr[ée]pas?\b", r"\b(cours|support|polycopi[ée]|td|tp|examen|exam|contr[ôo]le|rattrapage|partiel|corrig[ée]e?s?"
    r"|correction|solutions?|r[ée]sum[ée]|synth[èe]se|fiche de r[ée]vision|s[ée]rie|exercices?)\s?n?°?\d*\b",
    r"\bchap(itre)?\.?\s?\d*\b", r"\b(19|20)\d{2}(\s?[-/]\s?(19|20)?\d{2})?\b", r"\bv\d+\b", r"\((copie|\d+)\)",
]
GENERIC_NAMES = {"fiche", "document", "doc", "scan", "copie", "fichier", "nouveau", "untitled", "sans titre", "download"}


def module_from_filename(name: str) -> str | None:
    """'2AP Analyse 3 - Séries.pdf' -> 'Analyse 3'; 'TD Mécanique du point.pdf' -> 'Mécanique du point'."""
    stem = re.sub(r"\.pdf$", "", name, flags=re.I).replace("_", " ")
    for part in re.split(r"\s[-–—:]\s|\s?\|\s?", stem):
        for pat in FILENAME_NOISE:
            part = re.sub(pat, " ", part, flags=re.I)
        part = re.sub(r"\s+", " ", part).strip(" -–.,:;()[]")
        if len(re.findall(r"[^\W\d_]", part)) >= 3 and norm(part) not in GENERIC_NAMES:
            return part[0].upper() + part[1:]
    return None


def ap_year(*texts: str) -> str | None:
    """1st or 2nd year of the preparatory cycle: '2AP', 'AP1', 'CP2', '1ère année'."""
    for t in texts:
        n = norm(t or "")
        if m := re.search(r"(?<![a-z0-9])([12])\s?ap\b|\b(?:ap|cp)\s?([12])\b|\b([12])\s?(?:ere|eme|er|e)?\s?annee\b", n):
            return next(g for g in m.groups() if g)
    return None


def category_of(filiere: str | None, semester: str | None, module: str | None) -> str:
    """Same naming as the documents already in the base, e.g. 'IIR S6 · Programmation Java'."""
    prefix = " ".join(x for x in (filiere, semester) if x)
    mod = module or "Non classé"
    return f"{prefix} · {mod}"[:64] if prefix else mod[:64]


# ---------------------------------------------------------------- CSV metadata

def load_metadata(csv_path: Path | None) -> dict[str, dict]:
    if not csv_path:
        return {}
    raw = csv_path.read_bytes().decode("utf-8-sig", errors="replace")
    try:
        dialect = csv.Sniffer().sniff(raw[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.DictReader(io.StringIO(raw), dialect=dialect))
    out: dict[str, dict] = {}
    for row in rows:
        clean = {norm(k or "").strip(): (v or "").strip() for k, v in row.items()}
        rec = {}
        for key, names in CSV_ALIASES.items():
            rec[key] = next((clean[norm(n)] for n in names if clean.get(norm(n))), "")
        if rec["file"]:
            out[rec["file"].replace("\\", "/").lower()] = rec
            out.setdefault(Path(rec["file"]).name.lower(), rec)
    return out


# ---------------------------------------------------------------- one file

@dataclass
class Item:
    file: str
    path: str
    status: str = "en attente"  # importé | serait importé | doublon | conflit | erreur
    message: str = ""
    filiere: str | None = None
    semester: str | None = None
    module: str | None = None
    doc_type: str | None = None
    category: str = ""
    source_url: str | None = None
    pages: int | None = None
    chunks: int | None = None
    doc_id: int | None = None
    file_hash: str = ""
    warnings: list[str] = field(default_factory=list)
    seconds: float = 0.0


def extract_pdf(data: bytes) -> tuple[str, int, str]:
    """-> (full text, page count, first page text). Raises ValueError with a readable reason."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ValueError("PDF protégé par mot de passe")
        pages = [p.extract_text() or "" for p in reader.pages]
    except ValueError:
        raise
    except Exception as e:  # pypdf raises many types on damaged files
        raise ValueError(f"PDF illisible ou endommagé ({type(e).__name__})") from e
    text = "\n".join(pages)
    if len("".join(text.split())) < MIN_TEXT_CHARS:
        raise ValueError("Pas de texte extractible (PDF scanné ? il faut un OCR)")
    return text, len(pages), pages[0] if pages else ""


def text_hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).lower().encode()).hexdigest()


def embed_with_retry(chunks: list[str], cancel: threading.Event) -> list[list[float]]:
    for attempt, wait in enumerate((0,) + EMBED_RETRIES):
        if wait:
            log.warning("Ollama embed failed, retry %d in %ss", attempt, wait)
            if cancel.wait(wait):
                raise ValueError("Import annulé")
        try:
            return ollama_client.embed(chunks)
        except ollama_client.OllamaError as e:
            last = e
    raise ValueError(f"Ollama indisponible après {len(EMBED_RETRIES) + 1} essais : {last}")


# ---------------------------------------------------------------- the job

class ImportJob:
    def __init__(self, folder: str | Path, csv_path: str | Path | None = None, dry_run: bool = False,
                 update: bool = False, default_filiere: str | None = None, on_progress=None,
                 files: list[Path] | None = None, write_report: bool = True):
        self.folder = Path(folder).expanduser().resolve()
        if not self.folder.is_dir():
            raise ValueError(f"Dossier introuvable : {self.folder}")
        csv_file = Path(csv_path).expanduser().resolve() if csv_path else None
        if csv_file is None and (self.folder / "metadata.csv").is_file():
            csv_file = self.folder / "metadata.csv"
        if csv_file is not None and not csv_file.is_file():
            raise ValueError(f"Fichier CSV introuvable : {csv_file}")
        self.csv_path = csv_file
        self.dry_run, self.update = dry_run, update
        self.default_filiere = (default_filiere or "").upper() or None
        self.on_progress = on_progress
        self.only_files = files            # import just these PDFs of the folder (download watcher)
        self.write_report = write_report
        self.cancel = threading.Event()
        self.items: list[Item] = []
        self.state = "prêt"
        self.started_at: float | None = None
        self.finished_at: float | None = None
        self.current = ""
        self.report_dir: Path | None = None
        self.fatal = ""

    # ---- progress snapshot (for the API and the CLI)
    def snapshot(self, last: int = 300) -> dict:
        done = [i for i in self.items if i.status != "en attente"]
        counts: dict[str, int] = {}
        for i in done:
            counts[i.status] = counts.get(i.status, 0) + 1
        elapsed = (self.finished_at or time.time()) - self.started_at if self.started_at else 0
        rate = elapsed / len(done) if done else None
        eta = round(rate * (len(self.items) - len(done))) if rate and self.state == "en cours" else None
        return {"state": self.state, "folder": str(self.folder), "dry_run": self.dry_run, "update": self.update,
                "csv": str(self.csv_path) if self.csv_path else None, "total": len(self.items), "done": len(done),
                "current": self.current, "counts": counts, "elapsed": round(elapsed), "eta": eta,
                "report": self.report_dir.name if self.report_dir else None, "error": self.fatal,
                "items": [asdict(i) for i in done[-last:]]}

    def _emit(self) -> None:
        if self.on_progress:
            try:
                self.on_progress(self)
            except Exception:  # a broken display must never break the import
                log.exception("progress callback failed")

    # ---- main loop
    def run(self) -> dict:
        self.state, self.started_at = "en cours", time.time()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        self.report_dir = REPORTS_DIR / (stamp + ("-simulation" if self.dry_run else ""))
        try:
            files = sorted(self.only_files if self.only_files is not None else
                           (p for p in self.folder.rglob("*") if p.is_file() and p.suffix.lower() == ".pdf"))
            self.items = [Item(file=p.name, path=str(p.relative_to(self.folder)).replace("\\", "/")) for p in files]
            meta = load_metadata(self.csv_path)
            self._emit()
            RUN_LOCK.acquire()  # one writer at a time: admin import and download watcher never overlap
            db = SessionLocal()
            try:
                ctx = self._context(db)
                for p, item in zip(files, self.items):
                    if self.cancel.is_set():
                        item.status, item.message = "erreur", "Import annulé avant ce fichier"
                        continue
                    self.current = item.path
                    self._emit()
                    t0 = time.time()
                    try:
                        self._one(db, p, item, meta, ctx)
                    except ValueError as e:  # expected, readable reason (damaged PDF, scan, Ollama down...)
                        db.rollback()
                        item.status, item.message = "erreur", str(e)
                        log.warning("%s: %s", item.path, e)
                    except Exception as e:  # unexpected: keep the traceback in the log, go on with the next file
                        db.rollback()
                        item.status, item.message = "erreur", f"Erreur inattendue : {type(e).__name__}: {e}"
                        log.exception("import failed for %s", item.path)
                    item.seconds = round(time.time() - t0, 1)
                    self._emit()
            finally:
                db.close()
                RUN_LOCK.release()
            self.state = "annulé" if self.cancel.is_set() else "terminé"
        except Exception as e:
            self.state, self.fatal = "échec", str(e)
            log.exception("import job failed")
        finally:
            self.current = ""
            self.finished_at = time.time()
            try:
                if self.write_report:
                    self._write_reports()
            except Exception as e:
                self.fatal = (self.fatal + " | " if self.fatal else "") + f"Rapport non écrit : {e}"
                log.exception("report failed")
            self._emit()
        return self.snapshot()

    def _context(self, db: Session) -> dict:
        """What is already in the base, loaded once."""
        docs = db.query(Document).all()
        legacy_first = {}  # first chunk text -> doc, for documents imported before hashes existed
        for d in docs:
            if not d.text_hash:
                first = db.query(Chunk.text).filter(Chunk.document_id == d.id, Chunk.position == 0).scalar()
                if first:
                    legacy_first[first] = d
        sample = db.query(Chunk.embedding).first()
        modules: dict[tuple, set] = {}
        for d in docs:
            m = re.match(r"^([A-Z]+) (S\d+) · (.+)$", d.category or "")
            if m:
                modules.setdefault((m.group(1), m.group(2)), set()).add(m.group(3))
            elif d.category and d.category not in {"general", "règlement"}:
                modules.setdefault(("IIR", "S5"), set()).add(d.category)  # first imports had no prefix
        return {"by_file": {d.file_hash: d for d in docs if d.file_hash},
                "by_text": {d.text_hash: d for d in docs if d.text_hash},
                "by_name": {d.filename.lower(): d for d in docs},
                "legacy_first": legacy_first, "dim": len(sample[0]) if sample else None,
                "modules": modules, "seen_file": {}, "seen_text": {}}

    def _one(self, db: Session, path: Path, item: Item, meta: dict, ctx: dict) -> None:
        data = path.read_bytes()
        item.file_hash = hashlib.sha256(data).hexdigest()
        rel_parts = list(Path(item.path).parent.parts)

        # 1) duplicates by bytes: in the base, then earlier in this run
        if (d := ctx["by_file"].get(item.file_hash)) is not None:
            item.status, item.doc_id = "doublon", d.id
            item.message = f"Fichier identique déjà dans la base : « {d.filename} » (id {d.id})"
            return
        if (other := ctx["seen_file"].get(item.file_hash)) is not None:
            item.status, item.message = "doublon", f"Même fichier que « {other} » dans ce dossier"
            return
        ctx["seen_file"][item.file_hash] = item.path

        text, item.pages, first_page = extract_pdf(data)
        th = text_hash(text)
        chunks = rag.split_text(hybrid.clean(text))  # repair garbled accents before embedding

        # 2) duplicates by content (same text, other file name or re-saved PDF)
        if (d := ctx["by_text"].get(th)) is not None:
            item.status, item.doc_id = "doublon", d.id
            item.message = f"Même contenu que « {d.filename} » (id {d.id})"
            return
        if (other := ctx["seen_text"].get(th)) is not None:
            item.status, item.message = "doublon", f"Même contenu que « {other} » dans ce dossier"
            return
        if chunks and (d := ctx["legacy_first"].get(chunks[0])) is not None:
            item.status, item.doc_id = "doublon", d.id
            item.message = f"Même contenu que « {d.filename} » (id {d.id}, importé avant les empreintes)"
            if not self.dry_run:  # remember its fingerprints so the next check is instant
                d.file_hash, d.text_hash = d.file_hash or item.file_hash, th
                d.pages = d.pages or item.pages
                db.commit()
            return
        ctx["seen_text"][th] = item.path

        # 3) metadata: CSV > folders > file name > first page > known modules
        rec = meta.get(item.path.lower()) or meta.get(item.file.lower()) or {}
        hints = [*rel_parts, item.file]
        item.filiere = (rec.get("filiere") or "").upper() or detect_filiere(*hints) \
            or detect_filiere(first_page[:600], strict=True) or self.default_filiere
        item.semester = (rec.get("semester") or "").upper().replace("SEMESTRE", "S").replace(" ", "") or None
        if item.semester and re.fullmatch(r"\d{1,2}", item.semester):
            item.semester = f"S{item.semester}"
        item.semester = item.semester or detect_semester(*hints) or detect_semester(first_page[:600])
        item.module = rec.get("module") or module_from_folders(rel_parts) or module_from_keywords(
            item.file, text, sorted(ctx["modules"].get((item.filiere, item.semester), set()))) \
            or module_from_filename(item.file)
        item.doc_type = rec.get("doc_type") or detect_doc_type(item.file, first_page)
        item.source_url = rec.get("source_url") or None
        year = ap_year(*hints, first_page[:600]) if item.filiere == "AP" and not item.semester else None
        item.category = category_of(f"AP{year}" if year else item.filiere, item.semester, item.module)
        for label, value in (("filière", item.filiere), ("semestre", item.semester or year),
                             ("module", item.module), ("type", item.doc_type)):
            if not value:
                item.warnings.append(f"{label} non détecté(e)")

        # 4) same name, different content: keep the old one unless --update
        old = ctx["by_name"].get(item.file.lower())
        if old is not None and not self.update:
            item.status, item.doc_id = "conflit", old.id
            item.message = (f"Un document « {old.filename} » (id {old.id}) existe avec un autre contenu. "
                            "Relancez avec « mettre à jour » pour le remplacer.")
            return

        if self.dry_run:
            item.status, item.chunks = "serait importé", len(chunks)
            item.message = ("remplacerait l'id %d" % old.id) if old is not None else ""
            return

        # 5) embed (with retries), write, then verify before calling it imported
        vectors = embed_with_retry(chunks, self.cancel)
        if len(vectors) != len(chunks) or any(not v for v in vectors):
            raise ValueError("Ollama a renvoyé un nombre d'embeddings incorrect")
        if ctx["dim"] and any(len(v) != ctx["dim"] for v in vectors):
            raise ValueError(f"Dimension d'embedding {len(vectors[0])} ≠ base ({ctx['dim']}) : mauvais modèle ?")
        doc = Document(filename=item.file, category=item.category, filiere=item.filiere, semester=item.semester,
                       module=item.module, doc_type=item.doc_type, source_url=item.source_url,
                       original_path=str(path), pages=item.pages, file_hash=item.file_hash, text_hash=th)
        doc.chunks = [Chunk(position=i, text=t, embedding=v) for i, (t, v) in enumerate(zip(chunks, vectors))]
        db.add(doc)
        if old is not None:
            db.delete(old)
        db.commit()
        self._verify(doc.id, len(chunks), item.file_hash, ctx["dim"] or len(vectors[0]))
        files.keep(doc.id, item.file, path)
        if old is not None:
            files.remove(old.id)

        item.status, item.doc_id, item.chunks = "importé", doc.id, len(chunks)
        item.message = f"remplace l'ancien id {old.id}" if old is not None else ""
        ctx["dim"] = ctx["dim"] or len(vectors[0])
        ctx["by_file"][item.file_hash], ctx["by_text"][th], ctx["by_name"][item.file.lower()] = doc, doc, doc
        if item.filiere and item.semester and item.module:
            ctx["modules"].setdefault((item.filiere, item.semester), set()).add(item.module)

    @staticmethod
    def _verify(doc_id: int, n_chunks: int, file_hash: str, dim: int) -> None:
        """Read back from a fresh session: the document and all its chunks must be there."""
        check = SessionLocal()
        try:
            d = check.get(Document, doc_id)
            rows = check.query(Chunk.embedding).filter(Chunk.document_id == doc_id).all()
            problems = []
            if d is None or d.file_hash != file_hash:
                problems.append("document absent après écriture")
            if len(rows) != n_chunks:
                problems.append(f"{len(rows)} passages relus au lieu de {n_chunks}")
            if any(len(r[0] or []) != dim for r in rows):
                problems.append("embedding manquant ou de mauvaise taille")
            if problems:
                if d is not None:
                    check.delete(d)
                    check.commit()
                raise ValueError("Vérification échouée, document retiré : " + ", ".join(problems))
        finally:
            check.close()

    # ---- reports
    def _write_reports(self) -> None:
        if not self.report_dir:
            return
        self.report_dir.mkdir(parents=True, exist_ok=True)
        cols = ["file", "path", "status", "message", "filiere", "semester", "module", "doc_type", "category",
                "source_url", "pages", "chunks", "doc_id", "warnings", "file_hash", "seconds"]
        heads = ["Fichier", "Chemin", "Statut", "Message", "Filière", "Semestre", "Module", "Type", "Catégorie",
                 "Source URL", "Pages", "Passages", "ID document", "Avertissements", "SHA-256", "Durée (s)"]
        with open(self.report_dir / "rapport.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")  # ; so Excel FR opens it in columns
            w.writerow(heads)
            for i in self.items:
                row = asdict(i)
                row["warnings"] = " | ".join(i.warnings)
                w.writerow([row[c] if row[c] is not None else "" for c in cols])
        snap = self.snapshot(last=0)
        (self.report_dir / "resume.json").write_text(json.dumps({k: v for k, v in snap.items() if k != "items"},
                                                                ensure_ascii=False, indent=2), encoding="utf-8")
        (self.report_dir / "rapport.html").write_text(render_html(self, snap), encoding="utf-8")


STATUS_STYLE = {"importé": ("#0a7a3d", "#e6f6ec"), "serait importé": ("#1d4ed8", "#e8efff"),
                "doublon": ("#55606e", "#eef0f3"), "conflit": ("#9a5b00", "#fff4e0"),
                "erreur": ("#b42318", "#fdecea"), "en attente": ("#55606e", "#eef0f3")}


def render_html(job: ImportJob, snap: dict) -> str:
    e = html.escape
    counts = snap["counts"]
    cards = "".join(f'<div class="card"><b>{counts.get(k, 0)}</b><span>{k}</span></div>'
                    for k in ("importé", "serait importé", "doublon", "conflit", "erreur") if counts.get(k) or k in ("importé", "erreur"))
    rows = []
    for i in job.items:
        fg, bg = STATUS_STYLE.get(i.status, STATUS_STYLE["en attente"])
        src = f'<a href="{e(i.source_url)}">lien</a>' if i.source_url and i.source_url.startswith(("http://", "https://")) else e(i.source_url or "")
        warn = "<br>".join(e(w) for w in i.warnings)
        rows.append(
            f'<tr data-s="{e(i.status)}"><td><span class="st" style="color:{fg};background:{bg}">{e(i.status)}</span></td>'
            f'<td><b>{e(i.file)}</b><div class="mut">{e(i.path)}</div></td><td>{e(i.category or "")}</td>'
            f'<td>{e(i.doc_type or "")}</td><td class="n">{i.pages or ""}</td><td class="n">{i.chunks or ""}</td>'
            f'<td>{src}</td><td>{e(i.message)}<div class="warn">{warn}</div></td><td class="n">{i.doc_id or ""}</td></tr>')
    started = datetime.fromtimestamp(job.started_at).strftime("%d/%m/%Y %H:%M") if job.started_at else ""
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>Rapport d'import</title>
<style>
body{{font-family:Inter,Segoe UI,Arial,sans-serif;margin:32px;color:#14213d;background:#f7f8fb}}
h1{{margin:0 0 4px}} .mut{{color:#5b6576;font-size:12px}} .warn{{color:#9a5b00;font-size:12px}}
.cards{{display:flex;gap:12px;margin:20px 0;flex-wrap:wrap}} .card{{background:#fff;border:1px solid #dde2ea;border-radius:12px;padding:12px 18px;min-width:110px}}
.card b{{display:block;font-size:26px}} .card span{{color:#5b6576;font-size:13px}}
table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid #dde2ea;border-radius:12px;overflow:hidden;font-size:13px}}
th,td{{padding:8px 10px;border-bottom:1px solid #eef0f3;text-align:left;vertical-align:top}} th{{background:#eef1f7;font-size:12px}}
.n{{text-align:right;font-variant-numeric:tabular-nums}} .st{{padding:2px 8px;border-radius:999px;font-weight:600;font-size:12px;white-space:nowrap}}
select{{padding:6px;margin-bottom:12px}}
</style></head><body>
<h1>Rapport d'import{" (simulation)" if job.dry_run else ""}</h1>
<div class="mut">Dossier : {e(str(job.folder))} · CSV : {e(str(job.csv_path) if job.csv_path else "aucun")} · Début : {started} ·
Durée : {snap['elapsed']} s · État : {e(snap['state'])}{" · Erreur : " + e(job.fatal) if job.fatal else ""}</div>
<div class="cards"><div class="card"><b>{snap['total']}</b><span>PDF trouvés</span></div>{cards}</div>
<label>Filtrer : <select onchange="for(const r of document.querySelectorAll('tbody tr'))r.style.display=!this.value||r.dataset.s===this.value?'':'none'">
<option value="">tous</option>{''.join(f'<option>{e(k)}</option>' for k in counts)}</select></label>
<table><thead><tr><th>Statut</th><th>Fichier</th><th>Catégorie</th><th>Type</th><th class="n">Pages</th><th class="n">Passages</th>
<th>Source</th><th>Détail</th><th class="n">ID</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<p class="mut">Un fichier n'est compté « importé » qu'après relecture en base de ses passages et embeddings.</p>
</body></html>"""


# ---------------------------------------------------------------- admin API (one job at a time)

_job: ImportJob | None = None
_lock = threading.Lock()


class ImportIn(BaseModel):
    folder: str
    csv_path: str | None = None
    dry_run: bool = False
    update: bool = False
    default_filiere: str | None = None


def router(require_admin) -> APIRouter:
    r = APIRouter(prefix="/api/admin/import", tags=["import"], dependencies=[Depends(require_admin)])

    @r.post("", status_code=202)
    def start(body: ImportIn):
        global _job
        with _lock:
            if _job and _job.state == "en cours":
                raise HTTPException(409, "Un import est déjà en cours")
            try:
                _job = ImportJob(body.folder, body.csv_path or None, body.dry_run, body.update, body.default_filiere)
            except ValueError as e:
                raise HTTPException(400, str(e))
            threading.Thread(target=_job.run, name="folder-import", daemon=True).start()
        return {"started": True}

    @r.get("/status")
    def status():
        return _job.snapshot() if _job else {"state": "aucun", "items": [], "counts": {}, "total": 0, "done": 0}

    @r.post("/cancel")
    def cancel():
        if not _job or _job.state != "en cours":
            raise HTTPException(409, "Aucun import en cours")
        _job.cancel.set()
        return {"cancelling": True}

    @r.get("/reports")
    def reports():
        if not REPORTS_DIR.is_dir():
            return []
        out = []
        for d in sorted(REPORTS_DIR.iterdir(), reverse=True):
            if d.is_dir() and (d / "resume.json").is_file():
                info = json.loads((d / "resume.json").read_text(encoding="utf-8"))
                out.append({"id": d.name, **{k: info.get(k) for k in ("folder", "dry_run", "total", "counts", "state", "elapsed")}})
        return out[:50]

    @r.get("/reports/{report_id}/{name}")
    def report_file(report_id: str, name: str):
        if not re.fullmatch(r"\d{8}-\d{6}(-simulation)?", report_id) or name not in {"rapport.csv", "rapport.html"}:
            raise HTTPException(404, "Rapport introuvable")
        f = REPORTS_DIR / report_id / name
        if not f.is_file():
            raise HTTPException(404, "Rapport introuvable")
        return FileResponse(f, filename=f"import-{report_id}-{name}",
                            media_type="text/csv" if name.endswith(".csv") else "text/html")

    return r


# ---------------------------------------------------------------- CLI

def _cli_progress(job: ImportJob) -> None:
    s = job.snapshot(last=1)
    if s["items"] and s["done"] and s["items"][-1]["path"] != getattr(job, "_last_printed", None):
        it = s["items"][-1]
        job._last_printed = it["path"]
        extra = f" → {it['category']}" if it["status"] in ("importé", "serait importé") else ""
        print(f"\r[{s['done']:>4}/{s['total']}] {it['status']:<15} {it['path']}{extra}"
              + (f"  ({it['message']})" if it["message"] and it["status"] != "importé" else ""), flush=True)
    if job.state == "en cours" and job.current:
        eta = f" · reste ~{s['eta']} s" if s["eta"] else ""
        print(f"\r  … {s['done']}/{s['total']} traités{eta} · en cours : {job.current[:70]}", end="", flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Importer un dossier de PDF dans la base de l'assistant.")
    ap.add_argument("folder")
    ap.add_argument("--csv", help="fichier CSV de métadonnées (par défaut : metadata.csv dans le dossier)")
    ap.add_argument("--dry-run", action="store_true", help="simulation : détecte et vérifie, n'écrit rien")
    ap.add_argument("--update", action="store_true", help="remplace un document de même nom au contenu différent")
    ap.add_argument("--filiere", help="filière par défaut si non détectée (ex. IIR)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s %(name)s: %(message)s")  # per-file errors are in the report
    init_db()
    try:
        job = ImportJob(a.folder, a.csv, a.dry_run, a.update, a.filiere, on_progress=_cli_progress)
    except ValueError as e:
        print(f"Erreur : {e}", file=sys.stderr)
        return 2
    try:
        s = job.run()
    except KeyboardInterrupt:
        job.cancel.set()
        return 130
    print("\n\nRésumé :", ", ".join(f"{k} {v}" for k, v in s["counts"].items()) or "aucun PDF", f"· {s['elapsed']} s")
    if job.report_dir:
        print(f"Rapports : {job.report_dir / 'rapport.html'}\n           {job.report_dir / 'rapport.csv'}")
    return 1 if s["state"] == "échec" else 0


if __name__ == "__main__":
    sys.exit(main())
