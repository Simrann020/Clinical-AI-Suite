import json
import os
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile

from agents.scribe_agent import ScribeAgent
from api.limiter import limiter
from env_bootstrap import clean_env_value, load_dotenv_files
from models import ICD10Suggestion, ScribeExtractResponse, ScribeRequest, ScribeResponse
from services.document_extract import extract_text_from_bytes

router = APIRouter(prefix="/scribe", tags=["scribe"])

# Lazy agent: reload .env each time keys might have been added; avoids stale "no key" after first import.
_agent: ScribeAgent | None = None


def _project_root() -> Path:
    # api/routes/scribe.py → clinical-trial-agent/
    return Path(__file__).resolve().parent.parent.parent


def _get_agent() -> ScribeAgent:
    global _agent
    load_dotenv_files()
    if _agent is None or not _agent.available:
        _agent = ScribeAgent()
    return _agent


@router.get("/status")
async def scribe_status() -> dict:
    """Whether scribe can run (keys + optional OpenAI SDK)."""
    load_dotenv_files()
    a = ScribeAgent()
    try:
        import openai  # noqa: F401
        openai_sdk = True
    except ImportError:
        openai_sdk = False
    return {
        "anthropic_key_present": bool(clean_env_value(os.getenv("ANTHROPIC_API_KEY"))),
        "openai_key_present": bool(clean_env_value(os.getenv("OPENAI_API_KEY"))),
        "env_files_checked": [
            str(_project_root() / ".env"),
            str(_project_root().parent / ".env"),
        ],
        "openai_sdk_installed": openai_sdk,
        "scribe_available": a.available,
        "scribe_llm_provider_env": os.getenv("SCRIBE_LLM_PROVIDER", "auto"),
    }


_MAX_UPLOAD = 10 * 1024 * 1024


@router.post("/extract", response_model=ScribeExtractResponse)
@limiter.limit("30/minute")
async def extract_document(request: Request, file: UploadFile = File(...)) -> ScribeExtractResponse:
    """Extract plain text from .txt, .pdf, or .docx for use as scribe transcript (no LLM call)."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename.")
    content = await file.read()
    if len(content) > _MAX_UPLOAD:
        raise HTTPException(status_code=400, detail="File too large (max 10 MB).")
    try:
        text, fmt = extract_text_from_bytes(content, file.filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ScribeExtractResponse(
        text=text,
        filename=file.filename,
        format=fmt,
        char_count=len(text),
    )


@router.post("/note", response_model=ScribeResponse)
@limiter.limit("10/minute")
async def generate_clinical_note(body: ScribeRequest, request: Request) -> ScribeResponse:
    """Generate a structured SOAP-style draft from a visit transcript (Claude or OpenAI)."""
    agent = _get_agent()
    if not agent.available:
        raise HTTPException(
            status_code=503,
            detail=(
                "Medical scribe needs an LLM key. Add ANTHROPIC_API_KEY and/or OPENAI_API_KEY to "
                f"{_project_root() / '.env'} then restart uvicorn. "
                "For OpenAI, run: pip install openai. "
                "Optional: SCRIBE_LLM_PROVIDER=anthropic|openai|auto. "
                "GET /scribe/status shows what the server sees."
            ),
        )
    try:
        data = agent.generate(
            transcript=body.transcript,
            specialty=body.specialty,
            visit_type=body.visit_type,
        )
        icd = [ICD10Suggestion(**row) for row in data.get("icd10_codes", []) if row.get("code")]
        return ScribeResponse(
            llm_provider=agent.last_provider,
            chief_complaint=data.get("chief_complaint", ""),
            hpi=data.get("hpi", ""),
            ros_relevant=data.get("ros_relevant", ""),
            past_medical_history=data.get("past_medical_history", ""),
            medications=data.get("medications", ""),
            allergies=data.get("allergies", ""),
            social_history=data.get("social_history", ""),
            family_history=data.get("family_history", ""),
            physical_exam=data.get("physical_exam", ""),
            assessment=data.get("assessment", ""),
            plan=data.get("plan", ""),
            icd10_codes=icd,
            clinical_decision_explanation=data.get("clinical_decision_explanation", ""),
            soap_note=data.get("soap_note", ""),
        )
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail=f"Model returned invalid JSON: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
