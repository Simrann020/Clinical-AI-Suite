from models import PatientProfile
from graph.pipeline import ClinicalTrialPipeline


def test_pipeline_runs_and_returns_report():
    pipeline = ClinicalTrialPipeline()
    patient = PatientProfile(
        patient_id="test-1",
        age=60,
        diagnosis="non-small cell lung cancer",
        prior_treatments=["chemotherapy"],
        mutation_profile=["EGFR"],
        ecog_status=1,
        location="Texas",
        clinical_notes="ECOG 1 with EGFR mutation",
    )

    result = pipeline.run(patient, max_candidates=5, top_k=3)
    report = result["report"]

    assert report.patient_id == "test-1"
    assert isinstance(report.summary, str)
    assert len(report.top_trials) <= 3
