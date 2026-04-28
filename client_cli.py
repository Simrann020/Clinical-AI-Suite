from __future__ import annotations

import argparse
import json
from pathlib import Path

import requests


def _final_report_from_job_stream(base: str, job_id: str, timeout: int = 300) -> dict:
    """Consume GET /jobs/{id}/stream (SSE) until stage=complete or error."""
    url = f"{base.rstrip('/')}/jobs/{job_id}/stream"
    with requests.get(url, stream=True, timeout=timeout) as r:
        r.raise_for_status()
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"):
                continue
            raw = line[5:].lstrip()
            if not raw:
                continue
            try:
                ev = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if ev.get("stage") == "error":
                raise RuntimeError(ev.get("error", json.dumps(ev)))
            if ev.get("stage") == "complete" and ev.get("report"):
                return ev["report"]
    raise RuntimeError("Stream ended without a complete report (timeout or disconnect).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Call clinical trial matching API (async jobs + SSE)")
    parser.add_argument("--api-base", default="http://localhost:8000", help="FastAPI base URL")
    parser.add_argument(
        "--patient-json",
        default="data/sample_patients/demo_patient.json",
        help="Path to patient profile JSON",
    )
    args = parser.parse_args()

    patient_path = Path(args.patient_json)
    payload = json.loads(patient_path.read_text())
    base = args.api_base.rstrip("/")

    created = requests.post(f"{base}/jobs", json=payload, timeout=60)
    created.raise_for_status()
    job_id = created.json()["job_id"]
    report = _final_report_from_job_stream(base, job_id)

    print("\n=== Clinical Trial Match Report ===")
    print(f"Patient ID: {report['patient_id']}")
    print(f"Summary: {report['summary']}\n")

    print("Top Trials:")
    for idx, item in enumerate(report["top_trials"], start=1):
        trial = item["trial"]
        print(
            f"{idx}. {trial['nct_id']} | score={item['score']} | confidence={item['confidence']} | {trial['title']}"
        )
        print(f"   URL: {trial['url']}")

    print("\nEvidence:")
    for ev in report["evidence"]:
        print(f"- {ev['nct_id']} -> {ev['title']} ({ev['source_url']})")


if __name__ == "__main__":
    main()
