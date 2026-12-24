"""Unit tests for the water distribution optimizer (src.optimization.water_optimizer)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from src.optimization.water_optimizer import optimize_water_distribution

EXPECTED_SUMMARY_KEYS = {
    "total_available_reserves",
    "protected_reserve",
    "distributable_pool",
    "total_allocated_liters",
    "remaining_reserves",
    "total_predicted_demand",
    "total_immediate_deficit",
    "unmet_immediate_deficit",
    "overall_status",
}

EXPECTED_ALLOCATION_KEYS = {
    "settlement_id",
    "settlement_name",
    "predicted_demand",
    "water_stock",
    "immediate_deficit",
    "buffer_need",
    "allocated_liters",
    "post_allocation_stock",
    "days_remaining",
    "post_allocation_days_remaining",
    "status",
    "priority_rank",
    "recommendation_text",
}


def _assert_json_safe(obj: object) -> None:
    """Assert serialized payload contains no NaN/Infinity and is valid JSON."""
    dumped = json.dumps(obj, allow_nan=False)
    assert isinstance(dumped, str)


def test_exact_schema_keys_and_hero_grid_names() -> None:
    states = [
        {"settlement_id": "S1", "predicted_demand": 50000.0, "water_stock": 20000.0},
        {"settlement_id": "S2", "predicted_demand": 40000.0, "water_stock": 40000.0},
        {"settlement_id": "S3", "predicted_demand": 30000.0, "water_stock": 65000.0},
        {"settlement_id": "S4", "predicted_demand": 25000.0, "water_stock": 10000.0},
        {"settlement_id": "S5", "predicted_demand": 35000.0, "water_stock": 30000.0},
    ]
    result = optimize_water_distribution(states, total_available_reserves=300000.0)
    _assert_json_safe(result)

    assert set(result.keys()) == {"summary", "allocations", "recommendations"}
    assert set(result["summary"].keys()) == EXPECTED_SUMMARY_KEYS
    assert isinstance(result["recommendations"], list)
    assert len(result["recommendations"]) >= 1
    assert all(isinstance(r, str) and r for r in result["recommendations"])

    allocs = result["allocations"]
    assert len(allocs) == 5
    ranks = [a["priority_rank"] for a in allocs]
    assert ranks == [1, 2, 3, 4, 5]

    expected_names = {
        "S1": "Habbanya Erg",
        "S2": "The Great Flat",
        "S3": "The Minor Erg",
        "S4": "The Funeral Plain",
        "S5": "Imperial Basin",
    }
    for item in allocs:
        assert set(item.keys()) == EXPECTED_ALLOCATION_KEYS
        assert item["settlement_name"] == expected_names[item["settlement_id"]]
        assert item["status"] in {"critical", "warning", "stable"}
        assert math.isfinite(item["days_remaining"])
        assert math.isfinite(item["post_allocation_days_remaining"])


def test_conservation_and_protected_reserve_in_optimal_case() -> None:
    states = [
        {"settlement_id": "S1", "predicted_demand": 20000.0, "water_stock": 15000.0},
        {"settlement_id": "S2", "predicted_demand": 20000.0, "water_stock": 18000.0},
        {"settlement_id": "S3", "predicted_demand": 20000.0, "water_stock": 20000.0},
        {"settlement_id": "S4", "predicted_demand": 20000.0, "water_stock": 10000.0},
        {"settlement_id": "S5", "predicted_demand": 20000.0, "water_stock": 5000.0},
    ]
    reserves = 250000.0
    result = optimize_water_distribution(
        states,
        total_available_reserves=reserves,
        target_buffer_days=2.0,
        reserve_buffer_pct=0.10,
    )
    summary = result["summary"]
    total_alloc = sum(a["allocated_liters"] for a in result["allocations"])

    assert total_alloc <= reserves
    assert summary["total_allocated_liters"] == pytest.approx(total_alloc, abs=1e-6)
    assert summary["remaining_reserves"] == pytest.approx(reserves - total_alloc, abs=1e-2)
    assert summary["unmet_immediate_deficit"] == 0.0
    assert summary["overall_status"] == "optimal"
    assert all(a["status"] == "stable" for a in result["allocations"])
    assert summary["remaining_reserves"] >= summary["protected_reserve"]


def test_tier1_survival_priority_over_tier2_buffer_top_up() -> None:
    # S1 has a 500 L immediate deficit; S2 has 0 immediate deficit but 1000 L buffer need.
    # Normal pool = 900 * 0.9 = 810 L (total_available_reserves = 900 L).
    # Tier 1 must cover S1's 500 L immediate deficit FIRST before S2 gets any buffer water.
    states = [
        {"settlement_id": "S1", "predicted_demand": 1000.0, "water_stock": 500.0},
        {"settlement_id": "S2", "predicted_demand": 1000.0, "water_stock": 1000.0},
    ]
    result = optimize_water_distribution(
        states,
        total_available_reserves=900.0,
        target_buffer_days=2.0,
        reserve_buffer_pct=0.10,
    )
    by_id = {a["settlement_id"]: a for a in result["allocations"]}
    # Tier 1 gives S1 500.0; Tier 2 pool = 810 - 500 = 310 split equally by rem_need (both rem_need = 1000) -> +155 each.
    assert by_id["S1"]["allocated_liters"] == pytest.approx(655.0, abs=1e-2)
    assert by_id["S2"]["allocated_liters"] == pytest.approx(155.0, abs=1e-2)
    assert by_id["S1"]["post_allocation_stock"] >= 1000.0
    assert result["summary"]["unmet_immediate_deficit"] == 0.0
    assert result["summary"]["overall_status"] == "buffer_constrained"


def test_iterative_redistribution_after_capping() -> None:
    # S1 needs 100, priority_weight = 10.0 -> initial proportional share > 100, capped at 100.
    # Leftover must redistribute to S2 and S3!
    # Total reserves = 500, reserve_buffer_pct = 0.0, target_buffer_days = 1.0 -> pool = 500.
    # Deficits: S1=100 (w=10), S2=300 (w=1), S3=300 (w=1). Total deficit = 700 > 500.
    # Pass 1 weights: S1=1000, S2=300, S3=300 (sum=1600).
    # S1 provisional = 500 * 1000/1600 = 312.5 -> capped at 100!
    # S2 provisional = 500 * 300/1600 = 93.75
    # S3 provisional = 500 * 300/1600 = 93.75
    # Remaining pool = 500 - 287.5 = 212.5 -> split evenly between S2 & S3 (+106.25 each).
    # Final: S1=100.0, S2=200.0, S3=200.0 (sum = 500.0, no wasted water!).
    states = [
        {"settlement_id": "S1", "predicted_demand": 100.0, "water_stock": 0.0, "priority_weight": 10.0},
        {"settlement_id": "S2", "predicted_demand": 300.0, "water_stock": 0.0, "priority_weight": 1.0},
        {"settlement_id": "S3", "predicted_demand": 300.0, "water_stock": 0.0, "priority_weight": 1.0},
    ]
    result = optimize_water_distribution(
        states,
        total_available_reserves=500.0,
        target_buffer_days=1.0,
        reserve_buffer_pct=0.0,
    )
    by_id = {a["settlement_id"]: a for a in result["allocations"]}
    assert by_id["S1"]["allocated_liters"] == pytest.approx(100.0, abs=1e-2)
    assert by_id["S2"]["allocated_liters"] == pytest.approx(200.0, abs=1e-2)
    assert by_id["S3"]["allocated_liters"] == pytest.approx(200.0, abs=1e-2)
    assert result["summary"]["total_allocated_liters"] == pytest.approx(500.0, abs=1e-2)
    assert result["summary"]["remaining_reserves"] == pytest.approx(0.0, abs=1e-2)


def test_cent_rounding_across_five_settlements() -> None:
    # 5 equal settlements sharing 100.03 L (with reserve_buffer_pct=0.0, target_buffer_days=1.0)
    # Raw = 20.006 each; floor = 20.00 (sum=100.00); 3 cents left -> 3 settlements get 20.01, 2 get 20.00.
    states = [
        {"settlement_id": f"S{i}", "predicted_demand": 50.0, "water_stock": 0.0}
        for i in range(1, 6)
    ]
    reserves = 100.03
    result = optimize_water_distribution(
        states,
        total_available_reserves=reserves,
        target_buffer_days=1.0,
        reserve_buffer_pct=0.0,
    )
    allocs = [a["allocated_liters"] for a in result["allocations"]]
    assert sum(allocs) <= reserves
    assert sum(allocs) == pytest.approx(100.03, abs=1e-9)
    assert sorted(allocs) == [20.0, 20.0, 20.01, 20.01, 20.01]


def test_emergency_drawdown_allowed_vs_disallowed() -> None:
    # Total reserves = 1000, reserve_buffer_pct = 0.10 -> protected = 100, normal_pool = 900.
    # Total immediate deficit = 950 (exceeds normal_pool by 50).
    states = [
        {"settlement_id": "S1", "predicted_demand": 500.0, "water_stock": 0.0},
        {"settlement_id": "S2", "predicted_demand": 450.0, "water_stock": 0.0},
    ]

    allowed = optimize_water_distribution(
        states,
        total_available_reserves=1000.0,
        reserve_buffer_pct=0.10,
        allow_emergency_drawdown=True,
    )
    assert allowed["summary"]["total_allocated_liters"] == pytest.approx(950.0, abs=1e-2)
    assert allowed["summary"]["unmet_immediate_deficit"] == 0.0
    assert allowed["summary"]["remaining_reserves"] == pytest.approx(50.0, abs=1e-2)

    disallowed = optimize_water_distribution(
        states,
        total_available_reserves=1000.0,
        reserve_buffer_pct=0.10,
        allow_emergency_drawdown=False,
    )
    assert disallowed["summary"]["total_allocated_liters"] == pytest.approx(900.0, abs=1e-2)
    assert disallowed["summary"]["remaining_reserves"] == pytest.approx(100.0, abs=1e-2)
    assert disallowed["summary"]["unmet_immediate_deficit"] == pytest.approx(50.0, abs=1e-2)
    assert disallowed["summary"]["overall_status"] == "critical_shortage"


def test_zero_reserves_and_zero_demand_edge_cases() -> None:
    # Zero reserves with deficits
    states_with_deficit = [
        {"settlement_id": "S1", "predicted_demand": 100.0, "water_stock": 20.0},
        {"settlement_id": "S2", "predicted_demand": 0.0, "water_stock": 50.0},
    ]
    res_zero_reserves = optimize_water_distribution(states_with_deficit, total_available_reserves=0.0)
    _assert_json_safe(res_zero_reserves)
    assert res_zero_reserves["summary"]["total_allocated_liters"] == 0.0
    assert res_zero_reserves["summary"]["overall_status"] == "critical_shortage"
    by_id = {a["settlement_id"]: a for a in res_zero_reserves["allocations"]}
    assert by_id["S1"]["status"] == "critical"
    assert by_id["S2"]["status"] == "stable"
    assert by_id["S2"]["days_remaining"] == 999.0
    assert by_id["S2"]["post_allocation_days_remaining"] == 999.0

    # Zero demand everywhere
    states_zero_demand = [
        {"settlement_id": "S1", "predicted_demand": 0.0, "water_stock": 0.0},
        {"settlement_id": "S2", "predicted_demand": 0.0, "water_stock": 500.0},
    ]
    res_zero_demand = optimize_water_distribution(states_zero_demand, total_available_reserves=1000.0)
    _assert_json_safe(res_zero_demand)
    assert res_zero_demand["summary"]["total_allocated_liters"] == 0.0
    assert res_zero_demand["summary"]["overall_status"] == "optimal"
    for item in res_zero_demand["allocations"]:
        assert item["days_remaining"] == 999.0
        assert item["post_allocation_days_remaining"] == 999.0


def test_sorting_order_severity_deficit_and_id() -> None:
    states = [
        {"settlement_id": "S5", "predicted_demand": 1000.0, "water_stock": 2000.0},  # stable (0 def)
        {"settlement_id": "S3", "predicted_demand": 1000.0, "water_stock": 1000.0},  # warning (0 def, buffer 1000)
        {"settlement_id": "S2", "predicted_demand": 1000.0, "water_stock": 200.0},   # critical (800 def)
        {"settlement_id": "S1", "predicted_demand": 1000.0, "water_stock": 100.0},   # critical (900 def)
        {"settlement_id": "S4", "predicted_demand": 1000.0, "water_stock": 200.0},   # critical (800 def)
    ]
    # Total immediate deficit = 900 + 800 + 800 = 2500. Reserves = 1000 -> all 3 needy stay critical.
    res = optimize_water_distribution(states, total_available_reserves=1000.0, reserve_buffer_pct=0.0)
    ordered_ids = [a["settlement_id"] for a in res["allocations"]]
    assert ordered_ids == ["S1", "S2", "S4", "S3", "S5"]
    assert [a["priority_rank"] for a in res["allocations"]] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize(
    ("states", "kwargs"),
    [
        ([], {"total_available_reserves": 100.0}),
        (
            [
                {"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0},
                {"settlement_id": "S1", "predicted_demand": 20.0, "water_stock": 5.0},
            ],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": float("nan"), "water_stock": 5.0}],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": float("inf"), "water_stock": 5.0}],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": float("inf")}],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0, "priority_weight": float("nan")}],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0}],
            {"total_available_reserves": float("nan")},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0}],
            {"total_available_reserves": float("inf")},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0}],
            {"total_available_reserves": -1.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": -1.0, "water_stock": 5.0}],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": -5.0}],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0, "priority_weight": 0.0}],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0, "priority_weight": -2.0}],
            {"total_available_reserves": 100.0},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0}],
            {"total_available_reserves": 100.0, "target_buffer_days": 0.99},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0}],
            {"total_available_reserves": 100.0, "target_buffer_days": float("nan")},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0}],
            {"total_available_reserves": 100.0, "reserve_buffer_pct": -0.01},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0}],
            {"total_available_reserves": 100.0, "reserve_buffer_pct": 0.91},
        ),
        (
            [{"settlement_id": "S1", "predicted_demand": 10.0, "water_stock": 5.0}],
            {"total_available_reserves": 100.0, "reserve_buffer_pct": float("inf")},
        ),
    ],
)
def test_strict_validation_raises_value_error(states: list[dict], kwargs: dict) -> None:
    with pytest.raises(ValueError):
        optimize_water_distribution(states, **kwargs)
