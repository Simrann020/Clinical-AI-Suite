from __future__ import annotations

import json
import os
import re
from typing import List

from models import EligibilityAssessment, PatientProfile, TrialCandidate

try:
    import anthropic as _anthropic
    _HAS_SDK = True
except ImportError:
    _HAS_SDK = False

_SYSTEM = """You are a clinical trial eligibility expert.
Given a patient profile and trial eligibility criteria, assess whether the patient is eligible.
Return ONLY valid JSON — no markdown, no prose outside the JSON — matching this exact schema:
{
  "match": <boolean>,
  "inclusion_matches": [<string>],
  "exclusion_hits": [<string>],
  "confidence": <float 0-1>,
  "reasons": [<string>],
  "clinical_reasoning": <one concise paragraph>
}"""


def _parse(text: str) -> dict:
    text = text.strip()
    # Strip markdown code fences
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s*```$", "", text, flags=re.MULTILINE)
    return json.loads(text.strip())


class LLMEligibilityAgent:
    """Claude-powered eligibility assessment with natural language reasoning."""

    MODEL = "claude-haiku-4-5-20251001"

    def __init__(self) -> None:
        api_key = os.getenv("ANTHROPIC_API_KEY", "")
        self._client = _anthropic.Anthropic(api_key=api_key) if (_HAS_SDK and api_key) else None

    @property
    def available(self) -> bool:
        return self._client is not None

    def assess_single(self, patient: PatientProfile, trial: TrialCandidate) -> EligibilityAssessment:
        assert self._client is not None, "ANTHROPIC_API_KEY not set"

        patient_block = (
            f"Age: {patient.age}\n"
            f"Diagnosis: {patient.diagnosis}\n"
            f"ECOG: {patient.ecog_status}\n"
            f"Mutations: {', '.join(patient.mutation_profile) or 'None'}\n"
            f"Prior treatments: {', '.join(patient.prior_treatments) or 'None'}\n"
            f"Location: {patient.location}\n"
            f"Notes: {patient.clinical_notes or 'None'}"
        )
        criteria = (trial.eligibility_text or "Not provided")[:3500]
        trial_block = (
            f"Trial: {trial.nct_id} — {trial.title}\n"
            f"Phase: {trial.phase} | Status: {trial.status}\n\n"
            f"Eligibility criteria:\n{criteria}"
        )

        msg = self._client.messages.create(
            model=self.MODEL,
            max_tokens=512,
            system=_SYSTEM,
            messages=[{
                "role": "user",
                "content": f"Patient:\n{patient_block}\n\nTrial:\n{trial_block}",
            }],
        )
        raw = msg.content[0].text
        data = _parse(raw)

        return EligibilityAssessment(
            nct_id=trial.nct_id,
            match=bool(data.get("match", False)),
            inclusion_matches=data.get("inclusion_matches", []),
            exclusion_hits=data.get("exclusion_hits", []),
            confidence=float(data.get("confidence", 0.5)),
            reasons=data.get("reasons", []),
            clinical_reasoning=data.get("clinical_reasoning", ""),
        )

    def assess(self, patient: PatientProfile, trials: List[TrialCandidate]) -> List[EligibilityAssessment]:
        results: List[EligibilityAssessment] = []
        for trial in trials:
            try:
                results.append(self.assess_single(patient, trial))
            except Exception:
                results.append(EligibilityAssessment(
                    nct_id=trial.nct_id,
                    match=True,
                    confidence=0.4,
                    reasons=["LLM assessment unavailable — optimistic fallback applied."],
                ))
        return results
