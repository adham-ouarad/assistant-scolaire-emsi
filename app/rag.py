"""Ingestion (chunk + embed) and retrieval-augmented answering."""
import io
import re

import numpy as np
from pypdf import PdfReader
from sqlalchemy.orm import Session

from . import hybrid, ollama_client, verify
from .config import settings
from .db import Chunk, Document

NO_ANSWER = "NO_ANSWER"

SYSTEM_PROMPT = f"""Tu es l'assistant scolaire de l'établissement.
Réponds UNIQUEMENT à partir du CONTEXTE fourni (cours, examens, règlement, emplois du temps, annonces...).
- Sois bref, clair et précis : en général 3 à 8 phrases ou une courte liste. Cite le document quand c'est utile.
- Si l'élève demande « le cours » ou « un document » entier, résume les points clés du CONTEXTE
  et indique le nom du document à consulter (tu ne peux pas envoyer le fichier).
- Si le contexte ne contient pas la réponse, réponds exactement: {NO_ANSWER}
- N'invente jamais de dates, de notes ou de règles."""

LANG_RULE = {
    "francais": "Réponds en français.",
    "arabe": "Réponds en arabe.",
    "darija": ("L'élève a écrit en darija marocaine. Réponds en français simple et clair, avec des phrases courtes "
               "et des listes à puces si utile. Ne mélange pas les langues."),
}

# Frequent words of Moroccan Darija written in Latin letters ("arabizi").
DARIJA_WORDS = {
    "chno", "chnou", "chnowa", "chnahuwa", "chnahiya", "ach", "achno", "wach", "kifach", "kifash", "fin", "fen",
    "imta", "3lach", "elach", "3la", "bghit", "bghiti", "bghet", "bgheit", "baghi", "3tini", "eatini", "atini",
    "a3tini", "dyal", "dial", "dyali", "dyalo", "dyalha", "hada", "hadi", "had", "hadchi", "dakchi", "kayn",
    "kayna", "makaynch", "ma3ndich", "3ndi", "eandi", "3andi", "fhmni", "fhemni", "fahmni", "chr7", "chre7",
    "chra7", "chre7li", "goli", "gul", "guleya", "golia", "nta", "nti", "ana", "wakha", "wkha", "safi",
    "bzaf", "chwiya", "daba", "db", "mzyan", "kifma", "3afak", "afak", "tseft", "seft", "sift", "leya", "lia",
}
_NUMERALS = set("3795")  # 3=ع 7=ح 9=ق 5=خ inside words


def detect_language(text: str) -> str:
    if any("\u0600" <= ch <= "\u06ff" for ch in text):
        return "arabe"
    words = ["".join(c for c in w.lower() if c.isalnum()) for w in text.split()]
    hits = sum(w in DARIJA_WORDS for w in words)
    hits += sum(1 for w in words if any(c in _NUMERALS for c in w) and any(c.isalpha() for c in w))
    return "darija" if hits >= 1 else "francais"


# Darija -> French phrase book. Longest phrases first; technical words (SQL, trigger...) pass through.
DARIJA_FR = [
    ("kaytsed", "ferme"), ("kaysed", "ferme"), ("katsed", "ferme"), ("kaytsedd", "ferme"),
    ("kayt7el", "ouvre"), ("kay7el", "ouvre"), ("kat7el", "ouvre"),
    ("ach kaydir", "que fait"), ("ach kadir", "que fait"), ("ach howa", "qu'est-ce que"), ("ach hiya", "qu'est-ce que"),
    ("chno howa", "qu'est-ce que"), ("chno hiya", "qu'est-ce que"), ("wach kayn", "est-ce qu'il y a"),
    ("wach kayna", "est-ce qu'il y a"), ("ma3ndich", "je n'ai pas"), ("makaynch", "il n'y a pas"),
    ("chnahuwa", "qu'est-ce que"), ("chnahiya", "qu'est-ce que"), ("chnowa", "qu'est-ce que"), ("chnou", "quoi"),
    ("chno", "quoi"), ("achno", "quoi"), ("ach", "quoi"), ("kifach", "comment"), ("kifash", "comment"),
    ("3lach", "pourquoi"), ("elach", "pourquoi"), ("imta", "quand"), ("fin", "où"), ("fen", "où"), ("wach", "est-ce que"),
    ("3tini", "donne-moi"), ("a3tini", "donne-moi"), ("eatini", "donne-moi"), ("atini", "donne-moi"),
    ("fhmni", "explique-moi"), ("fhemni", "explique-moi"), ("fahmni", "explique-moi"), ("chre7li", "explique-moi"),
    ("chr7", "explique"), ("chre7", "explique"), ("chra7", "explique"), ("goli", "dis-moi"), ("guleya", "dis-moi"),
    ("golia", "dis-moi"), ("bghit", "je veux"), ("bghiti", "tu veux"), ("bghet", "je veux"), ("baghi", "je veux"),
    ("kaydir", "fait"), ("kadir", "fait"), ("kayn", "il y a"), ("kayna", "il y a"), ("dyal", "de"), ("dial", "de"),
    ("dyali", "mon"), ("hada", "ce"), ("hadi", "cette"), ("had", "ce"), ("hadchi", "cela"), ("bin", "entre"),
    ("f", "dans"), ("fl", "dans le"), ("l", "le"), ("w", "et"), ("o", "et"), ("3la", "sur"), ("m3a", "avec"),
    ("bzaf", "beaucoup"), ("mzyan", "bien"), ("daba", "maintenant"), ("db", "maintenant"), ("ana", "je"),
    ("3afak", "s'il te plaît"), ("afak", "s'il te plaît"), ("kifma", "comme"), ("mn", "de"), ("men", "de"),
    ("ghiyab", "absence"), ("lghiyab", "absence"), ("ghiab", "absence"), ("lghiab", "absence"), ("ghyab", "absence"),
    ("njustifier", "justifier"), ("n", "je"), ("lbab", "portail"),
]


def to_french(question: str) -> str:
    """Rewrite a darija question word by word so it matches the (French) course chunks."""
    words = question.replace("?", " ?").split()
    out, i = [], 0
    while i < len(words):
        for phrase, fr in DARIJA_FR:
            n = len(phrase.split())
            if " ".join(w.lower() for w in words[i:i + n]) == phrase:
                out.append(fr); i += n
                break
        else:
            out.append(words[i]); i += 1
    return " ".join(out).replace(" ?", " ?")


# ---------- ingestion ----------

def extract_text(filename: str, content: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if name.endswith((".txt", ".md", ".csv")):
        return content.decode("utf-8", errors="ignore")
    raise ValueError("Format non supporté (pdf, txt, md, csv)")


def split_text(text: str, size: int | None = None, overlap: int | None = None) -> list[str]:
    size = size or settings.chunk_size
    overlap = settings.chunk_overlap if overlap is None else overlap
    text = " ".join(text.split())
    if not text:
        return []
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):  # try to cut on a sentence/word boundary
            cut = max(text.rfind(". ", start, end), text.rfind(" ", start, end))
            if cut > start + size // 2:
                end = cut + 1
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]


def ingest(db: Session, filename: str, content: bytes, category: str = "general") -> Document:
    chunks = split_text(hybrid.clean(extract_text(filename, content)))
    if not chunks:
        raise ValueError("Document vide")
    vectors = ollama_client.embed(chunks)
    doc = Document(filename=filename, category=category)
    doc.chunks = [Chunk(position=i, text=t, embedding=v) for i, (t, v) in enumerate(zip(chunks, vectors))]
    db.add(doc)
    db.commit()
    db.refresh(doc)
    from . import files
    files.keep(doc.id, filename, content)
    return doc


# ---------- retrieval ----------

# hybrid gate: answer only if the question's important words are in a found passage, or the meaning
# match is very strong (paraphrase, darija). Tuned on app/data/eval_questions.json (python -m app.evaluate).
GATE_COVERAGE = 0.5
GATE_COSINE_WITH_WORDS = 0.55
GATE_COSINE_ALONE = 0.75
KEEP_COSINE = 0.5           # passages below this similarity and without the question's words are noise


RULES_CATEGORY = "règlement"
# School-life questions (absence, gate, exam dates...). Short words like "examen" match dozens of course PDFs
# better than the school rules, so these questions are searched in the rules only.
# "absence de/d'" is left out: it is usually technical ("absence de collision").
SCHOOL_LIFE = re.compile(
    r"\babsences?\b(?!\s+(?:de\b|d['’]))|\babsente?s?\b|\bportail\b|\bblouse\b|\brèglement\b|\bcertificat médical\b"
    r"|\b(?:quand|dates?)\b.*\b(?:examens?|contrôles?)\b|\bexamens? semestriels?\b"
    r"|\b(?:rate|raté|rater|manqué|manque|manquer)\b.*\b(?:examen|contrôle)\b|\bheures?\b.*\bcours\b", re.IGNORECASE)


def rules_search(db: Session, query: str, k: int) -> list[tuple[Chunk, float]]:
    rows = db.query(Chunk).join(Document).filter(Document.category == RULES_CATEGORY).all()
    return [(c, s) for c, s in _rank(rows, query, k) if s >= settings.min_score] if rows else []


def retrieve(db: Session, query: str, k: int | None = None) -> dict:
    """Best passages for the query and whether they are good enough to answer from.

    Returns {"hits": [(chunk, cosine)], "confident": bool, "missing": [question words unknown to the base]}.
    """
    k = k or settings.top_k
    if SCHOOL_LIFE.search(query) and (rules := rules_search(db, query, k)):
        return {"hits": rules, "confident": True, "missing": []}
    if settings.search_mode != "hybrid":
        hits = semantic_search(db, query, k)
        return {"hits": hits, "confident": bool(hits) and hits[0][1] >= settings.min_score, "missing": []}
    found, missing = hybrid.search(db, ollama_client.embed([query])[0], query, k, ignore=DARIJA_WORDS)
    if not found:
        return {"hits": [], "confident": False, "missing": missing}
    best_cov = max(h.coverage for h in found)
    top_cos = max(h.cosine for h in found)
    confident = (best_cov >= GATE_COVERAGE and top_cos >= GATE_COSINE_WITH_WORDS) or top_cos >= GATE_COSINE_ALONE
    keep = [h for h in found if h.cosine >= KEEP_COSINE or h.coverage >= GATE_COVERAGE]
    chunks = {c.id: c for c in db.query(Chunk).filter(Chunk.id.in_([h.chunk_id for h in keep])).all()}
    hits = [(chunks[h.chunk_id], h.cosine) for h in keep if h.chunk_id in chunks]
    return {"hits": hits, "confident": confident and bool(hits), "missing": missing,
            "details": [{"cosine": round(h.cosine, 3), "coverage": round(h.coverage, 2), "bm25": round(h.keyword, 1)} for h in found]}


def search(db: Session, query: str, k: int | None = None) -> list[tuple[Chunk, float]]:
    """Best passages for the query, each with its cosine similarity."""
    return retrieve(db, query, k)["hits"]


def semantic_search(db: Session, query: str, k: int | None = None) -> list[tuple[Chunk, float]]:
    k = k or settings.top_k
    rows = db.query(Chunk).all()
    return _rank(rows, query, k) if rows else []


def _rank(rows: list[Chunk], query: str, k: int) -> list[tuple[Chunk, float]]:
    q = np.asarray(ollama_client.embed([query])[0], dtype=np.float32)
    m = np.asarray([r.embedding for r in rows], dtype=np.float32)
    scores = (m @ q) / (np.linalg.norm(m, axis=1) * np.linalg.norm(q) + 1e-10)
    best = np.argsort(-scores)[:k]
    return [(rows[i], float(scores[i])) for i in best]


MESSAGES = {
    "francais": {
        "none": "Je n'ai pas trouvé cette information dans les documents de l'école. "
                "Voulez-vous créer un ticket pour qu'un membre de l'administration vous réponde ?",
        "unsure": "Les documents disponibles ne permettent pas de répondre avec certitude. "
                  "Je vous propose de créer un ticket.",
    },
    "darija": {
        "none": "Ma-l9itch had l-ma3louma f les documents dyal l-école. "
                "Bghiti tcréé ticket bach chi wa7ed men l-administration yjawbek ?",
        "unsure": "Les documents li 3ndi ma-kafyinch bach njawbek b ti9a. Ila bghiti, créé ticket.",
    },
}
MESSAGES["arabe"] = MESSAGES["francais"]


def _short_history(history: list[dict] | None) -> list[dict]:
    # the last 2 exchanges, each cut short: keeps the prompt inside the small context the GPU can hold
    out = []
    for m in (history or [])[-4:]:
        text = m.get("content") or ""
        out.append({"role": m["role"], "content": text if len(text) <= 700 else text[:700] + "…"})
    return out


def prepare(db: Session, question: str, history: list[dict] | None = None) -> dict:
    """Search the documents and build the prompt. Returns {"result": ...} when there is nothing to ask the model."""
    lang = detect_language(question)
    query = to_french(question) if lang == "darija" else question
    found = retrieve(db, query)
    good = found["hits"] if found["confident"] else []
    sources = [
        {"document": c.document.filename, "document_id": c.document.id, "score": round(s, 3), "excerpt": hybrid.clean(c.text)[:200],
         "category": c.document.category, "doc_type": c.document.doc_type, "source_url": c.document.source_url}
        for c, s in good
    ]
    if not good:
        return {"result": {"answer": MESSAGES[lang]["none"], "sources": [], "confident": False, "suggest_ticket": True}}

    context = "\n\n".join(f"[{c.document.filename}" + (f" · {c.document.doc_type}" if c.document.doc_type else "")
                            + f" · {c.document.category}]\n{hybrid.clean(c.text)}" for c, _ in good)
    asked = query
    messages = [{"role": "system", "content": f"{SYSTEM_PROMPT}\n- {LANG_RULE[lang]}"}]
    messages += _short_history(history)
    messages.append({"role": "user", "content": f"CONTEXTE:\n{context}\n\nQUESTION: {asked}\n\n{LANG_RULE[lang]}"})
    return {"messages": messages, "lang": lang, "query": query, "good": good, "sources": sources}


def finish(db: Session, prep: dict, reply: str) -> dict:
    """Turn the model's reply into the answer: refusals, then the check against the passages."""
    lang, query, good, sources = prep["lang"], prep["query"], prep["good"], prep["sources"]
    reply = reply.strip()
    if NO_ANSWER in reply:
        return {"answer": MESSAGES[lang]["unsure"], "sources": sources, "confident": False, "suggest_ticket": True}
    result = {"answer": reply, "sources": sources, "confident": True, "suggest_ticket": False}
    if settings.verify_answers:
        try:
            ix = hybrid.get_index(db)
            check = verify.check(reply, [c.text for c, _ in good], query, ix.idf if ix else None)
        except ollama_client.OllamaError:
            check = None  # the answer is still useful; it is just not verified this time
        if check:
            result["verified"] = check["verdict"]
            if check["verdict"] == "reject":  # mostly not in the documents: probably invented
                return {**result, "answer": MESSAGES[lang]["unsure"], "confident": False, "suggest_ticket": True,
                        "unsupported": check["unsupported"]}
            if check["verdict"] == "partial":
                result["unsupported"] = check["unsupported"]
    return result


def answer(db: Session, question: str, history: list[dict] | None = None) -> dict:
    prep = prepare(db, question, history)
    if "result" in prep:
        return prep["result"]
    return finish(db, prep, ollama_client.chat(prep["messages"]))
