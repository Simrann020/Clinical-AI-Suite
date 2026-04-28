from __future__ import annotations

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def compute_semantic_score(patient_text: str, trial_text: str) -> float:
    """TF-IDF cosine similarity between patient clinical context and trial text."""
    if not patient_text.strip() or not trial_text.strip():
        return 0.0
    try:
        vec = TfidfVectorizer(stop_words="english", max_features=2000, ngram_range=(1, 2))
        tfidf = vec.fit_transform([patient_text, trial_text])
        return float(round(cosine_similarity(tfidf[0:1], tfidf[1:2])[0][0], 4))
    except Exception:
        return 0.0


def build_patient_text(patient) -> str:
    parts = [
        patient.diagnosis,
        patient.clinical_notes or "",
        " ".join(patient.mutation_profile),
        " ".join(patient.prior_treatments),
    ]
    return " ".join(p for p in parts if p)


def build_trial_text(trial) -> str:
    return f"{trial.title} {trial.condition} {trial.eligibility_text[:1200]}"
