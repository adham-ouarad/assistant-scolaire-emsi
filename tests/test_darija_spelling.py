"""Darija written in any way, misspelled words and missing accents still reach the right passages."""
from collections import Counter

import numpy as np
import pytest

from app import hybrid, rag


@pytest.mark.parametrize("q,expected", [
    ("chno lfer9 bin tcp w udp", "différence"), ("chno lfarq bin tcp w udp", "différence"),
    ("nqder ndir had lexercice", "je peux"), ("n9der ndir had lexercice", "je peux"),
    ("kifach ntsejel f emsi", "inscription"), ("ila kont mrid", "malade"),
])
def test_same_word_spelled_differently(q, expected):
    assert rag.detect_language(q) == "darija" and expected in rag.to_french(q)


def test_french_questions_are_not_taken_for_darija():
    for q in ["Comment calculer la note finale ?", "Quelle est la différence entre un tableau et une liste ?", "Un exemple simple de boucle",
              "Le module de Java en 3e année au S5 ?"]:
        assert rag.detect_language(q) == "francais", q


def index(*texts):
    tf = [Counter(hybrid.tokens(t)) for t in texts]
    words = {w for c in tf for w in c}
    return hybrid.Index(key=(), ids=np.arange(len(texts)), emb=np.ones((len(texts), 2), dtype=np.float32), tf=tf,
                        lengths=np.array([sum(c.values()) for c in tf]), avgdl=5.0, idf={w: 1.0 for w in words},
                        postings={w: [i for i, c in enumerate(tf) if w in c] for w in words}, skipped=0,
                        surface={"methode": "méthode", "heritage": "héritage", "entre": "entré"})


def test_fix_spelling_corrects_close_words_only():
    ix = index("algorithme de classification", "méthode du simplexe et héritage")
    known = {"entre"}
    assert hybrid.fix_spelling(ix, "algoritme de clasification", known) == "algorithme de classification"
    assert hybrid.fix_spelling(ix, "lheritage et methode", known) == "héritage et méthode"
    assert hybrid.fix_spelling(ix, "recette de tajine entre amis", known) == "recette de tajine entre amis"


def test_rare_topic_word_is_not_lost_to_a_common_one(monkeypatch):
    ix = index("méthode simple", "méthode longue", "simplexe pivot")
    ix.idf.update({"methode": 0.5, "simplexe": 5.0})
    ix.emb = np.array([[1, 0], [1, 0.05], [0.2, 1]], dtype=np.float32)
    monkeypatch.setattr(hybrid, "get_index", lambda db: ix)
    hits, _ = hybrid.search(None, [1.0, 0.0], "méthode simplexe", 2)
    assert 2 in [h.chunk_id for h in hits]
