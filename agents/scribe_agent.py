"""LLM-powered clinical documentation from visit transcript (decision support only).

Supports Anthropic (Claude) or OpenAI (GPT) via SCRIBE_LLM_PROVIDER / keys — see .env.example.
"""

import json
import os
import re
from typing import Any, Dict, List, Literal, Optional

from env_bootstrap import clean_env_value, load_dotenv_files

try:
    import anthropic as _anthropic
    _HAS_ANTHROPIC = True
except ImportError:
    _HAS_ANTHROPIC = False

try:
    from openai import OpenAI as _OpenAIClient
    _HAS_OPENAI = True
except ImportError:
    _HAS_OPENAI = False

_SYSTEM = """You are an expert medical documentation assistant for licensed clinicians.
You receive a visit transcript (may be labeled Doctor/Patient or similar). Produce a draft clinical note for the clinician to review and edit before signing.

Rules:
- Do not invent facts not supported by the transcript; use "Not discussed" only when a section truly had no content.
- Use professional clinical language. Preserve uncertainty when the transcript is vague.
- Output ONLY valid JSON — no markdown fences, no commentary — matching the schema exactly.

Required JSON schema:
{
  "chief_complaint": "<string>",
  "hpi": "<string — history of present illness>",
  "ros_relevant": "<string — pertinent positives/negatives only>",
  "past_medical_history": "<string>",
  "medications": "<string — list or narrative>",
  "allergies": "<string>",
  "social_history": "<string>",
  "family_history": "<string>",
  "physical_exam": "<string>",
  "assessment": "<string — problem-oriented assessment>",
  "plan": "<string — numbered or bulleted plan items; OR a JSON array of strings, one step per item>",
  "icd10_codes": [
    {"code": "<ICD-10-CM code like J44.1>", "description": "<short description>", "rationale": "<1 sentence tie to transcript>"}
  ],
  "clinical_decision_explanation": "<2–4 sentences: how chief complaint, HPI, and assessment connect; what you prioritized; what remains unclear>"
}

Include 3–8 ICD-10-CM suggestions when clinically appropriate; fewer if the visit is narrow. Codes must be plausible US clinical billing codes for the content discussed."""

CLAUDE_MODEL = "claude-haiku-4-5-20251001"


def _strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s*```$", "", text, flags=re.MULTILINE)
    return text.strip()


def _build_soap(payload: Dict[str, Any]) -> str:
    parts = [
        "S — SUBJECTIVE",
        f"Chief Complaint:\n{payload.get('chief_complaint', '')}",
        f"\nHistory of Present Illness:\n{payload.get('hpi', '')}",
        f"\nReview of Systems (pertinent):\n{payload.get('ros_relevant', '')}",
        f"\nPast Medical History:\n{payload.get('past_medical_history', '')}",
        f"\nMedications:\n{payload.get('medications', '')}",
        f"\nAllergies:\n{payload.get('allergies', '')}",
        f"\nSocial History:\n{payload.get('social_history', '')}",
        f"\nFamily History:\n{payload.get('family_history', '')}",
        "\nO — OBJECTIVE",
        f"\nPhysical Exam:\n{payload.get('physical_exam', '')}",
        "\nA — ASSESSMENT",
        f"\n{payload.get('assessment', '')}",
        "\nP — PLAN",
        f"\n{payload.get('plan', '')}",
    ]
    return "\n".join(parts).strip()


def _coerce_note_text(val: Any, numbered_list: bool = False) -> str:
    """Models sometimes return plan/assessment as JSON arrays; normalize for SOAP text."""
    if val is None:
        return ""
    if isinstance(val, list):
        parts = [str(x).strip() for x in val if str(x).strip()]
        if numbered_list:
            return "\n".join(f"{i + 1}. {p}" for i, p in enumerate(parts))
        return "\n".join(parts)
    return str(val).strip()


def _normalize_icd_and_sections(data: Dict[str, Any]) -> Dict[str, Any]:
    icd_raw = data.get("icd10_codes") or []
    icd10_normalized: List[Dict[str, str]] = []
    for item in icd_raw[:12]:
        if isinstance(item, dict):
            icd10_normalized.append({
                "code": str(item.get("code", "")).strip(),
                "description": str(item.get("description", "")).strip(),
                "rationale": str(item.get("rationale", "")).strip(),
            })
    payload = {
        "chief_complaint": _coerce_note_text(data.get("chief_complaint")),
        "hpi": _coerce_note_text(data.get("hpi")),
        "ros_relevant": _coerce_note_text(data.get("ros_relevant")),
        "past_medical_history": _coerce_note_text(data.get("past_medical_history")),
        "medications": _coerce_note_text(data.get("medications")),
        "allergies": _coerce_note_text(data.get("allergies")),
        "social_history": _coerce_note_text(data.get("social_history")),
        "family_history": _coerce_note_text(data.get("family_history")),
        "physical_exam": _coerce_note_text(data.get("physical_exam")),
        "assessment": _coerce_note_text(data.get("assessment")),
        "plan": _coerce_note_text(data.get("plan"), numbered_list=True),
        "icd10_codes": icd10_normalized,
        "clinical_decision_explanation": str(data.get("clinical_decision_explanation", "")).strip(),
    }
    payload["soap_note"] = _build_soap(payload)
    return payload


class ScribeAgent:
    """Resolves OpenAI vs Anthropic from env; sets last_provider after generate()."""

    def __init__(self) -> None:
        load_dotenv_files()
        self._anthropic = None
        a_key = clean_env_value(os.getenv("ANTHROPIC_API_KEY"))
        if _HAS_ANTHROPIC and a_key:
            self._anthropic = _anthropic.Anthropic(api_key=a_key)
        self._openai = None
        o_key = clean_env_value(os.getenv("OPENAI_API_KEY"))
        if _HAS_OPENAI and o_key:
            self._openai = _OpenAIClient(api_key=o_key)
        self.last_provider: str = ""
        self._openai_model = os.getenv("OPENAI_SCRIBE_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"

    def _desired_provider(self) -> Optional[Literal["anthropic", "openai"]]:
        raw = (os.getenv("SCRIBE_LLM_PROVIDER") or "auto").strip().lower()
        if raw == "openai":
            return "openai" if self._openai is not None else None
        if raw == "anthropic":
            return "anthropic" if self._anthropic is not None else None
        # auto: prefer Anthropic if configured (matches rest of app), else OpenAI
        if self._anthropic is not None:
            return "anthropic"
        if self._openai is not None:
            return "openai"
        return None

    @property
    def available(self) -> bool:
        return self._desired_provider() is not None

    def generate(self, transcript: str, specialty: Optional[str], visit_type: Optional[str]) -> Dict[str, Any]:
        want = self._desired_provider()
        if want is None:
            raise RuntimeError(
                "No LLM configured for scribe. Set ANTHROPIC_API_KEY and/or OPENAI_API_KEY "
                "and SCRIBE_LLM_PROVIDER (anthropic | openai | auto)."
            )

        meta: List[str] = []
        if specialty:
            meta.append(f"Specialty context: {specialty}")
        if visit_type:
            meta.append(f"Visit type: {visit_type}")
        meta_block = "\n".join(meta) if meta else "(none)"
        user = f"{meta_block}\n\n--- TRANSCRIPT ---\n{transcript.strip()[:48000]}\n--- END ---"

        if want == "anthropic":
            if self._anthropic is None:
                raise RuntimeError("SCRIBE_LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is missing.")
            msg = self._anthropic.messages.create(
                model=CLAUDE_MODEL,
                max_tokens=4096,
                system=_SYSTEM,
                messages=[{"role": "user", "content": user}],
            )
            raw = msg.content[0].text
            self.last_provider = "anthropic"
        else:
            if self._openai is None:
                raise RuntimeError("SCRIBE_LLM_PROVIDER=openai but OPENAI_API_KEY is missing.")
            resp = self._openai.chat.completions.create(
                model=self._openai_model,
                max_tokens=4096,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": _SYSTEM},
                    {"role": "user", "content": user},
                ],
            )
            raw = (resp.choices[0].message.content or "").strip()
            self.last_provider = "openai"

        data = json.loads(_strip_fences(raw))
        return _normalize_icd_and_sections(data)
