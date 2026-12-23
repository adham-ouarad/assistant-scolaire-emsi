import hashlib
import os
import tempfile
from unittest.mock import patch

os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")

from app import rag, verify  # noqa: E402
from app.db import Chunk, Document, SessionLocal, init_db  # noqa: E402

PASSAGE = ("UDP est un protocole de transport en mode non connecté, sans garantie de fiabilité. "
           "TCP établit une connexion en trois étapes : SYN, SYN-ACK puis ACK. "
           "TCP numérote les segments et retransmet les segments perdus.")


def unrelated_embed(texts):
    """Every text gets its own direction: only the words can prove a sentence."""
    out = []
    for t in texts:
        h = hashlib.sha256(t.encode()).digest()
        out.append([b / 255 - 0.5 for b in h[:16]])
    return out


def test_supported_answer_passes():
    answer = ("Voici la réponse :\nUDP fonctionne en mode non connecté, sans garantie de fiabilité. "
              "TCP établit la connexion en trois étapes avec SYN, SYN-ACK puis ACK.")
    with patch("app.verify.ollama_client.embed", side_effect=unrelated_embed):
        r = verify.check(answer, [PASSAGE], "Quelle différence entre TCP et UDP ?")
    assert r["verdict"] == "ok" and r["checked"] == 2  # "Voici la réponse :" is not checked


def test_invented_answer_is_rejected():
    answer = ("Le protocole QUIC a été inventé par Google en 2012 pour remplacer HTTP. "
              "Il chiffre toutes les données avec TLS 1.3 et réduit la latence des navigateurs.")
    with patch("app.verify.ollama_client.embed", side_effect=unrelated_embed):
        r = verify.check(answer, [PASSAGE], "Qu'est-ce que QUIC ?")
    assert r["verdict"] == "reject" and len(r["unsupported"]) == 2


def test_mixed_answer_gets_warning():
    answer = ("UDP fonctionne en mode non connecté, sans garantie de fiabilité. "
              "TCP numérote les segments et retransmet les segments perdus. "
              "Le protocole QUIC a été inventé par Google en 2012 pour remplacer HTTP. "
              "Il chiffre toutes les données avec TLS 1.3 et réduit la latence des navigateurs.")
    with patch("app.verify.ollama_client.embed", side_effect=unrelated_embed):
        r = verify.check(answer, [PASSAGE], "Compare TCP et UDP")
    assert r["verdict"] == "partial" and r["supported"] == 0.5 and len(r["unsupported"]) == 2


def test_chat_flags_invented_answer():
    init_db()
    db = SessionLocal()
    db.query(Chunk).delete(); db.query(Document).delete()
    d = Document(filename="Réseaux.pdf", category="Réseaux")
    d.chunks = [Chunk(position=0, text=PASSAGE, embedding=[1.0, 0.0, 0.0])]
    db.add(d); db.commit()
    invented = "Le protocole UDP a été créé par Microsoft en 1995 pour les jeux vidéo en ligne et la téléphonie mobile."
    # one client for both: the question (search) matches the passage, verification sentences do not
    def embed(texts):
        return [[1.0, 0.0, 0.0]] if len(texts) == 1 else unrelated_embed(texts)
    with patch("app.rag.ollama_client.embed", side_effect=embed), \
         patch("app.rag.ollama_client.chat", return_value=invented):
        res = rag.answer(db, "Qu'est-ce que le protocole UDP en mode non connecté ?")
    assert res["verified"] == "reject" and not res["confident"] and res["suggest_ticket"]
    # shown with a warning (verified == "reject") instead of a refusal, with the sources to check it against
    assert res["answer"] == invented and res["unsupported"] and res["sources"]
    db.close()
