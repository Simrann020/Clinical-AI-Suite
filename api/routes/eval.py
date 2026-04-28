from __future__ import annotations

import subprocess
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlmodel import Session, func, select

from db.models import FeedbackRecord, SessionRecord
from db.session import get_session

router = APIRouter(prefix="/eval", tags=["eval"])
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


@router.get("/metrics")
def get_metrics(db: Session = Depends(get_session)):
    total = db.exec(select(func.count(SessionRecord.id))).one() or 0
    avg_lat = db.exec(select(func.avg(SessionRecord.latency_ms))).one() or 0.0
    avg_trials = db.exec(select(func.avg(SessionRecord.trial_count))).one() or 0.0
    pos = db.exec(select(func.count(FeedbackRecord.id)).where(FeedbackRecord.signal == "up")).one() or 0
    neg = db.exec(select(func.count(FeedbackRecord.id)).where(FeedbackRecord.signal == "down")).one() or 0
    llm_sessions = db.exec(
        select(func.count(SessionRecord.id)).where(SessionRecord.eligibility_mode == "llm")
    ).one() or 0

    recent = db.exec(
        select(SessionRecord).order_by(SessionRecord.created_at.desc()).limit(10)
    ).all()

    return {
        "total_sessions": total,
        "avg_latency_ms": round(avg_lat, 1),
        "avg_trials_matched": round(avg_trials, 1),
        "llm_eligibility_sessions": llm_sessions,
        "feedback": {"positive": pos, "negative": neg, "total": pos + neg},
        "recent_runs": [
            {
                "patient_id": r.patient_id,
                "diagnosis": __import__("json").loads(r.patient_profile).get("diagnosis", ""),
                "trial_count": r.trial_count,
                "latency_ms": round(r.latency_ms, 1),
                "eligibility_mode": r.eligibility_mode,
                "created_at": r.created_at.isoformat(),
            }
            for r in recent
        ],
    }


def _do_retrain() -> None:
    subprocess.run(["python", str(_PROJECT_ROOT / "training" / "generate_dataset.py")], check=False)
    subprocess.run(["python", str(_PROJECT_ROOT / "training" / "train_ranker.py")], check=False)


@router.post("/retrain")
def trigger_retrain(background_tasks: BackgroundTasks):
    background_tasks.add_task(_do_retrain)
    return {"status": "Retraining started in background. Artifacts will update when complete."}
