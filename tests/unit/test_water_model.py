"""Unit tests for Water Demand Random Forest Model & Input Contract (ST4)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from src.analytics.water_model import (
    CANONICAL_SETTLEMENT_IDS,
    DEFAULT_CONTRACT_PATH,
    DEFAULT_DATASET_PATH,
    DEFAULT_GRID_PATH,
    DEFAULT_METRICS_PATH,
    DEFAULT_MODEL_PATH,
    DYNAMIC_SCENARIO_FEATURES,
    MAX_MODEL_BYTES,
    MODEL_FEATURES,
    STATIC_GRID_FEATURES,
    TARGET_COLUMN,
    build_feature_row,
    predict_water_demand,
    train_and_evaluate,
)

EXPECTED_HERO_STATIC = {
    "S1": (0.535, 0.8, round(math.hypot(44 - 21, 39 - 23), 4)),
    "S2": (0.512, 0.806, round(math.hypot(6 - 21, 42 - 23), 4)),
    "S3": (0.502, 0.708, round(math.hypot(5 - 21, 7 - 23), 4)),
    "S4": (0.502, 0.808, round(math.hypot(41 - 21, 4 - 23), 4)),
    "S5": (0.517, 0.748, round(math.hypot(8 - 21, 28 - 23), 4)),
}

SAMPLE_SCENARIO_INPUTS = {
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


def test_feature_constants_match_contract() -> None:
    assert len(DYNAMIC_SCENARIO_FEATURES) == 10
    assert DYNAMIC_SCENARIO_FEATURES == [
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
    assert STATIC_GRID_FEATURES == [
        "avg_elevation",
        "favourable_terrain_pct",
        "distance_from_base",
    ]
    assert MODEL_FEATURES == ["settlement_id"] + STATIC_GRID_FEATURES + DYNAMIC_SCENARIO_FEATURES
    assert len(MODEL_FEATURES) == 14
    for excluded in ("settlement_name", "grid_x", "grid_y", TARGET_COLUMN):
        assert excluded not in MODEL_FEATURES


def test_committed_model_artifact_size_and_metrics() -> None:
    assert DEFAULT_MODEL_PATH.exists(), "water_demand_rf.joblib must exist"
    assert DEFAULT_METRICS_PATH.exists(), "water_model_metrics.json must exist"
    assert DEFAULT_CONTRACT_PATH.exists(), "water_input_contract.json must exist"

    size_bytes = DEFAULT_MODEL_PATH.stat().st_size
    assert 0 < size_bytes < MAX_MODEL_BYTES, f"Model artifact size {size_bytes} exceeds 50 MB"

    metrics = json.loads(DEFAULT_METRICS_PATH.read_text(encoding="utf-8"))
    assert metrics["train_rows"] == 8000
    assert metrics["test_rows"] == 2000
    assert metrics["model_features"] == MODEL_FEATURES
    assert metrics["r2"] >= 0.90
    assert metrics["mae"] < 0.06 * metrics["test_mean_water_demand"]
    assert metrics["mse"] > 0.0
    assert metrics["rmse"] == pytest.approx(math.sqrt(metrics["mse"]), rel=1e-4)

    assert set(metrics["per_settlement_metrics"].keys()) == set(CANONICAL_SETTLEMENT_IDS)
    for sid in CANONICAL_SETTLEMENT_IDS:
        sid_metrics = metrics["per_settlement_metrics"][sid]
        assert sid_metrics["rows"] == 400
        assert sid_metrics["r2"] >= 0.90

    assert len(metrics["feature_importances"]) > 0
    assert sum(metrics["feature_importances"].values()) == pytest.approx(1.0, abs=1e-3)


def test_input_contract_schema_and_example_payload() -> None:
    contract = json.loads(DEFAULT_CONTRACT_PATH.read_text(encoding="utf-8"))
    assert contract["model_path"] == str(DEFAULT_MODEL_PATH)
    assert contract["target_column"] == "water_demand"
    assert contract["categorical_features"] == ["settlement_id"]
    assert contract["static_grid_features"] == STATIC_GRID_FEATURES
    assert contract["dynamic_scenario_features"] == DYNAMIC_SCENARIO_FEATURES
    assert contract["model_features"] == MODEL_FEATURES

    features = contract["features"]
    assert set(features.keys()) == set(MODEL_FEATURES)
    for feat in STATIC_GRID_FEATURES + DYNAMIC_SCENARIO_FEATURES:
        meta = features[feat]
        assert "unit" in meta and isinstance(meta["unit"], str) and meta["unit"]
        assert "min" in meta and "max" in meta
        assert meta["min"] < meta["max"]

    payload = contract["example_payload"]
    assert set(payload.keys()) == set(MODEL_FEATURES)
    preds = predict_water_demand([payload])
    assert len(preds) == 1
    assert isinstance(preds[0], float)
    assert preds[0] > 0.0


def test_build_feature_row_merges_static_grid_features() -> None:
    for sid, (elev, fav_pct, dist) in EXPECTED_HERO_STATIC.items():
        row = build_feature_row(sid, SAMPLE_SCENARIO_INPUTS, grid_path=DEFAULT_GRID_PATH)
        assert list(row.keys()) == MODEL_FEATURES
        assert row["settlement_id"] == sid
        assert row["avg_elevation"] == pytest.approx(elev)
        assert row["favourable_terrain_pct"] == pytest.approx(fav_pct)
        assert row["distance_from_base"] == pytest.approx(dist)
        for key, val in SAMPLE_SCENARIO_INPUTS.items():
            assert row[key] == val


def test_build_feature_row_validation_errors() -> None:
    with pytest.raises(ValueError, match="Invalid settlement_id"):
        build_feature_row("S99", SAMPLE_SCENARIO_INPUTS)

    with pytest.raises(ValueError, match="scenario_inputs must be a dictionary"):
        build_feature_row("S1", ["not", "a", "dict"])  # type: ignore[arg-type]

    incomplete = dict(SAMPLE_SCENARIO_INPUTS)
    incomplete.pop("moisture")
    with pytest.raises(ValueError, match="Missing required dynamic scenario features"):
        build_feature_row("S1", incomplete)

    for bad_value in (float("nan"), float("inf"), float("-inf"), True, "42.0", None):
        bad_inputs = dict(SAMPLE_SCENARIO_INPUTS)
        bad_inputs["temperature"] = bad_value
        with pytest.raises(ValueError, match="finite number"):
            build_feature_row("S1", bad_inputs)


def test_predict_water_demand_empty_and_native_floats() -> None:
    assert predict_water_demand([]) == []
    assert predict_water_demand(pd.DataFrame(columns=MODEL_FEATURES)) == []

    rows = [build_feature_row(sid, SAMPLE_SCENARIO_INPUTS) for sid in CANONICAL_SETTLEMENT_IDS]
    preds_list = predict_water_demand(rows)
    assert isinstance(preds_list, list)
    assert len(preds_list) == 5
    assert all(type(val) is float for val in preds_list)
    assert all(val > 0.0 for val in preds_list)

    # Extra columns from dataset (settlement_name, grid_x, grid_y, water_demand) must be ignored cleanly.
    df_with_extras = pd.read_csv(DEFAULT_DATASET_PATH).head(4)
    preds_df = predict_water_demand(df_with_extras)
    assert isinstance(preds_df, list)
    assert len(preds_df) == 4
    assert all(type(val) is float for val in preds_df)

    with pytest.raises(ValueError, match="missing required MODEL_FEATURES"):
        predict_water_demand([{"settlement_id": "S1", "temperature": 35.0}])


def test_train_and_evaluate_writes_artifacts_to_tmp(tmp_path: Path) -> None:
    model_out = tmp_path / "water_demand_rf.joblib"
    metrics_out = tmp_path / "water_model_metrics.json"
    contract_out = tmp_path / "water_input_contract.json"

    summary = train_and_evaluate(
        dataset_path=DEFAULT_DATASET_PATH,
        model_out=model_out,
        metrics_out=metrics_out,
        contract_out=contract_out,
        grid_path=DEFAULT_GRID_PATH,
    )

    assert model_out.exists()
    assert metrics_out.exists()
    assert contract_out.exists()
    assert summary["train_rows"] == 8000
    assert summary["test_rows"] == 2000
    assert summary["r2"] >= 0.90
    assert summary["mae_pct_of_mean"] < 6.0
    assert summary["model_size_bytes"] < MAX_MODEL_BYTES

    row = build_feature_row("S3", SAMPLE_SCENARIO_INPUTS)
    preds = predict_water_demand([row], model_path=model_out)
    assert len(preds) == 1
    assert type(preds[0]) is float
    assert preds[0] > 0.0
