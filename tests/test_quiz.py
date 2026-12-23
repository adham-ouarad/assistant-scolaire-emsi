import json
import os
import tempfile

# never touch the real database, even when this file runs alone
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

import pytest
from fastapi.testclient import TestClient

from app import quiz
from app.db import Chunk, Document, SessionLocal
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


class FakeDoc:
    filename = "Cours.pdf"


class FakeChunk:
    def __init__(self, text):
        self.text, self.document = text, FakeDoc()


PASSAGES = [FakeChunk("Un curseur permet de parcourir les lignes " * 10)]


def test_parse_keeps_correct_answer_after_shuffle():
    raw = json.dumps({"questions": [{"question": "Rôle d'un curseur ?", "correct": "Parcourir les lignes",
                                     "wrong": ["Créer une table", "Supprimer une base", "Chiffrer"],
                                     "explanation": "Voir cours", "source": 1}]})
    for _ in range(20):
        q = quiz.parse(raw, PASSAGES)[0]
        assert q["choices"][q["answer"]] == "Parcourir les lignes"
        assert q["source"] == "Cours.pdf"


def test_parse_drops_bad_items():
    raw = json.dumps({"questions": [
        {"question": "Doublons ?", "correct": "A", "wrong": ["A", "B", "C"]},
        {"question": "Trop court ?", "correct": "A", "wrong": ["B"]},
        {"question": "", "correct": "A", "wrong": ["B", "C", "D"]},
        {"question": "Bonne ?", "correct": "A", "wrong": ["B", "C", "D"], "source": 9}]})
    out = quiz.parse(raw, PASSAGES)
    assert [q["question"] for q in out] == ["Bonne ?"]
    assert quiz.parse("pas du json", PASSAGES) == []


def test_quiz_endpoint(client, monkeypatch):
    db = SessionLocal()
    doc = Document(filename="Cours SQL.pdf", category="IIR S6 · SQL Server (T-SQL)")
    doc.chunks = [Chunk(position=i, text=("Le trigger s'exécute après un INSERT. " * 12), embedding=[1.0, 0.0])
                  for i in range(5)]
    db.add(doc); db.commit(); db.close()
    raw = json.dumps({"questions": [{"question": f"Q{i} ?", "correct": "Vrai", "wrong": ["F1", "F2", "F3"], "source": 1}
                                    for i in range(5)]})
    monkeypatch.setattr("app.ollama_client.chat", lambda msgs, **kw: raw)
    mods = client.get("/api/quiz/modules").json()
    assert {"category": "IIR S6 · SQL Server (T-SQL)", "semester": "IIR S6", "name": "SQL Server (T-SQL)", "documents": 1} in mods
    r = client.post("/api/quiz", json={"category": "IIR S6 · SQL Server (T-SQL)", "n": 5}).json()
    assert len(r["questions"]) == 5 and all(q["choices"][q["answer"]] == "Vrai" for q in r["questions"])
    assert client.post("/api/quiz", json={"category": "Inconnu"}).status_code == 404


def test_rejects_bad_questions():
    from app.quiz import clean_text, rejected
    passage = "Utiliser des index. Exemple : select cust_id, cust_name from customers order by cust_name;"
    ok = ["Nested Loop Join", "Hash Join", "Sort Merge Join", "Cartesian Join"]
    assert rejected("Quelle jointure convient aux petites tables ?", ok, [passage]) is None
    assert rejected("Selon l'extrait 2, quelle jointure ?", ok, [passage]) == "renvoie aux extraits"
    assert rejected("Quels types de jointure sont mentionnés dans le cours ?", ok, [passage]) == "plusieurs réponses vraies"
    assert rejected("Quelle requête ?", ["lect cust_id, cust_name from customers", *ok[1:]], [passage]) == "réponse tronquée"
    assert rejected("Quel stockage ?", [f"Sespace de stockage {i}" for i in range(1, 5)], [passage]) == "choix qui ne diffèrent que par des chiffres"
    assert rejected("Sélectivité ?", ["Selectivity = 1 7059", "Selectivity = 1 4", "Selectivity = 7059", "Selectivity = 1 7059 × 1 4"], [passage])
    assert rejected("Combien de niveaux ?", ["32 niveaux", "16 niveaux", "64 niveaux", "128 niveaux"], [passage]) is None
    assert clean_text("Les donnØes de la requŒte, systŁme") == "Les données de la requête, système"
    assert clean_text("Øresund") == "Øresund"  # a lone character is left alone


def test_preparatory_modules_are_not_shown_as_iir():
    assert (quiz.semester("AP · Probabilités"), quiz.module_name("AP · Probabilités")) == ("AP", "Probabilités")
    assert (quiz.semester("IIR S6 · Java"), quiz.module_name("IIR S6 · Java")) == ("IIR S6", "Java")
    assert quiz.semester("Compilation") == "IIR S5"
    assert sorted(["IIR S5", "AP", "IIR S9"], key=quiz.semester_order)[0] == "AP"
