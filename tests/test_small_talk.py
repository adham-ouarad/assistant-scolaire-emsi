"""Short messages that are not course questions (app/rag.py)."""
from app import rag


def test_greetings_and_typos_get_the_help_text():
    for q in ["Hay", "hey", "salam kidayr", "tu peux fair quoi"]:
        assert rag.small_talk(q, rag.detect_language(q)), q


def test_inventory_and_short_document_requests():
    for q in ["Analyse chno edna", "chno 3ndna f java", "fin cours java", "eatini doc dyal proba"]:
        assert rag.wants_document(q), q
    assert not rag.wants_document("explique le polymorphisme en java")
