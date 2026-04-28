from __future__ import annotations

import uuid
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class SessionRecord(SQLModel, table=True):
    __tablename__ = "sessions"

    id: str = Field(default_factory=lambda: str(uuid.uuid4()), primary_key=True)
    patient_id: str = Field(index=True)
    patient_profile: str  # JSON blob
    report: str  # JSON blob
    latency_ms: float = 0.0
    trial_count: int = 0
    eligibility_mode: str = "heuristic"
    created_at: datetime = Field(default_factory=datetime.utcnow)


class FeedbackRecord(SQLModel, table=True):
    __tablename__ = "feedback"

    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: str = Field(index=True)
    nct_id: str
    signal: str  # "up" or "down"
    created_at: datetime = Field(default_factory=datetime.utcnow)
