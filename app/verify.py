"""Check a generated answer against the passages it was written from, sentence by sentence.

A sentence is "supported" when its important words are in the passages (lexical) or when it says
the same thing as one passage sentence (semantic, embeddings). The answer then gets a verdict:
  ok      - (almost) everything is in the documents;
  partial - some sentences are not: the answer is shown with a warning and those sentences listed;
  reject  - most of it is not: it is probably invented, the student gets "not sure" + ticket instead.
Thresholds are calibrated on app/data/eval_questions.json (see python -m app.evaluate --answers).
"""
import re

import numpy as np

from . import hybrid, ollama_client

MIN_TOKENS = 3            # shorter sentences ("En résumé :", "Voici :") are not checked
# calibrated on 41 real answers checked against their own passages (true) and against the passages of
# another question (invented): 37 true answers pass, 3 get a warning, 1 is replaced; 36/41 invented are replaced
LEXICAL_OK = 0.6          # share of the sentence's information (IDF-weighted) found in the passages
SEMANTIC_OK = 0.75        # cosine with the closest passage sentence
REJECT_BELOW = 0.34       # supported share of the answer under which it is replaced
WARN_BELOW = 0.6          # ... under which it is shown with a warning
PREFIX = 6                # "stocke"/"stockent"/"stockage" count as the same word


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;:])\s+|\n+", text)
    out = []
    for p in parts:
        p = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", p).strip(" *_#")
        if p:
            out.append(p)
    return out


def _weights(words: list[str], idf: dict[str, float], rare: float) -> dict[str, float]:
    return {w: idf.get(w, rare) for w in set(words)}


def check(answer: str, passages: list[str], question: str = "", idf: dict[str, float] | None = None) -> dict:
    """Returns {"verdict", "supported", "checked", "unsupported": [sentences], "details": [...]}."""
    idf = idf or {}
    rare = max(idf.values()) if idf else 1.0
    ctx_text = "\n".join(hybrid.clean(p) for p in passages)
    ctx_tokens = set(hybrid.tokens(ctx_text))
    ctx_prefixes = {t[:PREFIX] for t in ctx_tokens if len(t) >= PREFIX}
    asked = set(hybrid.tokens(question))

    claims = []
    for s in sentences(answer):
        words = [w for w in hybrid.tokens(s) if w not in asked]  # repeating the question proves nothing
        if len(words) >= MIN_TOKENS and not s.rstrip().endswith(":"):  # "Voici les étapes :" announces, claims nothing
            claims.append((s, words))
    if not claims:
        return {"verdict": "ok", "supported": 1.0, "checked": 0, "unsupported": [], "details": []}

    ctx_sents = [s for s in sentences(ctx_text) if len(hybrid.tokens(s)) >= MIN_TOKENS][:120]
    vecs = ollama_client.embed([s for s, _ in claims] + ctx_sents) if ctx_sents else []
    sem = np.zeros(len(claims))
    if ctx_sents:
        m = np.asarray(vecs, dtype=np.float32)
        m /= np.linalg.norm(m, axis=1, keepdims=True) + 1e-10
        sem = (m[:len(claims)] @ m[len(claims):].T).max(axis=1)

    details, unsupported, n_ok = [], [], 0
    for (s, words), cos in zip(claims, sem):
        w = _weights(words, idf, rare)
        found = sum(v for t, v in w.items() if t in ctx_tokens or (len(t) >= PREFIX and t[:PREFIX] in ctx_prefixes))
        lex = found / sum(w.values())
        ok = lex >= LEXICAL_OK or cos >= SEMANTIC_OK
        n_ok += ok
        if not ok:
            unsupported.append(s)
        details.append({"sentence": s, "lexical": round(lex, 2), "semantic": round(float(cos), 3), "ok": bool(ok)})
    share = n_ok / len(claims)
    verdict = "reject" if share < REJECT_BELOW else "partial" if share < WARN_BELOW else "ok"
    return {"verdict": verdict, "supported": round(share, 2), "checked": len(claims),
            "unsupported": unsupported, "details": details}
