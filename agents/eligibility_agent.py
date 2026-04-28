from __future__ import annotations

import re
from typing import List

from models import EligibilityAssessment, PatientProfile, TrialCandidate
from nlp.extractor import extract_entities


class EligibilityAgent:
    """Heuristic eligibility checker using criteria text + extracted entities."""

    def assess(self, patient: PatientProfile, trials: List[TrialCandidate]) -> List[EligibilityAssessment]:
        note_entities = extract_entities(patient.clinical_notes or "")
        all_mutations = set([m.upper() for m in patient.mutation_profile] + [m.upper() for m in note_entities["mutations"]])
        diagnosis = patient.diagnosis.lower()

        assessments: List[EligibilityAssessment] = []
        for trial in trials:
            criteria = (trial.eligibility_text or "").lower()
            inclusion_matches = []
            exclusion_hits = []
            reasons = []

            if diagnosis and (diagnosis in trial.title.lower() or diagnosis in criteria or diagnosis in trial.condition.lower()):
                inclusion_matches.append("diagnosis match")
            else:
                reasons.append("diagnosis not explicit")

            mutation_hit = False
            for mutation in all_mutations:
                if mutation and re.search(rf"\b{re.escape(mutation.lower())}\b", criteria):
                    inclusion_matches.append(f"mutation match: {mutation}")
                    mutation_hit = True
                    break
            if not mutation_hit and all_mutations:
                reasons.append("no mutation evidence in criteria")

            if patient.ecog_status >= 3 and "ecog 0" in criteria:
                exclusion_hits.append("ecog too high")

            age_eligible = True
            if "18 years" in criteria and patient.age < 18:
                age_eligible = False
                exclusion_hits.append("below minimum age")

            match = bool(inclusion_matches) and not exclusion_hits and age_eligible
            confidence = min(1.0, 0.4 + 0.2 * len(inclusion_matches) - 0.2 * len(exclusion_hits))

            assessments.append(
                EligibilityAssessment(
                    nct_id=trial.nct_id,
                    match=match,
                    inclusion_matches=inclusion_matches,
                    exclusion_hits=exclusion_hits,
                    confidence=max(0.0, confidence),
                    reasons=reasons,
                )
            )

        return assessments
