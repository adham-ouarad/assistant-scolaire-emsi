import os
import tempfile
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

from app import hybrid, rag  # noqa: E402
from app.db import Chunk, Document, SessionLocal, init_db  # noqa: E402

DOCS = {
    "Oracle Tuning": "Les vues matérialisées stockent physiquement le résultat d'une requête. Un hint FULL force "
                     "un parcours complet de la table. L'optimiseur ignore un hint si la table a un alias.",
    "Réseaux": "UDP est un protocole de transport en mode non connecté, sans garantie de fiabilité. TCP établit "
               "une connexion en trois étapes : SYN, SYN-ACK puis ACK.",
    "Java": "La classe Object est la classe parente de toutes les classes Java. Une classe abstraite est "
            "déclarée avec le mot clé abstract et ne peut pas être instanciée.",
}


def fake_embed(texts):
    # every question is "a bit similar" to every passage (cosine 0.70, like a real off-topic question):
    # only the words can tell them apart
    return [[1.0, 1.5, 0.0]] * len(texts)


def setup_module():
    init_db()
    db = SessionLocal()
    db.query(Chunk).delete(); db.query(Document).delete()
    for cat, text in DOCS.items():
        d = Document(filename=f"{cat}.pdf", category=cat)
        d.chunks = [Chunk(position=0, text=text, embedding=[1.0, 0.2, 0.1])]
        db.add(d)
    junk = Document(filename="illisible.pdf", category="Java")
    junk.chunks = [Chunk(position=0, text=":GZ:IG%’G8AD:% #.$-,1,-\"+,’(% *$%-’).#% " * 5, embedding=[1.0, 0.2, 0.1])]
    db.add(junk)
    db.commit(); db.close()


def test_tokens_and_cleaning():
    assert hybrid.tokens("Qu'est-ce qu'une vue matØrialisØe en Oracle ?") == ["vue", "materialisee", "oracle"]
    assert hybrid.tokens("C# et C++ : application.properties") == ["c#", "c++", "application.properties"]
    assert not hybrid.readable(":GZ:IG%’G8AD:% #.$-,1,-\"+,’(%") and hybrid.readable("Une phrase normale.")


def test_finds_by_words_and_skips_garbage():
    db = SessionLocal()
    with patch("app.rag.ollama_client.embed", side_effect=fake_embed):
        r = rag.retrieve(db, "Qu'est-ce qu'une vue matérialisée ?")
        assert r["confident"] and r["hits"][0][0].document.category == "Oracle Tuning"
        r = rag.retrieve(db, "Quel protocole est non connecté ?")
        assert r["hits"][0][0].document.category == "Réseaux"
        assert all(c.document.filename != "illisible.pdf" for c, _ in rag.retrieve(db, "classe Java")["hits"])
    db.close()


def test_refuses_off_topic():
    db = SessionLocal()
    with patch("app.rag.ollama_client.embed", side_effect=fake_embed):
        for q in ["Donne-moi une recette de tajine aux pruneaux", "Qui a gagné la coupe du monde de football ?"]:
            r = rag.retrieve(db, q)
            assert not r["confident"], q
            assert r["missing"]
        with patch("app.rag.ollama_client.chat") as chat, patch.object(rag.settings, "general_answers", False):
            res = rag.answer(db, "Donne-moi une recette de tajine aux pruneaux")
            assert not res["confident"] and res["suggest_ticket"] and not chat.called  # the model is never asked
    db.close()


def test_index_follows_new_documents():
    db = SessionLocal()
    with patch("app.rag.ollama_client.embed", side_effect=fake_embed):
        assert not rag.retrieve(db, "Expliquer le théorème de Thalès")["confident"]
        d = Document(filename="Maths.pdf", category="Maths")
        d.chunks = [Chunk(position=0, text="Le théorème de Thalès relie des rapports de longueurs dans un triangle.",
                          embedding=[1.0, 0.2, 0.1])]
        db.add(d); db.commit()
        r = rag.retrieve(db, "Expliquer le théorème de Thalès")
        assert r["confident"] and r["hits"][0][0].document.filename == "Maths.pdf"
    db.close()
