from __future__ import annotations

import csv
import json
from pathlib import Path

import xgboost as xgb


FEATURES = [
    "diagnosis_match",
    "mutation_match",
    "status_open",
    "location_proximity",
    "phase_bonus",
]


def load_dataset(path: Path) -> tuple[list[list[float]], list[int]]:
    x_rows: list[list[float]] = []
    y_rows: list[int] = []
    with path.open() as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            x_rows.append([float(row[f]) for f in FEATURES])
            y_rows.append(int(row["label"]))
    return x_rows, y_rows


def split_train_valid(x_rows: list[list[float]], y_rows: list[int], valid_ratio: float = 0.2):
    split = int(len(x_rows) * (1 - valid_ratio))
    return (
        x_rows[:split],
        y_rows[:split],
        x_rows[split:],
        y_rows[split:],
    )


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    dataset_path = project_root / "data" / "training" / "ranker_training.csv"
    if not dataset_path.exists():
        raise FileNotFoundError(
            f"Dataset missing at {dataset_path}. Run training/generate_dataset.py first."
        )

    x_rows, y_rows = load_dataset(dataset_path)
    x_train, y_train, x_valid, y_valid = split_train_valid(x_rows, y_rows)

    dtrain = xgb.DMatrix(x_train, label=y_train, feature_names=FEATURES)
    dvalid = xgb.DMatrix(x_valid, label=y_valid, feature_names=FEATURES)

    params = {
        "objective": "binary:logistic",
        "eval_metric": ["logloss", "auc"],
        "eta": 0.08,
        "max_depth": 4,
        "subsample": 0.9,
        "colsample_bytree": 0.9,
        "seed": 42,
    }
    model = xgb.train(
        params=params,
        dtrain=dtrain,
        num_boost_round=150,
        evals=[(dtrain, "train"), (dvalid, "valid")],
        verbose_eval=False,
    )

    artifacts = project_root / "artifacts"
    artifacts.mkdir(parents=True, exist_ok=True)
    model_path = artifacts / "ranker_model.json"
    feature_path = artifacts / "ranker_features.json"

    model.save_model(model_path)
    feature_path.write_text(json.dumps({"feature_names": FEATURES}, indent=2))
    print(f"Saved model to {model_path}")
    print(f"Saved metadata to {feature_path}")


if __name__ == "__main__":
    main()
