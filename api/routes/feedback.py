from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from db.models import FeedbackRecord
from db.session import get_session

router = APIRouter(prefix="/feedback", tags=["feedback"])


class FeedbackIn(BaseModel):
    session_id: str
    nct_id: str
    signal: str  # "up" or "down"


@router.post("")
def submit_feedback(body: FeedbackIn, db: Session = Depends(get_session)):
    if body.signal not in ("up", "down"):
        raise HTTPException(status_code=422, detail="signal must be 'up' or 'down'")
    rec = FeedbackRecord(session_id=body.session_id, nct_id=body.nct_id, signal=body.signal)
    db.add(rec)
    db.commit()
    return {"ok": True}


@router.get("")
def list_feedback(limit: int = 100, db: Session = Depends(get_session)):
    rows = db.exec(
        select(FeedbackRecord).order_by(FeedbackRecord.created_at.desc()).limit(limit)
    ).all()
    return rows
