"""Water Demand Random Forest Model & FastAPI Input Contract (ST4).

Trains and evaluates a reproducible scikit-learn Pipeline (OneHotEncoder +
RandomForestRegressor) on the 10,000-row water management dataset (ST3),
exports the serialized model (< 50 MB), evaluation metrics JSON, and the
machine-readable input contract JSON for Pranav's FastAPI backend, and
provides feature-row assembly and prediction helpers.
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
DEFAULT_DATASET_PATH = REPO_ROOT / "data" / "processed" / "water_management_dataset.csv"
DEFAULT_GRID_PATH = REPO_ROOT / "data" / "raw" / "hero_grid.json"
DEFAULT_MODEL_PATH = REPO_ROOT / "data" / "processed" / "water_demand_rf.joblib"
DEFAULT_METRICS_PATH = REPO_ROOT / "data" / "processed" / "water_model_metrics.json"
DEFAULT_CONTRACT_PATH = REPO_ROOT / "data" / "processed" / "water_input_contract.json"

MAX_MODEL_BYTES = 50 * 1024 * 1024
CANONICAL_SETTLEMENT_IDS: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S5")
TARGET_COLUMN = "water_demand"

CATEGORICAL_FEATURES: list[str] = ["settlement_id"]
STATIC_GRID_FEATURES: list[str] = [
    "avg_elevation",
    "favourable_terrain_pct",
    "distance_from_base",
]
DYNAMIC_SCENARIO_FEATURES: list[str] = [
    "temperature",
    "wind_speed",
    "moisture",
    "solar_irradiance",
    "sandstorm_intensity",
    "population",
    "water_stock",
    "daily_consumption",
    "recycling_efficiency",
    "infrastructure_health",
]
MODEL_FEATURES: list[str] = CATEGORICAL_FEATURES + STATIC_GRID_FEATURES + DYNAMIC_SCENARIO_FEATURES
EXCLUDED_DATASET_COLUMNS: list[str] = ["settlement_name", "grid_x", "grid_y"]

FEATURE_METADATA: dict[str, dict[str, Any]] = {
    "settlement_id": {
        "type": "string",
        "unit": "categorical_id",
        "allowed_values": list(CANONICAL_SETTLEMENT_IDS),
        "description": "Canonical settlement identifier defined in hero_grid.json.",
    },
    "avg_elevation": {
        "type": "float",
        "unit": "normalized_elevation",
        "min": 0.0,
        "max": 1.0,
        "source": "hero_grid.json",
        "description": "Mean normalized terrain elevation of the settlement zone.",
    },
    "favourable_terrain_pct": {
        "type": "float",
        "unit": "ratio",
        "min": 0.70,
        "max": 1.0,
        "source": "hero_grid.json",
        "description": "Fraction of settlement cells with favourable terrain.",
    },
    "distance_from_base": {
        "type": "float",
        "unit": "grid_cells",
        "min": 0.0,
        "max": 71.0,
        "source": "hero_grid.json",
        "description": "Euclidean grid distance from Arrakeen Command BASE anchor.",
    },
    "temperature": {
        "type": "float",
        "unit": "°C",
        "min": 18.0,
        "max": 54.0,
        "source": "scenario_input",
        "description": "Ambient surface air temperature in hyper-arid desert range.",
    },
    "wind_speed": {
        "type": "float",
        "unit": "km/h",
        "min": 2.0,
        "max": 75.0,
        "source": "scenario_input",
        "description": "Surface desert wind speed.",
    },
    "moisture": {
        "type": "float",
        "unit": "ratio",
        "min": 0.05,
        "max": 0.45,
        "source": "scenario_input",
        "description": "Relative atmospheric/soil moisture index (0-1).",
    },
    "solar_irradiance": {
        "type": "float",
        "unit": "W/m²",
        "min": 150.0,
        "max": 1050.0,
        "source": "scenario_input",
        "description": "Surface solar irradiance.",
    },
    "sandstorm_intensity": {
        "type": "float",
        "unit": "index",
        "min": 0.0,
        "max": 1.0,
        "source": "scenario_input",
        "description": "Normalized sandstorm severity index (0-1).",
    },
    "population": {
        "type": "integer",
        "unit": "people",
        "min": 350,
        "max": 2500,
        "source": "scenario_input",
        "description": "Active settlement population.",
    },
    "water_stock": {
        "type": "float",
        "unit": "Liters",
        "min": 5000.0,
        "max": 250000.0,
        "source": "scenario_input",
        "description": "Current stored reservoir water volume.",
    },
    "daily_consumption": {
        "type": "float",
        "unit": "Liters/day",
        "min": 7000.0,
        "max": 220000.0,
        "source": "scenario_input",
        "description": "Baseline daily civic water consumption (WHO scale).",
    },
    "recycling_efficiency": {
        "type": "float",
        "unit": "ratio",
        "min": 0.55,
        "max": 0.95,
        "source": "scenario_input",
        "description": "Stillsuit and atmospheric vapor recovery efficiency (0-1).",
    },
    "infrastructure_health": {
        "type": "float",
        "unit": "ratio",
        "min": 0.50,
        "max": 1.00,
        "source": "scenario_input",
        "description": "Cistern and pipeline structural integrity index (0-1).",
    },
}


def _is_finite_number(value: Any) -> bool:
    """Return True if value is a finite int/float (excluding bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def _load_static_grid_lookup(grid_path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load canonical S1-S5 static grid features and BASE distance from hero_grid.json."""
    resolved_grid = Path(grid_path) if grid_path is not None else DEFAULT_GRID_PATH
    if not resolved_grid.exists():
        raise FileNotFoundError(f"Grid file not found: {resolved_grid}")

    with resolved_grid.open("r", encoding="utf-8") as fh:
        grid_data = json.load(fh)

    facilities = grid_data.get("facilities", {})
    if "BASE" not in facilities or "anchor" not in facilities["BASE"]:
        raise ValueError("Missing 'BASE' facility anchor in hero_grid.json")
    bx, by = int(facilities["BASE"]["anchor"][0]), int(facilities["BASE"]["anchor"][1])

    zones = grid_data.get("zones", {})
    lookup: dict[str, dict[str, Any]] = {}
    for sid in CANONICAL_SETTLEMENT_IDS:
        if sid not in zones:
            raise ValueError(f"Missing settlement '{sid}' in hero_grid.json")
        zone = zones[sid]
        ax, ay = int(zone["anchor"][0]), int(zone["anchor"][1])
        lookup[sid] = {
            "settlement_id": sid,
            "settlement_name": str(zone["name"]),
            "grid_x": ax,
            "grid_y": ay,
            "avg_elevation": round(float(zone["avg_elevation"]), 4),
            "favourable_terrain_pct": round(float(zone["favourable_terrain_pct"]), 4),
            "distance_from_base": round(math.hypot(ax - bx, ay - by), 4),
        }
    return lookup


def build_feature_row(
    settlement_id: str,
    scenario_inputs: dict[str, Any],
    grid_path: Path | None = None,
) -> dict[str, Any]:
    """Validate scenario inputs and merge static grid features into a 14-feature model row."""
    if not isinstance(settlement_id, str) or settlement_id not in CANONICAL_SETTLEMENT_IDS:
        raise ValueError(
            f"Invalid settlement_id '{settlement_id}'. Expected one of {CANONICAL_SETTLEMENT_IDS}."
        )
    if not isinstance(scenario_inputs, dict):
        raise ValueError("scenario_inputs must be a dictionary.")

    missing = [feat for feat in DYNAMIC_SCENARIO_FEATURES if feat not in scenario_inputs]
    if missing:
        raise ValueError(f"Missing required dynamic scenario features: {missing}")

    validated_dynamic: dict[str, int | float] = {}
    for feat in DYNAMIC_SCENARIO_FEATURES:
        raw_val = scenario_inputs[feat]
        if not _is_finite_number(raw_val):
            raise ValueError(
                f"Feature '{feat}' must be a finite number, got {raw_val!r}."
            )
        if feat == "population" and isinstance(raw_val, int):
            validated_dynamic[feat] = int(raw_val)
        else:
            validated_dynamic[feat] = float(raw_val)

    grid_lookup = _load_static_grid_lookup(grid_path)
    static_entry = grid_lookup[settlement_id]

    row: dict[str, Any] = {"settlement_id": settlement_id}
    for feat in STATIC_GRID_FEATURES:
        row[feat] = static_entry[feat]
    for feat in DYNAMIC_SCENARIO_FEATURES:
        row[feat] = validated_dynamic[feat]
    return row


def _build_pipeline() -> Pipeline:
    """Construct the preprocessing + RandomForestRegressor pipeline."""
    preprocessor = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
            ("num", "passthrough", STATIC_GRID_FEATURES + DYNAMIC_SCENARIO_FEATURES),
        ]
    )
    regressor = RandomForestRegressor(
        n_estimators=150,
        max_depth=16,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=-1,
    )
    return Pipeline(
        steps=[
            ("preprocessor", preprocessor),
            ("regressor", regressor),
        ]
    )


def _compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, float]:
    """Compute MAE, MSE, RMSE, and R² as native Python floats."""
    mae = float(mean_absolute_error(y_true, y_pred))
    mse = float(mean_squared_error(y_true, y_pred))
    rmse = float(math.sqrt(mse))
    r2 = float(r2_score(y_true, y_pred))
    return {
        "mae": round(mae, 4),
        "mse": round(mse, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 6),
    }


def _extract_feature_importances(pipeline: Pipeline) -> tuple[dict[str, float], dict[str, float]]:
    """Extract transformed feature importances and aggregated per-MODEL_FEATURE importances."""
    preprocessor = pipeline.named_steps["preprocessor"]
    regressor = pipeline.named_steps["regressor"]
    raw_names = list(preprocessor.get_feature_names_out())
    importances = regressor.feature_importances_

    detailed: dict[str, float] = {}
    aggregated: dict[str, float] = {feat: 0.0 for feat in MODEL_FEATURES}

    for raw_name, imp in zip(raw_names, importances):
        clean_name = raw_name.removeprefix("cat__").removeprefix("num__")
        imp_val = float(imp)
        detailed[clean_name] = round(imp_val, 6)
        if raw_name.startswith("cat__settlement_id"):
            aggregated["settlement_id"] += imp_val
        elif clean_name in aggregated:
            aggregated[clean_name] += imp_val

    detailed_sorted = dict(sorted(detailed.items(), key=lambda kv: kv[1], reverse=True))
    aggregated_sorted = {
        k: round(v, 6)
        for k, v in sorted(aggregated.items(), key=lambda kv: kv[1], reverse=True)
    }
    return detailed_sorted, aggregated_sorted


def _build_input_contract(
    model_path: Path,
    grid_lookup: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Build the machine-readable FastAPI input contract JSON."""
    example_scenario_inputs = {
        "temperature": 39.5,
        "wind_speed": 22.0,
        "moisture": 0.21,
        "solar_irradiance": 710.0,
        "sandstorm_intensity": 0.25,
        "population": 1450,
        "water_stock": 120000.0,
        "daily_consumption": 95000.0,
        "recycling_efficiency": 0.78,
        "infrastructure_health": 0.84,
    }
    s1 = grid_lookup["S1"]
    example_full_payload = {
        "settlement_id": "S1",
        "avg_elevation": s1["avg_elevation"],
        "favourable_terrain_pct": s1["favourable_terrain_pct"],
        "distance_from_base": s1["distance_from_base"],
        **example_scenario_inputs,
    }

    return {
        "contract_version": "1.0.0",
        "model_path": str(model_path),
        "target_column": TARGET_COLUMN,
        "target_unit": "Liters/day",
        "model_features": MODEL_FEATURES,
        "categorical_features": CATEGORICAL_FEATURES,
        "static_grid_features": STATIC_GRID_FEATURES,
        "dynamic_scenario_features": DYNAMIC_SCENARIO_FEATURES,
        "excluded_dataset_columns": EXCLUDED_DATASET_COLUMNS,
        "features": FEATURE_METADATA,
        "settlements": {
            sid: {
                "settlement_name": info["settlement_name"],
                "grid_x": info["grid_x"],
                "grid_y": info["grid_y"],
                "avg_elevation": info["avg_elevation"],
                "favourable_terrain_pct": info["favourable_terrain_pct"],
                "distance_from_base": info["distance_from_base"],
            }
            for sid, info in grid_lookup.items()
        },
        "example_payload": example_full_payload,
        "example_scenario_request": {
            "settlement_id": "S1",
            **example_scenario_inputs,
        },
    }


def train_and_evaluate(
    dataset_path: Path | None = None,
    model_out: Path | None = None,
    metrics_out: Path | None = None,
    contract_out: Path | None = None,
    grid_path: Path | None = None,
) -> dict[str, Any]:
    """Train the Random Forest water demand model, evaluate on stratified holdout, and save artifacts."""
    resolved_dataset = Path(dataset_path) if dataset_path is not None else DEFAULT_DATASET_PATH
    resolved_model = Path(model_out) if model_out is not None else DEFAULT_MODEL_PATH
    resolved_metrics = Path(metrics_out) if metrics_out is not None else DEFAULT_METRICS_PATH
    resolved_contract = Path(contract_out) if contract_out is not None else DEFAULT_CONTRACT_PATH

    if not resolved_dataset.exists():
        raise FileNotFoundError(f"Dataset file not found: {resolved_dataset}")

    df = pd.read_csv(resolved_dataset)
    required_cols = MODEL_FEATURES + [TARGET_COLUMN]
    missing_cols = [col for col in required_cols if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Dataset missing required columns: {missing_cols}")
    if len(df) == 0:
        raise ValueError("Dataset is empty.")

    X = df[MODEL_FEATURES]
    y = df[TARGET_COLUMN].astype(float)

    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.20,
        stratify=df["settlement_id"],
        random_state=42,
    )

    pipeline = _build_pipeline()
    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    y_test_arr = y_test.to_numpy(dtype=float)
    overall = _compute_regression_metrics(y_test_arr, y_pred)

    test_mean = float(np.mean(y_test_arr))
    mae_ratio = float(overall["mae"] / test_mean) if test_mean > 0 else 0.0

    if overall["r2"] < 0.90:
        raise RuntimeError(f"Model R² {overall['r2']} is below required threshold 0.90")
    if mae_ratio >= 0.06:
        raise RuntimeError(
            f"Model MAE ratio {mae_ratio:.4f} is not below required 0.06 of test mean {test_mean:.2f}"
        )

    per_settlement_metrics: dict[str, dict[str, Any]] = {}
    test_sids = X_test["settlement_id"].to_numpy()
    for sid in CANONICAL_SETTLEMENT_IDS:
        mask = test_sids == sid
        if not np.any(mask):
            continue
        sid_true = y_test_arr[mask]
        sid_pred = y_pred[mask]
        sid_metrics = _compute_regression_metrics(sid_true, sid_pred)
        per_settlement_metrics[sid] = {
            "rows": int(np.sum(mask)),
            "mean_actual": round(float(np.mean(sid_true)), 2),
            "mean_predicted": round(float(np.mean(sid_pred)), 2),
            **sid_metrics,
        }

    detailed_importances, aggregated_importances = _extract_feature_importances(pipeline)

    resolved_model.parent.mkdir(parents=True, exist_ok=True)
    resolved_metrics.parent.mkdir(parents=True, exist_ok=True)
    resolved_contract.parent.mkdir(parents=True, exist_ok=True)

    joblib.dump(pipeline, resolved_model, compress=3)
    model_size_bytes = resolved_model.stat().st_size
    if model_size_bytes >= MAX_MODEL_BYTES:
        raise RuntimeError(
            f"Saved model size {model_size_bytes} bytes exceeds 50 MB limit ({MAX_MODEL_BYTES} bytes)."
        )

    metrics_payload: dict[str, Any] = {
        "model_path": str(resolved_model),
        "dataset_path": str(resolved_dataset),
        "model_size_bytes": int(model_size_bytes),
        "model_size_mb": round(model_size_bytes / (1024 * 1024), 4),
        "algorithm": "RandomForestRegressor",
        "hyperparameters": {
            "n_estimators": 150,
            "max_depth": 16,
            "min_samples_leaf": 3,
            "random_state": 42,
        },
        "split": {
            "test_size": 0.20,
            "stratified_by": "settlement_id",
            "random_state": 42,
        },
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "model_features": MODEL_FEATURES,
        "excluded_dataset_columns": EXCLUDED_DATASET_COLUMNS,
        "mae": overall["mae"],
        "mse": overall["mse"],
        "rmse": overall["rmse"],
        "r2": overall["r2"],
        "test_mean_water_demand": round(test_mean, 4),
        "mae_pct_of_mean": round(mae_ratio * 100.0, 4),
        "per_settlement_metrics": per_settlement_metrics,
        "feature_importances": detailed_importances,
        "aggregated_feature_importances": aggregated_importances,
    }

    with resolved_metrics.open("w", encoding="utf-8") as fh:
        json.dump(metrics_payload, fh, indent=2)

    grid_lookup = _load_static_grid_lookup(grid_path)
    contract_payload = _build_input_contract(resolved_model, grid_lookup)
    with resolved_contract.open("w", encoding="utf-8") as fh:
        json.dump(contract_payload, fh, indent=2)

    return {
        "model_path": str(resolved_model),
        "metrics_path": str(resolved_metrics),
        "contract_path": str(resolved_contract),
        "model_size_bytes": int(model_size_bytes),
        "train_rows": int(len(X_train)),
        "test_rows": int(len(X_test)),
        "mae": overall["mae"],
        "mse": overall["mse"],
        "rmse": overall["rmse"],
        "r2": overall["r2"],
        "mae_pct_of_mean": round(mae_ratio * 100.0, 4),
    }


def predict_water_demand(
    records: list[dict[str, Any]] | pd.DataFrame,
    model_path: Path | None = None,
) -> list[float]:
    """Predict daily water demand (liters/day) for one or more 14-feature records."""
    if isinstance(records, pd.DataFrame):
        if records.empty:
            return []
        df = records.copy()
    elif isinstance(records, list):
        if len(records) == 0:
            return []
        df = pd.DataFrame(records)
    else:
        raise TypeError("records must be a list of dicts or a pandas DataFrame.")

    missing_cols = [col for col in MODEL_FEATURES if col not in df.columns]
    if missing_cols:
        raise ValueError(f"Input records missing required MODEL_FEATURES: {missing_cols}")

    resolved_model = Path(model_path) if model_path is not None else DEFAULT_MODEL_PATH
    if not resolved_model.exists():
        raise FileNotFoundError(f"Trained model file not found: {resolved_model}")

    pipeline = joblib.load(resolved_model)
    X = df[MODEL_FEATURES]
    predictions = pipeline.predict(X)
    return [float(val) for val in predictions]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and evaluate the Water Demand Random Forest model (ST4)."
    )
    parser.add_argument("--dataset", type=Path, default=None, help="Path to water_management_dataset.csv")
    parser.add_argument("--model-out", type=Path, default=None, help="Output path for water_demand_rf.joblib")
    parser.add_argument("--metrics-out", type=Path, default=None, help="Output path for water_model_metrics.json")
    parser.add_argument("--contract-out", type=Path, default=None, help="Output path for water_input_contract.json")
    parser.add_argument("--grid-path", type=Path, default=None, help="Path to hero_grid.json")
    args = parser.parse_args()

    result = train_and_evaluate(
        dataset_path=args.dataset,
        model_out=args.model_out,
        metrics_out=args.metrics_out,
        contract_out=args.contract_out,
        grid_path=args.grid_path,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
