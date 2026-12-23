"""Adversarial Gate 2 challenger & boundary regression probes."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from src.analytics.water_model import (
    CANONICAL_SETTLEMENT_IDS,
    DEFAULT_CONTRACT_PATH,
    DEFAULT_GRID_PATH,
    DEFAULT_MODEL_PATH,
    DYNAMIC_SCENARIO_FEATURES,
    MAX_MODEL_BYTES,
    build_feature_row,
    predict_water_demand,
)
from src.analytics.water_scenarios import (
    DEFAULT_SCENARIOS_CSV,
    run_scenario_prediction,
    select_scenario_record,
)
from src.optimization.water_optimizer import optimize_water_distribution


@pytest.mark.parametrize("reserves", [0.0, 0.01, 0.03, 1.0, 1e6, 1e12])
def test_probe3_optimizer_extreme_reserves_conservation_and_json_safety(reserves: float) -> None:
    """Extreme reserve ratios conserve water strictly and produce valid strict JSON (allow_nan=False)."""
    states = [
        {
            "settlement_id": sid,
            "predicted_demand": 10000.0 + idx * 0.01,
            "water_stock": 1000.0,
            "priority_weight": float(idx),
        }
        for idx, sid in enumerate(CANONICAL_SETTLEMENT_IDS, start=1)
    ]
    result = optimize_water_distribution(states, total_available_reserves=reserves)
    allocated_sum = sum(a["allocated_liters"] for a in result["allocations"])
    assert allocated_sum <= reserves + 1e-9
    assert result["summary"]["total_allocated_liters"] <= reserves + 1e-9
    assert result["summary"]["remaining_reserves"] >= 0.0
    json.dumps(result, allow_nan=False)


def test_probe3_optimizer_tiny_remainders_and_priority_weights() -> None:
    """Tiny fractional remainders sum safely and unequal priority weights tilt constrained allocation."""
    equal_states = [
        {"settlement_id": sid, "predicted_demand": 100.0, "water_stock": 0.0, "priority_weight": 1.0}
        for sid in ("S1", "S2", "S3")
    ]
    eq_out = optimize_water_distribution(equal_states, total_available_reserves=100.0, reserve_buffer_pct=0.0)
    eq_allocs = [a["allocated_liters"] for a in eq_out["allocations"]]
    assert sum(eq_allocs) == pytest.approx(100.0, abs=0.01)
    assert sum(eq_allocs) <= 100.0
    assert sorted(eq_allocs) == [33.33, 33.33, 33.34]

    weighted_states = [
        {"settlement_id": "S1", "predicted_demand": 100.0, "water_stock": 0.0, "priority_weight": 1.0},
        {"settlement_id": "S2", "predicted_demand": 100.0, "water_stock": 0.0, "priority_weight": 2.0},
        {"settlement_id": "S3", "predicted_demand": 100.0, "water_stock": 0.0, "priority_weight": 5.0},
    ]
    w_out = optimize_water_distribution(weighted_states, total_available_reserves=100.0, reserve_buffer_pct=0.0)
    by_id = {a["settlement_id"]: a["allocated_liters"] for a in w_out["allocations"]}
    assert by_id["S3"] > by_id["S2"] > by_id["S1"]
    assert sum(by_id.values()) <= 100.0


@pytest.mark.parametrize("bad_val", [float("nan"), float("inf"), float("-inf"), True, False])
def test_probe3_optimizer_rejects_nan_inf_bool(bad_val: object) -> None:
    """Optimizer rejects NaN, inf, -inf, and booleans in all numeric arguments and state fields."""
    base_state = [{"settlement_id": "S1", "predicted_demand": 100.0, "water_stock": 10.0, "priority_weight": 1.0}]

    with pytest.raises(ValueError):
        optimize_water_distribution(base_state, total_available_reserves=bad_val)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        optimize_water_distribution(base_state, total_available_reserves=100.0, target_buffer_days=bad_val)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        optimize_water_distribution(base_state, total_available_reserves=100.0, reserve_buffer_pct=bad_val)  # type: ignore[arg-type]

    for field in ("predicted_demand", "water_stock", "priority_weight", "population"):
        bad_state = dict(base_state[0])
        bad_state[field] = bad_val
        with pytest.raises(ValueError):
            optimize_water_distribution([bad_state], total_available_reserves=100.0)


def test_probe4_all_500_scenarios_contract_bounds_and_predictions() -> None:
    """All 500 scenario rows satisfy contract bounds, exclude target, and yield finite positive RF predictions."""
    assert DEFAULT_MODEL_PATH.exists()
    assert DEFAULT_MODEL_PATH.stat().st_size < MAX_MODEL_BYTES

    contract = json.loads(DEFAULT_CONTRACT_PATH.read_text(encoding="utf-8"))
    grid = json.loads(DEFAULT_GRID_PATH.read_text(encoding="utf-8"))
    bx, by = grid["facilities"]["BASE"]["anchor"]
    for sid in CANONICAL_SETTLEMENT_IDS:
        zone = grid["zones"][sid]
        c_entry = contract["settlements"][sid]
        assert c_entry["settlement_name"] == zone["name"]
        assert c_entry["distance_from_base"] == round(math.hypot(zone["anchor"][0] - bx, zone["anchor"][1] - by), 4)

    df = pd.read_csv(DEFAULT_SCENARIOS_CSV)
    assert len(df) == 500
    assert "water_demand" not in df.columns

    feature_rows: list[dict] = []
    for _, row in df.iterrows():
        record = row.to_dict()
        for feat in DYNAMIC_SCENARIO_FEATURES:
            lo = float(contract["features"][feat]["min"])
            hi = float(contract["features"][feat]["max"])
            assert lo <= float(record[feat]) <= hi, f"{feat}={record[feat]} outside [{lo}, {hi}]"
        feature_rows.append(build_feature_row(record["settlement_id"], record))

    predictions = predict_water_demand(feature_rows)
    assert len(predictions) == 500
    assert all(isinstance(p, float) and math.isfinite(p) and p > 0.0 for p in predictions)

    # Check exact contract min/max corner boundaries for every settlement
    min_corner = {feat: contract["features"][feat]["min"] for feat in DYNAMIC_SCENARIO_FEATURES}
    max_corner = {feat: contract["features"][feat]["max"] for feat in DYNAMIC_SCENARIO_FEATURES}
    for sid in CANONICAL_SETTLEMENT_IDS:
        p_min, p_max = predict_water_demand(
            [build_feature_row(sid, min_corner), build_feature_row(sid, max_corner)]
        )
        assert math.isfinite(p_min) and p_min > 0.0
        assert math.isfinite(p_max) and p_max > p_min


def test_probe4_run_scenario_prediction_across_all_settlements() -> None:
    """run_scenario_prediction succeeds across S1-S5, preserves strict JSON, and validates mismatches."""
    for sid in CANONICAL_SETTLEMENT_IDS:
        out = run_scenario_prediction(sid, seed=1042)
        assert out["selected_settlement_id"] == sid
        assert set(out["network_predictions"].keys()) == set(CANONICAL_SETTLEMENT_IDS)
        assert all(math.isfinite(v) and v > 0.0 for v in out["network_predictions"].values())
        assert out["optimization"]["summary"]["total_allocated_liters"] <= 250000.0 + 1e-9
        json.dumps(out, allow_nan=False)

    # Explicit scenario_id mismatch across settlements must raise ValueError
    s1_rec = select_scenario_record("S1", seed=1042)
    with pytest.raises(ValueError):
        run_scenario_prediction("S2", scenario_id=s1_rec["scenario_id"])
