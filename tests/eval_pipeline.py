from __future__ import annotations

import statistics
import time

from graph.pipeline import ClinicalTrialPipeline
from models import PatientProfile


def retrieval_precision_at_k(report, diagnosis: str, k: int = 10) -> float:
    diagnosis_l = diagnosis.lower()
    ranked = report.top_trials[:k]
    if not ranked:
        return 0.0
    relevant = 0
    for item in ranked:
        text = f"{item.trial.title} {item.trial.condition}".lower()
        if diagnosis_l in text or "nsclc" in text:
            relevant += 1
    return relevant / len(ranked)


def main() -> None:
    patients = [
        PatientProfile(
            patient_id="eval-1",
            age=57,
            diagnosis="non-small cell lung cancer",
            prior_treatments=["platinum chemotherapy"],
            mutation_profile=["EGFR"],
            ecog_status=1,
            location="Texas",
            clinical_notes="ECOG 1 with EGFR mutation and metastatic NSCLC.",
        ),
        PatientProfile(
            patient_id="eval-2",
            age=66,
            diagnosis="non-small cell lung cancer",
            prior_treatments=["immunotherapy"],
            mutation_profile=["ALK"],
            ecog_status=1,
            location="California",
            clinical_notes="ALK positive NSCLC, ECOG 1.",
        ),
        PatientProfile(
            patient_id="eval-3",
            age=49,
            diagnosis="non-small cell lung cancer",
            prior_treatments=["osimertinib"],
            mutation_profile=["EGFR"],
            ecog_status=2,
            location="New York",
            clinical_notes="EGFR mutant progression after third-generation TKI.",
        ),
    ]

    pipeline = ClinicalTrialPipeline()
    latencies = []
    precisions = []
    evidence_high = 0
    evidence_total = 0

    for patient in patients:
        started = time.perf_counter()
        result = pipeline.run(patient, max_candidates=20, top_k=10)
        latency = time.perf_counter() - started
        report = result["report"]
        latencies.append(latency)
        precisions.append(retrieval_precision_at_k(report, patient.diagnosis, k=10))
        for item in report.evidence:
            evidence_total += 1
            if item.evidence_quality == "high":
                evidence_high += 1

    p50 = statistics.median(latencies)
    p95 = sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)]
    avg_precision = sum(precisions) / len(precisions)
    high_ratio = (evidence_high / evidence_total) if evidence_total else 0.0

    print("=== Pipeline Evaluation ===")
    print(f"patients: {len(patients)}")
    print(f"retrieval_precision@10: {avg_precision:.3f}")
    print(f"latency_p50_sec: {p50:.2f}")
    print(f"latency_p95_sec: {p95:.2f}")
    print(f"high_quality_evidence_ratio: {high_ratio:.3f}")


if __name__ == "__main__":
    main()
