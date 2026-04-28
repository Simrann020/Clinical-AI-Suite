from __future__ import annotations

from typing import Dict


def make_shap_like_explanation(features: Dict[str, float]) -> Dict[str, float]:
    """
    Produces a deterministic feature-attribution map.
    Placeholder until true SHAP integration is trained on project-specific data.
    """
    weights = {
        "diagnosis_match": 0.35,
        "mutation_match": 0.30,
        "status_open": 0.15,
        "location_proximity": 0.10,
        "phase_bonus": 0.10,
    }
    return {k: round(features.get(k, 0.0) * w, 4) for k, w in weights.items()}
