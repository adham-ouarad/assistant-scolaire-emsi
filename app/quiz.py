"""Quiz from the course documents: picks passages of one module and asks the local model to write
multiple-choice questions about them. Each question keeps the document it comes from."""
import json
import logging
import random
import re

import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import insights, ollama_client
from .config import settings
from .db import Chunk, Document, get_db

log = logging.getLogger("quiz")
router = APIRouter(prefix="/api/quiz", tags=["quiz"])
SKIP_CATEGORIES = {"general", "règlement"}
N_PASSAGES = 4
MIN_CHARS = 300
PASSAGE_CHARS = 800  # shorter prompt = faster answer on a laptop

PROMPT = """Voici des extraits d'un cours (EXTRAITS numérotés). Écris {n} questions à choix multiple
pour vérifier qu'un étudiant ingénieur a compris ce cours.

Règles :
- Chaque question porte sur une notion PRÉSENTE dans les extraits (définition, commande, rôle, différence...).
- La question doit se comprendre SEULE : l'étudiant ne voit pas les extraits. N'écris jamais
  "extrait", "selon le texte", "d'après le cours" ni un numéro [1] dans la question ou les réponses.
- Une seule bonne réponse : pas de question "quels sont les ... mentionnés / cités" où plusieurs
  réponses seraient vraies. Les 3 réponses fausses doivent être réellement fausses.
- "correct" = LA bonne réponse, courte, vraie d'après l'extrait.
- "wrong" = 3 réponses courtes, plausibles mais FAUSSES d'après l'extrait, différentes entre elles.
- Écris des réponses complètes et propres : ne recopie jamais un bout de phrase ou de code coupé.
- Chaque question porte sur une notion différente.
- "explanation" = une phrase qui justifie la bonne réponse à partir de l'extrait.
- "source" = numéro de l'extrait utilisé.
- Pas de question sur le nom du professeur, l'année, la page ou le plan du cours.
- En français.

Réponds UNIQUEMENT avec ce JSON :
{{"questions": [{{"question": "...", "correct": "...", "wrong": ["...", "...", "..."], "explanation": "...", "source": 1}}]}}

EXTRAITS :
{passages}"""


PREFIX = re.compile(r"^([A-Z]{2,5}\d?)(?: (S\d+))? · ")


def semester(category: str) -> str:
    """'AP S2 · Analyse' -> 'AP S2'; the first IIR S5 modules were imported without a prefix."""
    m = PREFIX.match(category)
    return " ".join(x for x in m.groups() if x) if m else "IIR S5"


def module_name(category: str) -> str:
    return PREFIX.sub("", category)


def semester_order(label: str) -> tuple:
    filiere, _, sem = label.partition(" ")
    return (not filiere.startswith("AP"), filiere, int(sem[1:]) if sem[1:].isdigit() else 0)


@router.get("/modules")
def modules(db: Session = Depends(get_db)):
    rows = (db.query(Document.category, func.count(Document.id)).group_by(Document.category).all())
    out = [{"category": c, "semester": semester(c), "name": module_name(c), "documents": n}
           for c, n in rows if c not in SKIP_CATEGORIES]
    return sorted(out, key=lambda m: (semester_order(m["semester"]), m["name"]))


def pick_passages(db: Session, category: str, topic: str) -> list[Chunk]:
    chunks = [c for c in db.query(Chunk).join(Document).filter(Document.category == category).all()
              if len(c.text) >= MIN_CHARS]
    if not chunks:
        raise HTTPException(404, "Aucun cours indexé pour ce module")
    if topic.strip():
        q = np.asarray(ollama_client.embed([topic])[0], dtype=np.float32)
        m = np.asarray([c.embedding for c in chunks], dtype=np.float32)
        scores = (m @ q) / (np.linalg.norm(m, axis=1) * np.linalg.norm(q) + 1e-10)
        return [chunks[i] for i in np.argsort(-scores)[:N_PASSAGES]]
    # prefer courses and summaries over exam papers, which are mostly questions already
    courses = [c for c in chunks if not re.search(r"examen|controle|contrôle", c.document.filename, re.I)]
    return random.sample(courses or chunks, min(N_PASSAGES, len(courses or chunks)))


# some course PDFs use a font whose accents come out as other letters (gØnØral, systŁme, requŒte, coßt)
MOJIBAKE = str.maketrans({"Ø": "é", "Ł": "è", "Œ": "ê", "ß": "û"})
REFERS_TO_SOURCE = re.compile(r"\bextraits?\b|selon (le|ce) (texte|cours|document)|d['’]après (le|ce) (texte|cours|document)|\[\d\]", re.I)
LIST_QUESTION = re.compile(r"\b(quels|quelles)\b.*\b(mentionn|cit[ée]|énum|list[ée])", re.I)


def clean_text(text: str) -> str:
    return text.translate(MOJIBAKE) if sum(text.count(c) for c in "ØŁŒ") >= 2 else text


def rejected(question: str, choices: list[str], passages: list[str]) -> str | None:
    """Why a generated question should not reach a student, or None if it is fine."""
    if any(REFERS_TO_SOURCE.search(t) for t in [question, *choices]):
        return "renvoie aux extraits"
    if LIST_QUESTION.search(question):
        return "plusieurs réponses vraies"
    # same text with only a number changing, where the number is a mere label ("Espace 1".."Espace 4")
    # or a formula whose fraction bars were lost in the PDF ("x = 1 7059"); "32 niveaux"/"64 niveaux" is fine
    if len({re.sub(r"[\d\s×*/.,+-]+", " ", c).strip().lower() for c in choices}) == 1:
        numbers = sorted(int(n) for c in choices for n in re.findall(r"\d+", c))
        if numbers == [1, 2, 3, 4] or all("=" in c for c in choices):
            return "choix qui ne diffèrent que par des chiffres"
    for c in choices:  # a choice copied from the middle of a word or line = truncated fragment
        if len(c) >= 20:
            for t in passages:
                i = t.find(c)
                if i > 0 and t[i - 1].isalnum():
                    return "réponse tronquée"
    return None


def parse(raw: str, passages: list[Chunk]) -> list[dict]:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    items = data.get("questions", []) if isinstance(data, dict) else data
    out, seen = [], set()
    texts = [clean_text(p.text) for p in passages]
    for it in items if isinstance(items, list) else []:
        try:
            question = str(it["question"]).strip()
            correct = str(it["correct"]).strip()
            wrong = [str(c).strip() for c in it["wrong"]][:3]
        except (KeyError, TypeError, ValueError):
            continue
        choices = [correct] + wrong
        if not question or len(choices) != 4 or not all(choices) \
                or len({c.lower() for c in choices}) != 4 or question.lower() in seen:
            continue
        why = rejected(question, choices, texts)
        if why:
            log.info("quiz question dropped (%s): %s", why, question)
            continue
        seen.add(question.lower())
        try:
            src = passages[int(it.get("source", 1)) - 1]
        except (TypeError, ValueError, IndexError):
            src = passages[0]
        random.shuffle(choices)  # small models like to put the right answer first
        out.append({"question": question, "choices": choices, "answer": choices.index(correct),
                    "explanation": str(it.get("explanation", "")).strip(),
                    "source": src.document.filename, "excerpt": clean_text(src.text)[:300]})
    return out


def generate(prompt: str) -> str:
    messages = [{"role": "system", "content": "Tu es un professeur d'école d'ingénieurs qui écrit des QCM fiables."},
                {"role": "user", "content": prompt}]
    try:
        return ollama_client.chat(messages, json_mode=True, temperature=0.4, model=settings.quiz_model)
    except ollama_client.OllamaError as e:
        if "404" not in str(e) or settings.quiz_model == settings.chat_model:
            raise
        log.warning("quiz model %s not installed, falling back to %s", settings.quiz_model, settings.chat_model)
        return ollama_client.chat(messages, json_mode=True, temperature=0.4)


class QuizIn(BaseModel):
    category: str
    n: int = Field(5, ge=3, le=8)
    topic: str = Field("", max_length=200)


@router.post("")
def make_quiz(body: QuizIn, db: Session = Depends(get_db)):
    questions: list[dict] = []
    for _ in range(2):  # one retry with other passages if the model's JSON was unusable
        passages = pick_passages(db, body.category, body.topic)
        text = "\n\n".join(f"[{i}] ({p.document.filename})\n{clean_text(p.text)[:PASSAGE_CHARS]}" for i, p in enumerate(passages, 1))
        try:
            raw = generate(PROMPT.format(n=body.n, passages=text))
        except ollama_client.OllamaError as e:
            raise HTTPException(503, "Le modèle IA (Ollama) ne répond pas. Réessaie dans un instant.") from e
        questions += [q for q in parse(raw, passages) if q["question"].lower() not in {x["question"].lower() for x in questions}]
        if len(questions) >= min(3, body.n):
            break
    if not questions:
        raise HTTPException(502, "Le quiz n'a pas pu être généré. Réessaie.")
    insights.log_event(db, "quiz", body.category)
    return {"category": body.category, "name": module_name(body.category), "questions": questions[:body.n]}
