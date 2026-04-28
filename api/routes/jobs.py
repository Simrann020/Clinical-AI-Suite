import asyncio
import json
import time
import uuid
from typing import Dict

import structlog
from fastapi import APIRouter, Body, Request
from sse_starlette.sse import EventSourceResponse
from sqlmodel import Session

from api.limiter import limiter
from db.models import SessionRecord
from db.session import engine
from graph.pipeline import ClinicalTrialPipeline
from models import PatientProfile

logger = structlog.get_logger()
router = APIRouter(prefix="/jobs", tags=["jobs"])
pipeline = ClinicalTrialPipeline()

# job_id → asyncio.Queue  (cleaned up 5 min after completion)
_queues: Dict[str, asyncio.Queue] = {}


async def _cleanup(job_id: str, delay: float = 300.0) -> None:
    await asyncio.sleep(delay)
    _queues.pop(job_id, None)


async def _run(job_id: str, patient: PatientProfile) -> None:
    queue = _queues[job_id]
    start = time.monotonic()
    eligibility_mode = "heuristic"
    try:
        async for event in pipeline.run_streaming(patient):
            if event.get("stage") == "eligibility" and event.get("status") == "done":
                eligibility_mode = event.get("mode", "heuristic")
            if event.get("stage") == "complete":
                report_data = event.get("report", {})
                latency_ms = (time.monotonic() - start) * 1000
                with Session(engine) as db:
                    rec = SessionRecord(
                        patient_id=patient.patient_id,
                        patient_profile=patient.model_dump_json(),
                        report=json.dumps(report_data),
                        latency_ms=round(latency_ms, 1),
                        trial_count=len(report_data.get("top_trials", [])),
                        eligibility_mode=eligibility_mode,
                    )
                    db.add(rec)
                    db.commit()
                    db.refresh(rec)
                event["session_id"] = rec.id
                logger.info("job_complete", job_id=job_id, session_id=rec.id, latency_ms=round(latency_ms, 1))
            await queue.put(event)
    except Exception as exc:
        logger.error("job_error", job_id=job_id, error=str(exc))
        await queue.put({"stage": "error", "status": "failed", "error": str(exc)})
    finally:
        await queue.put(None)
        asyncio.create_task(_cleanup(job_id))


@router.post("")
@limiter.limit("20/minute")
async def create_job(request: Request, patient: PatientProfile = Body(...)) -> dict:
    job_id = str(uuid.uuid4())
    _queues[job_id] = asyncio.Queue()
    asyncio.create_task(_run(job_id, patient))
    logger.info("job_created", job_id=job_id, patient_id=patient.patient_id)
    return {"job_id": job_id, "stream_url": f"/jobs/{job_id}/stream"}


@router.get("/{job_id}/stream")
async def stream_job(job_id: str) -> EventSourceResponse:
    queue = _queues.get(job_id)

    async def _gen():
        if queue is None:
            yield {"data": json.dumps({"stage": "error", "error": "Job not found or expired"})}
            return
        try:
            while True:
                event = await asyncio.wait_for(queue.get(), timeout=180.0)
                if event is None:
                    break
                yield {"data": json.dumps(event)}
        except asyncio.TimeoutError:
            yield {"data": json.dumps({"stage": "error", "error": "Pipeline timeout"})}

    return EventSourceResponse(_gen())
