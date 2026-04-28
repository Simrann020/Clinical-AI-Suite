from __future__ import annotations

from typing import List

from models import EligibilityAssessment, EvidenceItem, MatchReport, PatientProfile, RankedTrial


class ReportAgent:
    """Builds physician-facing structured summary."""

    def generate(
        self,
        patient: PatientProfile,
        top_trials: List[RankedTrial],
        eligibility: List[EligibilityAssessment],
        evidence: List[EvidenceItem],
    ) -> MatchReport:
        top_titles = ", ".join([t.trial.nct_id for t in top_trials[:3]]) or "no trials"
        summary = (
            f"Patient with {patient.diagnosis} has {len(top_trials)} ranked trial matches. "
            f"Highest-priority options include {top_titles}. "
            "Report is grounded in trial metadata and PubMed citations."
        )
        return MatchReport(
            patient_id=patient.patient_id,
            summary=summary,
            top_trials=top_trials,
            eligibility_summary=eligibility,
            evidence=evidence,
        )
