from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

import xgboost as xgb
from explainability.shap_report import make_shap_like_explanation
from models import EligibilityAssessment, PatientProfile, RankedTrial, TrialCandidate


class RankerAgent:
    """Scores trials via trained XGBoost model with fallback heuristics."""

    DEFAULT_FEATURES = [
        "diagnosis_match",
        "mutation_match",
        "status_open",
        "location_proximity",
        "phase_bonus",
    ]

    def __init__(self) -> None:
        self.project_root = Path(__file__).resolve().parent.parent
        self.model_path = self.project_root / "artifacts" / "ranker_model.json"
        self.feature_path = self.project_root / "artifacts" / "ranker_features.json"
        self.model: xgb.Booster | None = None
        self.feature_names: List[str] = self.DEFAULT_FEATURES[:]
        self._load_model_if_available()

    def _load_model_if_available(self) -> None:
        if not self.model_path.exists():
            return
        model = xgb.Booster()
        model.load_model(str(self.model_path))
        self.model = model
        if self.feature_path.exists():
            payload = json.loads(self.feature_path.read_text())
            names = payload.get("feature_names", [])
            if names:
                self.feature_names = names

    def _extract_features(
        self,
        patient: PatientProfile,
        trial: TrialCandidate,
        assess: EligibilityAssessment | None,
    ) -> Dict[str, float]:
        diagnosis_match = 1.0 if patient.diagnosis.lower() in (trial.title + " " + trial.condition).lower() else 0.0
        mutation_match = 1.0 if assess and any("mutation match" in x for x in assess.inclusion_matches) else 0.0
        status_open = 1.0 if "RECRUITING" in trial.status or "NOT_YET_RECRUITING" in trial.status else 0.5
        location_proximity = 1.0 if any(patient.location.lower() in loc.lower() for loc in trial.locations) else 0.4
        phase_bonus = 1.0 if "PHASE3" in trial.phase.replace(" ", "").upper() else 0.7
        return {
            "diagnosis_match": diagnosis_match,
            "mutation_match": mutation_match,
            "status_open": status_open,
            "location_proximity": location_proximity,
            "phase_bonus": phase_bonus,
        }

    def _heuristic_score(self, features: Dict[str, float]) -> float:
        return (
            0.35 * features["diagnosis_match"]
            + 0.30 * features["mutation_match"]
            + 0.15 * features["status_open"]
            + 0.10 * features["location_proximity"]
            + 0.10 * features["phase_bonus"]
        )

    def _model_score_and_explain(self, features: Dict[str, float]) -> tuple[float, Dict[str, float]]:
        assert self.model is not None
        row = [[features[name] for name in self.feature_names]]
        dmatrix = xgb.DMatrix(row, feature_names=self.feature_names)
        prob = float(self.model.predict(dmatrix)[0])
        contribs = self.model.predict(dmatrix, pred_contribs=True)[0]
        explanation = {
            feature: round(float(contribs[idx]), 4)
            for idx, feature in enumerate(self.feature_names)
        }
        return prob, explanation

    def rank(
        self,
        patient: PatientProfile,
        trials: List[TrialCandidate],
        eligibility: List[EligibilityAssessment],
        top_k: int = 5,
    ) -> List[RankedTrial]:
        elig_by_nct: Dict[str, EligibilityAssessment] = {e.nct_id: e for e in eligibility}
        scored_rows: List[dict] = []

        for trial in trials:
            assess = elig_by_nct.get(trial.nct_id)
            features = self._extract_features(patient, trial, assess)
            heuristic_score = self._heuristic_score(features)
            if self.model is not None:
                model_score, explanation = self._model_score_and_explain(features)
                scoring_mode = "xgboost"
            else:
                model_score = heuristic_score
                explanation = make_shap_like_explanation(features)
                scoring_mode = "heuristic"

            supplemental = min(
                1.0,
                (assess.confidence if assess else 0.3) * 0.5
                + 0.25 * features["mutation_match"]
                + 0.25 * features["phase_bonus"],
            )
            blended_score = 0.6 * model_score + 0.3 * heuristic_score + 0.1 * supplemental
            scored_rows.append(
                {
                    "trial": trial,
                    "assess": assess,
                    "features": features,
                    "explanation": explanation,
                    "scoring_mode": scoring_mode,
                    "blended_score": blended_score,
                }
            )

        if not scored_rows:
            return []

        raw_scores = [row["blended_score"] for row in scored_rows]
        score_min = min(raw_scores)
        score_max = max(raw_scores)
        score_range = score_max - score_min
        use_rank_spread = score_range < 0.02

        scored_rows.sort(key=lambda x: x["blended_score"], reverse=True)
        ranked: List[RankedTrial] = []
        total = len(scored_rows)
        for idx, row in enumerate(scored_rows):
            if use_rank_spread and total > 1:
                score = 0.62 + 0.33 * (1 - (idx / (total - 1)))
            else:
                score = 0.62 + 0.33 * ((row["blended_score"] - score_min) / (score_range + 1e-9))
            assess = row["assess"]
            confidence = min(1.0, (assess.confidence if assess else 0.3) * 0.7 + score * 0.3)
            ranked.append(
                RankedTrial(
                    trial=row["trial"],
                    score=round(score, 4),
                    confidence=round(confidence, 4),
                    scoring_mode=row["scoring_mode"],
                    features=row["features"],
                    shap_like_explanation=row["explanation"],
                )
            )

        return ranked[:top_k]
