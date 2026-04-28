from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from db.models import SessionRecord
from db.session import get_session

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.get("")
def list_sessions(limit: int = 30, db: Session = Depends(get_session)):
    rows = db.exec(
        select(SessionRecord).order_by(SessionRecord.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": r.id,
            "patient_id": r.patient_id,
            "trial_count": r.trial_count,
            "latency_ms": r.latency_ms,
            "eligibility_mode": r.eligibility_mode,
            "created_at": r.created_at.isoformat(),
            "diagnosis": json.loads(r.patient_profile).get("diagnosis", ""),
        }
        for r in rows
    ]


@router.get("/{session_id}")
def get_session_detail(session_id: str, db: Session = Depends(get_session)):
    record = db.get(SessionRecord, session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Session not found")
    return {
        "id": record.id,
        "patient_id": record.patient_id,
        "trial_count": record.trial_count,
        "latency_ms": record.latency_ms,
        "created_at": record.created_at.isoformat(),
        "patient_profile": json.loads(record.patient_profile),
        "report": json.loads(record.report),
    }


@router.delete("/{session_id}")
def delete_session(session_id: str, db: Session = Depends(get_session)):
    record = db.get(SessionRecord, session_id)
    if record:
        db.delete(record)
        db.commit()
    return {"ok": True}
