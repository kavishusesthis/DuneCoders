"""Spice Yield Random Forest Model for Arrakis Pulse.

Trains a RandomForestRegressor using the generated spice extraction dataset.
The target is simulated spice yield in tonnes/day, so evaluation measures how
well the model learns the synthetic simulation formula, not real Arrakis data.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET_PATH = REPO_ROOT / "data" / "processed" / "spice_extraction_dataset.csv"
DEFAULT_MODEL_PATH = REPO_ROOT / "data" / "processed" / "spice_yield_model.joblib"
DEFAULT_METRICS_PATH = REPO_ROOT / "data" / "processed" / "spice_model_metrics.json"
DEFAULT_CONTRACT_PATH = REPO_ROOT / "data" / "processed" / "spice_input_contract.json"

TARGET_COLUMN = "spice_yield"
CATEGORICAL_FEATURES = ["zone_id"]
NUMERICAL_FEATURES = [
    "avg_elevation",
    "elevation_variance",
    "area_cells",
    "favourable_terrain_pct",
    "spice_density",
    "deposit_depth",
    "temperature",
    "wind_speed",
    "moisture",
    "sandstorm_intensity",
    "equipment_efficiency",
    "operating_hours",
]
MODEL_FEATURES = CATEGORICAL_FEATURES + NUMERICAL_FEATURES

# These columns are useful for traceability/display, but are not model inputs.
EXCLUDED_DATASET_COLUMNS = ["zone_name", "climate_date", "reference_region"]

EXPECTED_ZONE_IDS = ("E1", "E2", "E3", "E4", "E5")
MAX_MODEL_BYTES = 50 * 1024 * 1024


def _build_pipeline() -> Pipeline:
    """Create preprocessing + Random Forest regression pipeline."""
    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
            ("num", "passthrough", NUMERICAL_FEATURES),
        ]
    )
    regressor = RandomForestRegressor(
        n_estimators=200,
        max_depth=18,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=-1,
    )
    return Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("regressor", regressor),
        ]
    )


def _metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    mse = float(mean_squared_error(y_true, y_pred))
    return {
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 5),
        "mse": round(mse, 5),
        "rmse": round(math.sqrt(mse), 5),
        "r2": round(float(r2_score(y_true, y_pred)), 6),
    }


def _feature_importances(model: Pipeline) -> dict[str, float]:
    preprocessor = model.named_steps["preprocessor"]
    regressor = model.named_steps["regressor"]
    names = preprocessor.get_feature_names_out()
    values = regressor.feature_importances_
    result = {}
    for name, value in zip(names, values):
        clean_name = name.replace("cat__", "").replace("num__", "")
        result[clean_name] = round(float(value), 6)
    return dict(sorted(result.items(), key=lambda item: item[1], reverse=True))


def train_and_evaluate(
    dataset_path: Path = DEFAULT_DATASET_PATH,
    model_path: Path = DEFAULT_MODEL_PATH,
    metrics_path: Path = DEFAULT_METRICS_PATH,
    contract_path: Path = DEFAULT_CONTRACT_PATH,
) -> dict[str, Any]:
    """Train, evaluate, and save model, metrics, and input contract."""
    dataset_path = Path(dataset_path)
    model_path = Path(model_path)
    metrics_path = Path(metrics_path)
    contract_path = Path(contract_path)

    if not dataset_path.exists():
        raise FileNotFoundError(f"Dataset not found: {dataset_path}")

    df = pd.read_csv(dataset_path)
    required = MODEL_FEATURES + [TARGET_COLUMN]
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"Dataset is missing required columns: {missing}")
    if df.empty:
        raise ValueError("Dataset is empty.")
    if df[required].isnull().any().any():
        raise ValueError("Model input/target columns contain missing values.")
    if not set(df["zone_id"].unique()).issubset(set(EXPECTED_ZONE_IDS)):
        raise ValueError(f"zone_id must contain only {EXPECTED_ZONE_IDS}.")
    if not np.isfinite(df[NUMERICAL_FEATURES + [TARGET_COLUMN]].to_numpy(dtype=float)).all():
        raise ValueError("Numerical features and target must contain only finite values.")

    X = df[MODEL_FEATURES].copy()
    y = df[TARGET_COLUMN].astype(float)

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        stratify=df["zone_id"],
        random_state=42,
    )

    model = _build_pipeline()
    model.fit(X_train, y_train)
    predictions = model.predict(X_test)
    overall = _metrics(y_test.to_numpy(dtype=float), predictions)

    per_zone = {}
    test_zone_ids = X_test["zone_id"].to_numpy()
    y_test_array = y_test.to_numpy(dtype=float)
    for zone_id in EXPECTED_ZONE_IDS:
        mask = test_zone_ids == zone_id
        if mask.any():
            per_zone[zone_id] = {
                "rows": int(mask.sum()),
                **_metrics(y_test_array[mask], predictions[mask]),
            }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    contract_path.parent.mkdir(parents=True, exist_ok=True)

    joblib.dump(model, model_path, compress=3)
    model_size = model_path.stat().st_size
    if model_size >= MAX_MODEL_BYTES:
        raise RuntimeError("Saved model exceeds the 50 MB size limit.")

    metrics_payload = {
        "algorithm": "RandomForestRegressor",
        "target": TARGET_COLUMN,
        "target_unit": "tonnes/day",
        "dataset_path": str(dataset_path),
        "model_path": str(model_path),
        "model_size_bytes": int(model_size),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "model_features": MODEL_FEATURES,
        "excluded_dataset_columns": EXCLUDED_DATASET_COLUMNS,
        "split": {"test_size": 0.20, "stratified_by": "zone_id", "random_state": 42},
        "hyperparameters": {
            "n_estimators": 200,
            "max_depth": 18,
            "min_samples_leaf": 2,
            "random_state": 42,
        },
        **overall,
        "per_zone_metrics": per_zone,
        "feature_importances": _feature_importances(model),
        "data_limitation": (
            "spice_yield is generated by an illustrative synthetic formula. "
            "Metrics measure approximation of that formula, not real Arrakis accuracy."
        ),
    }
    metrics_path.write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")

    contract = {
        "contract_version": "1.0.0",
        "model_path": str(model_path),
        "target_column": TARGET_COLUMN,
        "target_unit": "tonnes/day",
        "model_features": MODEL_FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "numerical_features": NUMERICAL_FEATURES,
        "excluded_dataset_columns": EXCLUDED_DATASET_COLUMNS,
        "allowed_zone_ids": list(EXPECTED_ZONE_IDS),
        "example_payload": X.iloc[0].to_dict(),
        "data_limitation": metrics_payload["data_limitation"],
    }
    contract_path.write_text(json.dumps(contract, indent=2), encoding="utf-8")

    return {
        "model_path": str(model_path),
        "metrics_path": str(metrics_path),
        "contract_path": str(contract_path),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        **overall,
    }


def predict_spice_yield(records: list[dict[str, Any]] | pd.DataFrame,
                        model_path: Path = DEFAULT_MODEL_PATH) -> list[float]:
    """Predict tonnes/day from one or more feature rows."""
    if isinstance(records, pd.DataFrame):
        frame = records.copy()
    else:
        frame = pd.DataFrame(records)

    if frame.empty:
        return []

    missing = [feature for feature in MODEL_FEATURES if feature not in frame.columns]
    if missing:
        raise ValueError(f"Prediction input is missing required features: {missing}")

    loaded_model: Pipeline = joblib.load(model_path)
    values = loaded_model.predict(frame[MODEL_FEATURES])
    return [float(value) for value in values]


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the spice yield Random Forest model.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--model-out", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--metrics-out", type=Path, default=DEFAULT_METRICS_PATH)
    parser.add_argument("--contract-out", type=Path, default=DEFAULT_CONTRACT_PATH)
    args = parser.parse_args()

    result = train_and_evaluate(
        dataset_path=args.dataset,
        model_path=args.model_out,
        metrics_path=args.metrics_out,
        contract_path=args.contract_out,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
