"""Orientation for students entering the engineering cycle: a short questionnaire ranks the options,
each option is described with its modules, jobs and job market."""
import json
import logging
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from sqlalchemy.orm import Session

from . import insights, ollama_client
from .db import get_db

log = logging.getLogger("orientation")
DATA_FILE = Path(__file__).parent / "data" / "orientation.json"
router = APIRouter(prefix="/api/orientation", tags=["orientation"])


@lru_cache
def data() -> dict:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def public() -> dict:
    d = data()
    return {"note": d["note"], "options": d["options"],
            "questions": [{"id": q["id"], "text": q["text"],
                           "choices": [{"id": c["id"], "label": c["label"]} for c in q["choices"]]}
                          for q in d["questions"]]}


def rank(answers: dict[str, str]) -> list[dict]:
    d = data()
    scores = {o["id"]: 0 for o in d["options"]}
    best = {o["id"]: 0 for o in d["options"]}  # max reachable per option, to turn points into a %
    for q in d["questions"]:
        for oid in scores:
            best[oid] += max((c["w"].get(oid, 0) for c in q["choices"]), default=0)
        choice = next((c for c in q["choices"] if c["id"] == answers.get(q["id"])), None)
        if choice is None:
            raise HTTPException(422, f"Réponse manquante ou invalide : {q['id']}")
        for oid, w in choice["w"].items():
            scores[oid] += w
    names = {o["id"]: o["name"] for o in d["options"]}
    out = [{"id": oid, "name": names[oid], "score": round(100 * s / best[oid]) if best[oid] else 0}
           for oid, s in scores.items()]
    return sorted(out, key=lambda r: -r["score"])


def advice(name: str, ranking: list[dict], answers: dict[str, str]) -> str:
    d = data()
    picked = []
    for q in d["questions"]:
        c = next(c for c in q["choices"] if c["id"] == answers[q["id"]])
        picked.append(f"- {q['text']} → {c['label']}")
    top = [next(o for o in d["options"] if o["id"] == r["id"]) for r in ranking[:2]]
    fallback = (f"D'après tes réponses, l'option qui te correspond le mieux est {top[0]['name']} "
                f"({ranking[0]['score']} %), suivie de {top[1]['name']} ({ranking[1]['score']} %). "
                "Parle-en avec des étudiants de 4e et 5e année et avec le responsable de filière avant de choisir.")
    prompt = (
        f"Étudiant : {name or 'anonyme'}. Réponses au questionnaire :\n" + "\n".join(picked) +
        f"\n\nClassement : " + ", ".join(f"{r['name']} {r['score']} %" for r in ranking) +
        "\n\nOptions principales :\n" + "\n".join(f"* {o['name']} — {o['short']} Marché : {o['marche']}" for o in top) +
        "\n\nÉcris un conseil d'orientation personnalisé en français, 120 mots maximum, en tutoyant : "
        "pourquoi la première option lui correspond (cite ses réponses), ce que la deuxième apporte, "
        "et une action concrète pour confirmer son choix. N'invente aucun chiffre ni salaire.")
    try:
        return ollama_client.chat([
            {"role": "system", "content": "Tu es conseiller d'orientation d'une école d'ingénieurs marocaine. Réponds en français, de façon bienveillante et concrète."},
            {"role": "user", "content": prompt}]).strip() or fallback
    except ollama_client.OllamaError as e:
        log.warning("orientation advice fallback: %s", e)
        return fallback


class OrientationIn(BaseModel):
    student_name: str = Field("", max_length=120)
    answers: dict[str, str]


@router.get("")
def get_orientation():
    return public()


@router.post("")
def submit(body: OrientationIn, db: Session = Depends(get_db)):
    ranking = rank(body.answers)
    insights.log_event(db, "orientation", ranking[0]["name"])
    return {"ranking": ranking, "advice": advice(body.student_name, ranking, body.answers)}
