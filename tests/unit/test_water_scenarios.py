"""Unit and end-to-end tests for Water Simulation Scenarios & Predictor (ST6)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from src.analytics import water_scenarios
from src.analytics.water_model import (
    CANONICAL_SETTLEMENT_IDS,
    DYNAMIC_SCENARIO_FEATURES,
    build_feature_row,
    predict_water_demand,
)
from src.analytics.water_scenarios import (
    DEFAULT_CONTRACT_PATH,
    DEFAULT_SCENARIOS_CSV,
    SCENARIO_COLUMNS,
    SCENARIO_LABELS,
    generate_water_scenarios,
    run_scenario_prediction,
    save_water_scenarios,
    select_scenario_record,
)
from src.optimization.water_optimizer import optimize_water_distribution

EXPECTED_RESULT_KEYS = {
    "selected_settlement_id",
    "selected_scenario",
    "settlement_metadata",
    "predicted_water_demand",
    "network_predictions",
    "optimization",
    "selected_allocation",
}


def test_reuses_st4_and_st5_imports() -> None:
    """Ensure ST6 imports ST4 and ST5 functions rather than duplicating them."""
    assert water_scenarios.DYNAMIC_SCENARIO_FEATURES is DYNAMIC_SCENARIO_FEATURES
    assert water_scenarios.build_feature_row is build_feature_row
    assert water_scenarios.predict_water_demand is predict_water_demand
    assert water_scenarios.optimize_water_distribution is optimize_water_distribution


def test_generated_scenarios_schema_counts_and_no_target() -> None:
    """Verify 500 rows (100 per S1-S5), exact 13 columns, and NO water_demand column."""
    df = generate_water_scenarios(rows_per_settlement=100, seed=1042)

    assert len(df) == 500
    assert list(df.columns) == SCENARIO_COLUMNS
    assert len(df.columns) == 13
    assert "water_demand" not in df.columns
    assert not df.isna().any().any()
    assert df["scenario_id"].is_unique
    assert df["scenario_id"].iloc[0] == "W001"
    assert df["scenario_id"].iloc[-1] == "W500"

    counts = df["settlement_id"].value_counts().to_dict()
    assert counts == {sid: 100 for sid in CANONICAL_SETTLEMENT_IDS}
    assert set(df["scenario_label"].unique()) == set(SCENARIO_LABELS)


def test_saved_scenarios_csv_matches_contract_bounds() -> None:
    """Verify persisted water_simulation_scenarios.csv obeys water_input_contract.json bounds."""
    assert DEFAULT_SCENARIOS_CSV.exists()
    df = pd.read_csv(DEFAULT_SCENARIOS_CSV)

    assert len(df) == 500
    assert list(df.columns) == SCENARIO_COLUMNS
    assert "water_demand" not in df.columns
    assert not df.isna().any().any()
    assert df["settlement_id"].value_counts().to_dict() == {sid: 100 for sid in CANONICAL_SETTLEMENT_IDS}

    contract = json.loads(DEFAULT_CONTRACT_PATH.read_text(encoding="utf-8"))
    for feat in DYNAMIC_SCENARIO_FEATURES:
        low = float(contract["features"][feat]["min"])
        high = float(contract["features"][feat]["max"])
        assert float(df[feat].min()) >= low
        assert float(df[feat].max()) <= high


def test_save_water_scenarios_deterministic_to_tmp(tmp_path: Path) -> None:
    """Verify deterministic generation when saving to a custom path."""
    out_a = tmp_path / "scenarios_a.csv"
    out_b = tmp_path / "scenarios_b.csv"
    save_water_scenarios(output_csv=out_a, rows_per_settlement=100, seed=1042)
    save_water_scenarios(output_csv=out_b, rows_per_settlement=100, seed=1042)

    df_a = pd.read_csv(out_a)
    df_b = pd.read_csv(out_b)
    pd.testing.assert_frame_equal(df_a, df_b)


def test_select_scenario_record_validation_and_determinism() -> None:
    """Verify settlement/scenario validation, mismatch error, and deterministic seed."""
    rec1 = select_scenario_record("S1", seed=1042)
    rec2 = select_scenario_record("S1", seed=1042)
    assert rec1 == rec2
    assert rec1["settlement_id"] == "S1"
    assert "water_demand" not in rec1

    # Seed=0 must still be deterministic
    rec_zero_a = select_scenario_record("S3", seed=0)
    rec_zero_b = select_scenario_record("S3", seed=0)
    assert rec_zero_a == rec_zero_b

    # Explicit valid scenario_id for S2 (W101..W200 belong to S2)
    s2_rec = select_scenario_record("S2", scenario_id="W105")
    assert s2_rec["scenario_id"] == "W105"
    assert s2_rec["settlement_id"] == "S2"

    # Mismatch: W001 belongs to S1, not S2
    with pytest.raises(ValueError, match="belongs to settlement"):
        select_scenario_record("S2", scenario_id="W001")

    # Non-existent scenario_id
    with pytest.raises(ValueError, match="not found"):
        select_scenario_record("S1", scenario_id="W999")

    # Invalid settlement_id
    with pytest.raises(ValueError, match="Invalid settlement_id"):
        select_scenario_record("S9", seed=1042)


def test_run_scenario_prediction_end_to_end() -> None:
    """Verify 7-key output, all 5 settlements predicted, and optimizer invariants."""
    res_a = run_scenario_prediction("S4", total_available_reserves=250000.0, seed=1042)
    res_b = run_scenario_prediction("S4", total_available_reserves=250000.0, seed=1042)
    assert res_a == res_b

    assert set(res_a.keys()) == EXPECTED_RESULT_KEYS
    assert res_a["selected_settlement_id"] == "S4"
    assert res_a["selected_scenario"]["settlement_id"] == "S4"
    assert res_a["settlement_metadata"]["settlement_id"] == "S4"
    assert res_a["settlement_metadata"]["settlement_name"] == "The Funeral Plain"

    net_preds = res_a["network_predictions"]
    assert set(net_preds.keys()) == set(CANONICAL_SETTLEMENT_IDS)
    for sid, val in net_preds.items():
        assert isinstance(val, float)
        assert math.isfinite(val) and val > 0.0
    assert res_a["predicted_water_demand"] == net_preds["S4"]

    opt = res_a["optimization"]
    summary = opt["summary"]
    allocations = opt["allocations"]
    assert len(allocations) == 5
    assert {a["settlement_id"] for a in allocations} == set(CANONICAL_SETTLEMENT_IDS)
    assert summary["total_allocated_liters"] <= 250000.0 + 1e-6
    assert math.isfinite(summary["remaining_reserves"]) and summary["remaining_reserves"] >= 0.0
    assert res_a["selected_allocation"]["settlement_id"] == "S4"

    # Explicit scenario_id belonging to S1
    res_explicit = run_scenario_prediction(
        "S1",
        scenario_id="W010",
        total_available_reserves=120000.0,
        seed=77,
    )
    assert res_explicit["selected_scenario"]["scenario_id"] == "W010"
    assert res_explicit["optimization"]["summary"]["total_allocated_liters"] <= 120000.0 + 1e-6
