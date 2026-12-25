"""Hybrid retrieval: embeddings (meaning) + BM25 (exact words), fused by reciprocal rank.

Embeddings alone miss precise terms ("simplexe", "C#", "vue matérialisée") and give every question,
even "recette de tajine", a similarity of ~0.6 with some passage. BM25 finds the exact words, and its
term coverage tells whether the question's important words really are in the passage: that is what
decides between answering and "I don't know".

The index (normalised embedding matrix + BM25 statistics) lives in memory and is rebuilt only when
the chunks table changes, instead of reading 2500 embeddings from SQLite on every question.
"""
import difflib
import math
import re
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass

import numpy as np
from sqlalchemy import func
from sqlalchemy.orm import Session

from .db import Chunk

RRF_K = 60                 # standard reciprocal-rank-fusion constant
KEYWORD_WEIGHT = 1.5       # weight of the BM25 ranking in the fusion (embeddings = 1)
BM25_K1, BM25_B = 1.5, 0.75
SPELLING_OK = 0.83         # how close a misspelled word must be to a word of the documents
COVERS = 0.5               # share of the question's information that makes a passage relevant (= rag.GATE_COVERAGE)
MIN_LETTER_RATIO = 0.6     # below this a passage is font garbage or a page of "……" blanks
# some PDFs use a font whose accents come out as other letters (gØnØral, systŁme, requŒte, coßt)
MOJIBAKE = str.maketrans({"Ø": "é", "Ł": "è", "Œ": "ê", "ß": "û"})
STOPWORDS = set("""
a au aux avec ce ces cet cette c d dans de des du elle elles en entre est et etre eux il ils je la le les leur
leurs lui l m ma mais me meme mes moi mon ne nos notre nous on ou par pas pour qu que qui sa se ses son sur
ta te tes toi ton tu un une vos votre vous y quel quelle quels quelles quoi comment pourquoi quand combien
ou sont peut peuvent faut fait faire sert servir donne donner dire explique expliquer definir definition
difference qu'est est-ce c'est the of to and is in what how why which role utilise utiliser lors avoir
plus tres bien chaque tout tous toutes autre autres meme ainsi alors donc car si non oui
""".split())


def clean(text: str) -> str:
    return text.translate(MOJIBAKE) if sum(text.count(c) for c in "ØŁŒ") >= 2 else text


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))


def tokens(text: str) -> list[str]:
    t = unicodedata.normalize("NFKD", clean(text).lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    out = []
    for w in re.findall(r"[a-z0-9][a-z0-9#+_.]*[a-z0-9#+]|[a-z0-9]", t):
        w = w.strip("._")
        if len(w) < 2 and not w.isdigit() or w in STOPWORDS:
            continue
        out.append(w[:-1] if len(w) > 4 and w.endswith("s") and w.isalpha() else w)  # crude plural folding
    return out


def readable(text: str) -> bool:
    chars = [c for c in text if not c.isspace()]
    return bool(chars) and sum(c.isalpha() for c in chars) / len(chars) >= MIN_LETTER_RATIO


@dataclass
class Index:
    key: tuple
    ids: np.ndarray            # chunk ids, row order of everything below
    emb: np.ndarray            # L2-normalised embeddings
    tf: list[Counter]
    lengths: np.ndarray
    avgdl: float
    idf: dict[str, float]
    postings: dict[str, list[int]]
    skipped: int
    surface: dict[str, str]    # word without accents -> how the documents write it (methode -> méthode)


_lock = threading.Lock()
_index: Index | None = None


def _key(db: Session) -> tuple:
    return tuple(db.query(func.count(Chunk.id), func.max(Chunk.id), func.sum(Chunk.document_id)).one())


def get_index(db: Session) -> Index | None:
    global _index
    key = _key(db)
    if _index is not None and _index.key == key:
        return _index
    with _lock:
        if _index is not None and _index.key == key:
            return _index
        rows = db.query(Chunk.id, Chunk.text, Chunk.embedding).all()
        keep = [r for r in rows if readable(r.text)]
        if not keep:
            _index = None
            return None
        emb = np.asarray([r.embedding for r in keep], dtype=np.float32)
        emb /= np.linalg.norm(emb, axis=1, keepdims=True) + 1e-10
        tf = [Counter(tokens(r.text)) for r in keep]
        df: Counter = Counter()
        postings: dict[str, list[int]] = {}
        for i, c in enumerate(tf):
            df.update(c.keys())
            for w in c:
                postings.setdefault(w, []).append(i)
        forms: dict[str, Counter] = {}
        for r in keep:
            for raw in re.findall(r"[^\W\d_]{4,}", clean(r.text).lower()):
                if not raw.isascii():
                    forms.setdefault(fold(raw), Counter())[raw] += 1
        # only when the accented form is the usual one ("marche" stays "marche" even if "marché" exists)
        surface = {f: c.most_common(1)[0][0] for f, c in forms.items()
                   if c.most_common(1)[0][1] >= sum(t.get(f, 0) for t in (tf[i] for i in postings.get(f, ()))) / 2}
        n = len(keep)
        lengths = np.asarray([sum(c.values()) for c in tf], dtype=np.float32)
        _index = Index(key=key, ids=np.asarray([r.id for r in keep]), emb=emb, tf=tf, lengths=lengths,
                       avgdl=float(lengths.mean()) or 1.0,
                       idf={w: math.log(1 + (n - d + 0.5) / (d + 0.5)) for w, d in df.items()},
                       postings=postings, skipped=len(rows) - len(keep), surface=surface)
        return _index


def bm25(ix: Index, terms: list[str]) -> np.ndarray:
    scores = np.zeros(len(ix.ids), dtype=np.float32)
    for w in set(terms):
        for i in ix.postings.get(w, ()):
            f = ix.tf[i][w]
            scores[i] += ix.idf[w] * f * (BM25_K1 + 1) / (f + BM25_K1 * (1 - BM25_B + BM25_B * ix.lengths[i] / ix.avgdl))
    return scores


def coverage(ix: Index, terms: list[str], row: int, missing: list[str]) -> float:
    """Share of the question's information (IDF-weighted) whose words appear in this passage.

    A word that appears in no document at all ("tajine", "football") counts as the rarest word:
    a question about it cannot be answered from the courses, whatever else matches."""
    known = [w for w in set(terms) if w in ix.idf]
    rare = max(ix.idf.values()) if ix.idf else 1.0
    total = sum(ix.idf[w] for w in known) + rare * len(missing)
    return sum(ix.idf[w] for w in known if ix.tf[row].get(w)) / total if total else 0.0


def fix_spelling(ix: Index, query: str, known: set[str] = frozenset()) -> str:
    """Replace a misspelled word ("algoritme", "lheritge") by the closest word of the documents.
    Only words found nowhere are touched, and only for a very close match, so "tajine" stays "tajine"."""
    out = []
    for raw in query.split():
        if raw.isascii() and raw.lower() in ix.surface and raw.lower() not in known:
            out.append(ix.surface[raw.lower()])  # the meaning search is sensitive to accents
            continue
        w = (tokens(raw) or [""])[0]
        if len(tokens(raw)) != 1 or len(w) < 5 or not w.isalpha() or w in ix.idf or w in known:
            out.append(raw)
            continue
        best, score = None, SPELLING_OK if len(w) > 5 else 0.88
        for t in ([w, w[1:]] if w[0] in "ld" else [w]):  # "lheritage" = l'héritage
            if t in ix.idf:
                best = t
                break
            for c in (*ix.idf, *known):
                if c[0] == t[0] and abs(len(c) - len(t)) <= 2 and c.isalpha():
                    m = difflib.SequenceMatcher(None, t, c, autojunk=False)
                    if m.real_quick_ratio() > score and m.quick_ratio() > score and (r := m.ratio()) > score:
                        best, score = c, r
        out.append(ix.surface.get(best, best) if best else raw)
    return " ".join(out)


@dataclass
class Hit:
    chunk_id: int
    cosine: float
    keyword: float      # BM25 score
    coverage: float     # 0..1, see coverage()
    fused: float


def search(db: Session, query_vec: list[float], query: str, k: int, pool: int = 50,
           ignore: set[str] = frozenset(), loose: bool = False) -> tuple[list[Hit], list[str]]:
    ix = get_index(db)
    if ix is None:
        return [], []
    q = np.asarray(query_vec, dtype=np.float32)
    cos = ix.emb @ (q / (np.linalg.norm(q) + 1e-10))
    terms = tokens(query)
    topic = [w for w in terms if w not in ignore and w.isalpha()] or terms  # what the question is about
    kw = bm25(ix, topic)
    fused = np.zeros(len(ix.ids), dtype=np.float32)
    for scores, weight in ((cos, 1.0), (kw, KEYWORD_WEIGHT)):
        top = np.argsort(-scores)[:pool]
        top = top[scores[top] > 0]
        fused[top] += weight / (RRF_K + np.arange(1, len(top) + 1))
    best = np.argsort(-fused)[:k]
    # A rare word can lose to a common one ("méthode du simplexe" found passages on "méthode"): when no chosen
    # passage covers the question, the last place goes to the one that covers it best.
    if len(best) and topic:
        cover = lambda i: coverage(ix, topic, i, [])
        pool_kw = [i for i in np.argsort(-kw)[:pool] if kw[i] > 0]
        if pool_kw and max(cover(i) for i in best) < COVERS:
            rescue = max(pool_kw, key=lambda i: (round(cover(i), 2), cos[i]))
            if cover(rescue) >= COVERS:
                best = np.array([rescue, *best[:-1]])
    # real words that exist nowhere in the documents are the strongest sign of an off-topic question
    # (darija left untranslated and typos with digits are not counted)
    missing = [w for w in dict.fromkeys(terms) if w not in ix.idf and w.isalpha() and len(w) >= 4 and w not in ignore]
    if loose and any(w in ix.idf for w in topic):  # darija: an unknown word is usually untranslated darija, not the topic
        missing = []
    hits = [Hit(int(ix.ids[i]), float(cos[i]), float(kw[i]), coverage(ix, topic, i, missing), float(fused[i])) for i in best]
    return hits, missing
