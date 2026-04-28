from __future__ import annotations

import csv
import random
from pathlib import Path


FEATURES = [
    "diagnosis_match",
    "mutation_match",
    "status_open",
    "location_proximity",
    "phase_bonus",
]


def synthesize_row() -> dict:
    diagnosis_match = random.choice([0.0, 1.0])
    mutation_match = random.choice([0.0, 1.0])
    status_open = random.choice([1.0, 0.75, 0.5])
    location_proximity = random.choice([1.0, 0.7, 0.4])
    phase_bonus = random.choice([1.0, 0.85, 0.7])

    latent_score = (
        0.35 * diagnosis_match
        + 0.30 * mutation_match
        + 0.15 * status_open
        + 0.10 * location_proximity
        + 0.10 * phase_bonus
        + random.uniform(-0.08, 0.08)
    )
    label = 1 if latent_score >= 0.62 else 0

    return {
        "diagnosis_match": diagnosis_match,
        "mutation_match": mutation_match,
        "status_open": status_open,
        "location_proximity": location_proximity,
        "phase_bonus": phase_bonus,
        "label": label,
    }


def main() -> None:
    random.seed(42)
    out_path = Path(__file__).resolve().parent.parent / "data" / "training" / "ranker_training.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    rows = [synthesize_row() for _ in range(3000)]
    with out_path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*FEATURES, "label"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {out_path}")


if __name__ == "__main__":
    main()
