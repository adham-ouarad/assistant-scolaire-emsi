"""Score the assistant on a fixed set of questions (app/data/eval_questions.json).

    python -m app.evaluate                 # search only: is the right module found? (fast)
    python -m app.evaluate --answers       # also ask the model and check each answer
    python -m app.evaluate --mode semantic # compare with the old, embeddings-only search

Course questions must find a document of the expected module and, with --answers, give an answer
containing one of the expected words. Off-topic questions must end in "I don't know" (no source
above the threshold, or the model's NO_ANSWER). Each run is saved in data/eval_reports/.
"""
import argparse
import json
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from . import rag
from .config import settings
from .db import SessionLocal

QUESTIONS = Path(__file__).parent / "data" / "eval_questions.json"
REPORTS = Path(__file__).resolve().parent.parent / "data" / "eval_reports"


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def run(mode: str, answers: bool, only: set[int] | None = None) -> dict:
    settings.search_mode = mode
    items = [q for q in json.loads(QUESTIONS.read_text(encoding="utf-8")) if not only or q["id"] in only]
    db = SessionLocal()
    rows = []
    try:
        for q in items:
            lang = rag.detect_language(q["question"])
            query = rag.to_french(q["question"]) if lang == "darija" else q["question"]
            t0 = time.time()
            found = rag.retrieve(db, query, loose=lang == "darija" and not rag.about_school(q["question"]))
            hits = found["hits"]
            row = {"id": q["id"], "question": q["question"], "off_topic": q.get("off_topic", False),
                   "found": [h[0].document.category for h in hits], "docs": [h[0].document.filename for h in hits],
                   "scores": [round(h[1], 3) for h in hits], "search_ms": round((time.time() - t0) * 1000),
                   "details": found.get("details"), "missing": found.get("missing")}
            passed_gate = found["confident"]
            if row["off_topic"]:
                row["rank"] = None
                row["gate_ok"] = not passed_gate
            else:
                ranks = [i for i, c in enumerate(row["found"], 1) if c in q["modules"]]
                row["rank"] = ranks[0] if ranks else None
                row["gate_ok"] = passed_gate
            if answers:
                t0 = time.time()
                res = rag.answer(db, q["question"])
                row["answer"] = res["answer"]
                row["confident"] = res["confident"]
                row["verified"] = res.get("verified")
                row["answer_s"] = round(time.time() - t0, 1)
                if row["off_topic"]:
                    row["answer_ok"] = not res["confident"] and not res.get("general")  # a general answer is not a refusal
                else:
                    text = norm(res["answer"])
                    row["answer_ok"] = res["confident"] and any(norm(k) in text for k in q["keywords"])
            rows.append(row)
            mark = "ok " if (row["gate_ok"] if row["off_topic"] else row["rank"] == 1) else ("~  " if row["rank"] else "X  ")
            extra = f" | réponse {'ok' if row.get('answer_ok') else 'FAUX'} {row.get('answer_s')}s" if answers else ""
            print(f"{mark}{q['id']:>2} rang {row['rank'] or '-'} | {q['question'][:62]}{extra}", flush=True)
    finally:
        db.close()

    course = [r for r in rows if not r["off_topic"]]
    off = [r for r in rows if r["off_topic"]]
    pct = lambda n, d: round(100 * n / d, 1) if d else None
    summary = {
        "mode": mode, "questions": len(rows),
        "module_top1_%": pct(sum(r["rank"] == 1 for r in course), len(course)),
        "module_topk_%": pct(sum(r["rank"] is not None for r in course), len(course)),
        "mrr": round(sum(1 / r["rank"] for r in course if r["rank"]) / len(course), 3) if course else None,
        "course_answered_gate_%": pct(sum(r["gate_ok"] for r in course), len(course)),
        "off_topic_refused_gate_%": pct(sum(r["gate_ok"] for r in off), len(off)),
        "search_ms_avg": round(sum(r["search_ms"] for r in rows) / len(rows)) if rows else None,
    }
    if answers:
        summary["answers_correct_%"] = pct(sum(r["answer_ok"] for r in course), len(course))
        summary["off_topic_refused_%"] = pct(sum(r["answer_ok"] for r in off), len(off))
        summary["verified"] = {v: sum(r.get("verified") == v for r in course) for v in ("ok", "partial", "reject", None)}
        summary["answer_s_avg"] = round(sum(r["answer_s"] for r in rows) / len(rows), 1) if rows else None
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / f"{datetime.now():%Y%m%d-%H%M%S}-{mode}{'-answers' if answers else ''}.json"
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n" + "\n".join(f"  {k:<26} {v}" for k, v in summary.items()))
    print(f"  rapport : {out}")
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", default=settings.search_mode, choices=["semantic", "hybrid"])
    ap.add_argument("--answers", action="store_true", help="ask the model too (slower)")
    ap.add_argument("--ids", help="only these question ids, e.g. 3,7,12")
    a = ap.parse_args()
    run(a.mode, a.answers, {int(x) for x in a.ids.split(",")} if a.ids else None)


if __name__ == "__main__":
    main()
