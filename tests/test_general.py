"""Questions outside the documents: general answers, clearly labelled, never about the school itself."""
import json

import pytest
from fastapi.testclient import TestClient

from app import ollama_client, rag
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(rag, "retrieve", lambda *a, **k: {"hits": [], "confident": False, "missing": []})
    monkeypatch.setattr(ollama_client, "chat", lambda msgs: "Canberra.")
    monkeypatch.setattr(ollama_client, "chat_stream", lambda msgs: iter(["Can", "berra."]))
    with TestClient(app) as c:
        yield c


def test_general_question_is_answered_and_labelled(client):
    body = client.post("/api/chat", json={"question": "Quelle est la capitale de l'Australie ?"}).json()
    assert body["general"] and body["answer"] == "Canberra." and not body["sources"] and not body["suggest_ticket"]
    lines = client.post("/api/chat/stream", json={"question": "Quelle est la capitale de l'Australie ?"}).text.splitlines()
    ev = [json.loads(l) for l in lines]
    assert "".join(e.get("delta", "") for e in ev) == "Canberra." and ev[-1]["done"]["general"]


@pytest.mark.parametrize("q", [
    "Combien coûte le parking de l'EMSI ?", "bchhal parking ?", "Quel est le menu de la cantine ?", "chhal flous dyal l9raya ?",
    "Qui est le professeur de Java ?", "Quelle est ma moyenne ?", "Quand sont les examens ?", "imta l examen ?",
    "À quelle heure ouvre la bibliothèque ?", "Comment avoir une attestation ?", "lemsi fiha internat ?", "Qui est le directeur ?", "chhal taman dyal carte étudiant ?",
])
def test_school_questions_are_never_invented(q):
    assert rag.about_school(q)


@pytest.mark.parametrize("q", [
    "Quelle est la capitale de l'Australie ?", "Comment fonctionne l'algorithme K-means ?", "Donne-moi une recette de tajine",
    "Comment installer une bibliothèque Python ?", "Administration système Linux : c'est quoi ?", "chno howa blockchain ?",
    "L'absence de collision en réseau, c'est quoi ?",
])
def test_other_questions_are_general(q):
    assert not rag.about_school(q)


def test_follow_up_of_a_school_question_stays_a_school_question():
    fees = [{"role": "user", "content": "Combien coûte une année à l'EMSI ?"}, {"role": "assistant", "content": "40 500 DH"}]
    assert rag.about_school("Et en Master ?", fees)
    assert not rag.about_school("Explique-moi comment marche la photosynthèse", fees)


@pytest.mark.parametrize("category,expected", [("AP · Java", True), ("EMSI · Frais", False)])
def test_refusal_on_passages_falls_back_only_for_courses(client, monkeypatch, category, expected):
    from app.db import Chunk, Document
    chunk = Chunk(position=0, text="Un texte.", embedding=[1.0, 1.0])
    chunk.document = Document(id=1, filename="x.pdf", category=category)
    monkeypatch.setattr(rag, "retrieve", lambda *a, **k: {"hits": [(chunk, 0.8)], "confident": True, "missing": []})
    replies = iter([["NO_", "ANSWER"], ["Canberra."]])
    monkeypatch.setattr(ollama_client, "chat_stream", lambda msgs: iter(next(replies)))
    text = client.post("/api/chat/stream", json={"question": "Quelle est la capitale de l'Australie ?"}).text
    done = json.loads(text.splitlines()[-1])["done"]
    assert done["general"] is expected and done["suggest_ticket"] is not expected
    assert "NO_ANSWER" not in text and "delta" in text or not expected


def test_refusal_in_the_models_own_words():
    assert rag._refused("Je n'ai pas trouvé d'informations sur le coût du parking de l'EMSI dans le document fourni.")
    assert not rag._refused("Le portail ferme à 18h. Je n'ai pas trouvé d'autre horaire.")


def test_general_prompt_leaves_out_school_exchanges():
    history = [{"role": "user", "content": "Prix du parking de l'école ?"}, {"role": "assistant", "content": "Pas trouvé."},
               {"role": "user", "content": "C'est quoi Linux ?"}, {"role": "assistant", "content": "Un système."}]
    msgs = rag._general("Quelle est la capitale de l'Australie ?", "francais", history)["messages"]
    assert [m["content"] for m in msgs[1:-1]] == ["C'est quoi Linux ?", "Un système."]


def test_cv_is_a_document_not_a_greeting():
    assert rag.small_talk("cv ?", "francais") and rag.small_talk("kifach nktb CV mzyan ?", "darija") is None


@pytest.mark.parametrize("q", ["Qui a gagné la Coupe du monde de football 2022 ?", "Quelle est la météo demain ?", "Quel est le prix d'un billet de train ?"])
def test_results_prices_and_weather_are_not_guessed(client, monkeypatch, q):
    monkeypatch.setattr(ollama_client, "chat", lambda msgs: pytest.fail("the model must not be asked"))
    body = client.post("/api/chat", json={"question": q}).json()
    assert "internet" in body["answer"] and not body["suggest_ticket"]


def test_price_in_an_exercise_is_not_live_information():
    assert not rag.needs_live_info("Un article coûte 200 DH avec une remise de 15 %, quel est le prix final ?")


def test_school_topic_missing_from_the_passages_is_refused():
    assert rag.topic_absent("wach kayn transport dyal l emsi ?", ["EMSI Rabat : Agdal 1, Agdal 2."])
    assert not rag.topic_absent("Y a-t-il des bus à l'EMSI ?", ["Un bus relie les deux campus."])
    assert not rag.topic_absent("Combien coûte une année à l'EMSI ?", ["Scolarité : 40 500 DH."])
    assert rag.about_school("imta ghadi ykhrjo les notes dyal S1 ?") and rag.about_school("ch7al taman l uniforme dyal l ecole ?")


def test_complete_school_question_is_asked_without_the_earlier_exchanges(client, monkeypatch):
    from app.db import Chunk, Document
    chunk = Chunk(position=0, text="EMSI Fès : 5, avenue Lalla Aicha.", embedding=[1.0, 1.0])
    chunk.document = Document(id=1, filename="x.pdf", category="EMSI · Campus")
    monkeypatch.setattr(rag, "retrieve", lambda *a, **k: {"hits": [(chunk, 0.8)], "confident": True, "missing": []})
    before = [{"role": "user", "content": "Combien coûte une année à l'EMSI ?"}, {"role": "assistant", "content": "43 500 DH."}]
    assert len(rag.prepare(None, "fin kayn EMSI f fes ?", before)["messages"]) == 2
    assert len(rag.prepare(None, "Et à Fès ?", before)["messages"]) == 4
