"""Adaptive level test: finds a student's level per subject and topic, then builds a study plan.

How it adapts: the test starts at medium difficulty (2). A right answer moves the next question
one level up (max 3), a wrong answer one level down (min 1). Questions rotate across topics so
every topic gets measured. The score weights each question by its difficulty.
"""
import json
import logging
import random
import secrets
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import ollama_client
from .auth import require_student
from .db import Assessment, get_db

log = logging.getLogger("assessment")

QUESTIONS_FILE = Path(__file__).parent / "data" / "questions.json"
N_QUESTIONS = 10
LEVELS = [(70, "Avancé"), (40, "Intermédiaire"), (0, "Débutant")]


# ---------- question bank ----------

@lru_cache
def bank() -> dict:
    data = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    return {s["id"]: {**s, "by_id": {q["id"]: q for q in s["questions"]}} for s in data["subjects"]}


def get_subject(subject_id: str) -> dict:
    s = bank().get(subject_id)
    if not s:
        raise HTTPException(404, "Matière inconnue")
    return s


def public_question(q: dict, subject: dict) -> dict:
    """What the student sees: never the answer."""
    return {"id": q["id"], "question": q["question"], "choices": q["choices"],
            "topic": subject["topics"][q["topic"]]["name"], "difficulty": q["difficulty"]}


def pick_question(subject: dict, answers: list[dict], difficulty: int) -> dict | None:
    asked = {a["qid"] for a in answers}
    remaining = [q for q in subject["questions"] if q["id"] not in asked]
    if not remaining:
        return None
    # closest difficulty first, then the topic asked the least so far
    per_topic: dict[str, int] = {}
    for a in answers:
        t = subject["by_id"][a["qid"]]["topic"]
        per_topic[t] = per_topic.get(t, 0) + 1
    random.shuffle(remaining)
    return min(remaining, key=lambda q: (abs(q["difficulty"] - difficulty), per_topic.get(q["topic"], 0)))


# ---------- scoring ----------

def compute_result(subject: dict, answers: list[dict]) -> dict:
    got = total = 0
    topics: dict[str, dict] = {}
    for a in answers:
        q = subject["by_id"][a["qid"]]
        total += q["difficulty"]
        got += q["difficulty"] if a["correct"] else 0
        t = topics.setdefault(q["topic"], {"correct": 0, "total": 0})
        t["total"] += 1
        t["correct"] += int(a["correct"])
    score = round(100 * got / total) if total else 0
    level = next(name for threshold, name in LEVELS if score >= threshold)
    topic_scores = {
        tid: {"name": subject["topics"][tid]["name"], "correct": t["correct"], "total": t["total"],
              "percent": round(100 * t["correct"] / t["total"])}
        for tid, t in topics.items()
    }
    return {"score": score, "level": level, "topic_scores": topic_scores}


def weak_topics(topic_scores: dict) -> list[str]:
    return [tid for tid, t in sorted(topic_scores.items(), key=lambda x: x[1]["percent"]) if t["percent"] < 70]


def fallback_plan(subject: dict, result: dict) -> str:
    weak = weak_topics(result["topic_scores"])
    lines = [f"Niveau en {subject['name']} : **{result['level']}** ({result['score']}/100)."]
    if not weak:
        lines.append("Très bon travail sur tous les chapitres testés ! Continuez avec des exercices plus difficiles.")
    else:
        lines.append("Chapitres à travailler en priorité :")
        for i, tid in enumerate(weak, 1):
            lines.append(f"{i}. **{subject['topics'][tid]['name']}** — {subject['topics'][tid]['advice']}")
        lines.append("Conseil : 20 à 30 minutes par jour, un chapitre à la fois, puis refaites le test dans 2 semaines.")
    return "\n".join(lines)


def build_plan(subject: dict, result: dict, answers: list[dict], student_name: str) -> str:
    """Personalized plan written by the local LLM; falls back to a rule-based plan if Ollama fails."""
    mistakes = []
    for a in answers:
        if not a["correct"]:
            q = subject["by_id"][a["qid"]]
            mistakes.append(f"- [{subject['topics'][q['topic']]['name']}] {q['question']} "
                            f"(réponse donnée : {q['choices'][a['choice']]} ; bonne réponse : {q['choices'][q['answer']]})")
    weak = weak_topics(result["topic_scores"])[:3]
    if not weak:  # nothing to fix: no need for the LLM
        return fallback_plan(subject, result)
    ts = result["topic_scores"]
    strong = [t["name"] for tid, t in ts.items() if tid not in weak]
    priorities = "\n".join(f"{i}. {ts[tid]['name']} ({ts[tid]['percent']} % de réussite) — {subject['topics'][tid]['advice']}"
                           for i, tid in enumerate(weak, 1))
    weak_names = {ts[tid]["name"] for tid in weak}
    mistakes = [m for m in mistakes if any(f"[{n}]" in m for n in weak_names)]
    prompt = f"""Élève : {student_name}
Matière : {subject['name']} — score {result['score']}/100, niveau {result['level']}

CHAPITRES À TRAVAILLER (uniquement ceux-ci, dans cet ordre) :
{priorities}

Chapitres déjà réussis (à féliciter, PAS à travailler) : {', '.join(strong) or 'aucun'}

Erreurs commises dans les chapitres à travailler :
{chr(10).join(mistakes) or '- aucune'}

Rédige en Markdown, en t'adressant directement à l'élève (tutoiement), maximum 180 mots :
1. Une phrase d'encouragement qui résume le niveau et cite les chapitres réussis.
2. Pour chaque chapitre à travailler, 1 à 2 phrases : ce qu'il faut revoir, en t'appuyant sur ses erreurs.
3. Un programme sur 2 semaines en 3 ou 4 lignes.
Ne cite jamais un chapitre réussi comme chapitre à travailler. N'invente pas d'erreur."""
    try:
        return ollama_client.chat([
            {"role": "system", "content": "Tu es un professeur bienveillant qui aide les élèves à progresser."},
            {"role": "user", "content": prompt},
        ])
    except Exception:  # noqa: BLE001 - Ollama down: the student still gets a plan
        log.exception("Plan IA indisponible, plan standard utilisé")
        return fallback_plan(subject, result)


# ---------- API ----------

router = APIRouter(prefix="/api/assessments", tags=["test de niveau"])


class StartRequest(BaseModel):
    student_name: str = Field(min_length=1, max_length=128)
    student_email: str | None = None
    subject: str


class AnswerRequest(BaseModel):
    question_id: str
    choice: int = Field(ge=0)


def result_payload(a: Assessment, subject: dict) -> dict:
    return {
        "id": a.id, "student_name": a.student_name, "subject": subject["id"], "subject_name": subject["name"],
        "status": a.status, "score": a.score, "level": a.level, "topic_scores": a.topic_scores,
        "plan": a.plan, "answered": len(a.answers), "total": N_QUESTIONS,
        "created_at": a.created_at, "finished_at": a.finished_at,
    }


@router.get("/subjects")
def list_subjects():
    return [{"id": s["id"], "name": s["name"], "description": s["description"],
             "topics": [t["name"] for t in s["topics"].values()], "questions": N_QUESTIONS}
            for s in bank().values()]


def _mine(db: Session, assessment_id: str, student: str | None) -> Assessment:
    a = db.get(Assessment, assessment_id)
    if not a or (student and a.student_email and a.student_email.lower() != student):
        raise HTTPException(404, "Test introuvable")
    return a


@router.post("", status_code=201)
def start(req: StartRequest, db: Session = Depends(get_db), student: str | None = Depends(require_student)):
    subject = get_subject(req.subject)
    a = Assessment(id=secrets.token_hex(16), student_name=req.student_name.strip(),
                   student_email=student or req.student_email or None, subject=subject["id"], difficulty=2, answers=[])
    q = pick_question(subject, [], a.difficulty)
    a.current_qid = q["id"]
    db.add(a)
    db.commit()
    return {"id": a.id, "index": 1, "total": N_QUESTIONS, "question": public_question(q, subject)}


@router.post("/{assessment_id}/answer")
def answer(assessment_id: str, req: AnswerRequest, db: Session = Depends(get_db),
           student: str | None = Depends(require_student)):
    a = _mine(db, assessment_id, student)
    if a.status != "in_progress":
        raise HTTPException(409, "Ce test est déjà terminé")
    if req.question_id != a.current_qid:
        raise HTTPException(409, "Ce n'est pas la question en cours")
    subject = get_subject(a.subject)
    q = subject["by_id"][a.current_qid]
    if req.choice >= len(q["choices"]):
        raise HTTPException(422, "Choix invalide")

    correct = req.choice == q["answer"]
    answers = [*a.answers, {"qid": q["id"], "choice": req.choice, "correct": correct}]
    a.answers = answers  # reassign so SQLAlchemy saves the JSON change
    a.difficulty = min(3, a.difficulty + 1) if correct else max(1, a.difficulty - 1)
    feedback = {"correct": correct, "correct_choice": q["answer"], "explanation": q["explanation"]}

    nxt = pick_question(subject, answers, a.difficulty) if len(answers) < N_QUESTIONS else None
    if nxt:
        a.current_qid = nxt["id"]
        db.commit()
        return {**feedback, "finished": False, "index": len(answers) + 1, "total": N_QUESTIONS,
                "next_question": public_question(nxt, subject)}

    result = compute_result(subject, answers)
    a.current_qid = None
    a.status = "done"
    a.score, a.level, a.topic_scores = result["score"], result["level"], result["topic_scores"]
    a.plan = build_plan(subject, result, answers, a.student_name)
    a.finished_at = datetime.now(timezone.utc)
    db.commit()
    return {**feedback, "finished": True, "result": result_payload(a, subject)}


@router.get("/{assessment_id}")
def get_result(assessment_id: str, db: Session = Depends(get_db), student: str | None = Depends(require_student)):
    a = _mine(db, assessment_id, student)
    return result_payload(a, get_subject(a.subject))


def list_results(db: Session) -> list[dict]:
    rows = db.query(Assessment).filter(Assessment.status == "done").order_by(Assessment.finished_at.desc()).all()
    return [result_payload(a, get_subject(a.subject)) for a in rows if a.subject in bank()]
