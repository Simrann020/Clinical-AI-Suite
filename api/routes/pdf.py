from __future__ import annotations

import io
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from db.models import SessionRecord
from db.session import get_session
from services.pdf_export import generate_pdf

router = APIRouter(prefix="/pdf", tags=["pdf"])


@router.get("/{session_id}")
def download_pdf(session_id: str, db: Session = Depends(get_session)):
    record = db.get(SessionRecord, session_id)
    if not record:
        raise HTTPException(status_code=404, detail="Session not found")

    report = json.loads(record.report)
    patient = json.loads(record.patient_profile)

    pdf_bytes = generate_pdf(report, patient)
    filename = f"trial_match_{session_id[:8]}.pdf"
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
