"""Unit tests for src.optimization.spice_optimizer."""

from __future__ import annotations

import pytest

from src.optimization.spice_optimizer import (
    OPTIMIZER_SCHEMA_VERSION,
    optimize_spice_extraction,
)


def test_yield_cap_enforced_prevents_plastic_basin_over_allocation() -> None:
    zones = [
        {
            "zone_id": "E4",
            "zone_name": "Plastic Basin",
            "predicted_spice_yield": 3.98,
            "sandstorm_intensity": 0.10,
            "equipment_efficiency": 0.95,
            "operating_hours": 16.0,
        },
        {
            "zone_id": "E1",
            "zone_name": "Habbanya Ridge",
            "predicted_spice_yield": 6.00,
            "sandstorm_intensity": 0.15,
            "equipment_efficiency": 0.90,
            "operating_hours": 14.0,
        },
    ]
    budget = 10.0
    res = optimize_spice_extraction(zones, total_harvest_budget_tonnes=budget)

    assert res["schema_version"] == OPTIMIZER_SCHEMA_VERSION
    by_id = {a["zone_id"]: a for a in res["allocations"]}
    assert by_id["E4"]["allocated_quota_tonnes"] <= by_id["E4"]["predicted_spice_yield"]
    assert by_id["E4"]["allocated_quota_tonnes"] <= 3.98
    assert by_id["E1"]["allocated_quota_tonnes"] <= by_id["E1"]["predicted_spice_yield"]

    total_alloc = sum(a["allocated_quota_tonnes"] for a in res["allocations"])
    assert total_alloc == pytest.approx(res["summary"]["total_allocated_quota_tonnes"])
    assert total_alloc <= budget


def test_storm_throttling_caps_and_flags_zone() -> None:
    zones = [
        {
            "zone_id": "E2",
            "predicted_spice_yield": 5.00,
            "sandstorm_intensity": 0.85,
            "equipment_efficiency": 0.90,
            "operating_hours": 12.0,
        },
        {
            "zone_id": "E3",
            "predicted_spice_yield": 5.00,
            "sandstorm_intensity": 0.20,
            "equipment_efficiency": 0.90,
            "operating_hours": 12.0,
        },
    ]
    res = optimize_spice_extraction(
        zones,
        total_harvest_budget_tonnes=12.0,
        storm_throttle_threshold=0.70,
    )
    by_id = {a["zone_id"]: a for a in res["allocations"]}

    assert by_id["E2"]["storm_throttled"] is True
    assert by_id["E2"]["status"] == "throttled_by_storm"
    assert by_id["E2"]["allocated_quota_tonnes"] <= by_id["E2"]["effective_capacity_tonnes"]
    assert by_id["E2"]["allocated_quota_tonnes"] <= by_id["E2"]["predicted_spice_yield"]
    assert "E2" in res["summary"]["throttled_zones"]


def test_unallocated_budget_when_cap_below_budget() -> None:
    zones = [
        {
            "zone_id": "E4",
            "predicted_spice_yield": 3.00,
            "sandstorm_intensity": 0.0,
            "equipment_efficiency": 1.0,
            "operating_hours": 12.0,
        },
    ]
    res = optimize_spice_extraction(zones, total_harvest_budget_tonnes=10.0)
    rec = res["allocations"][0]
    assert rec["allocated_quota_tonnes"] <= 3.00
    assert res["summary"]["unallocated_budget_tonnes"] == pytest.approx(
        10.0 - res["summary"]["total_allocated_quota_tonnes"]
    )


@pytest.mark.parametrize(
    ("zones", "budget", "threshold"),
    [
        ([], 10.0, 0.70),
        ([{"zone_id": "E99", "predicted_spice_yield": 2.0}], 10.0, 0.70),
        ([{"zone_id": "E1", "predicted_spice_yield": float("nan")}], 10.0, 0.70),
        ([{"zone_id": "E1", "predicted_spice_yield": 2.0}], -1.0, 0.70),
        ([{"zone_id": "E1", "predicted_spice_yield": 2.0}], 10.0, 1.5),
    ],
)
def test_validation_raises_value_error(
    zones: list[dict],
    budget: float,
    threshold: float,
) -> None:
    with pytest.raises(ValueError):
        optimize_spice_extraction(
            zones,
            total_harvest_budget_tonnes=budget,
            storm_throttle_threshold=threshold,
        )
