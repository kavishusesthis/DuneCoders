"""Black-box end-to-end integration tests for Arrakis Pulse (Water ML pipeline)."""

from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from src.analytics.water_model import build_feature_row, predict_water_demand
from src.analytics.water_scenarios import run_scenario_prediction

REPO_ROOT = Path(__file__).resolve().parents[2]
HERO_GRID_PATH = REPO_ROOT / "data" / "raw" / "hero_grid.json"
DATASET_CSV_PATH = REPO_ROOT / "data" / "processed" / "water_management_dataset.csv"
MODEL_PATH = REPO_ROOT / "data" / "processed" / "water_demand_rf.joblib"
CONTRACT_PATH = REPO_ROOT / "data" / "processed" / "water_input_contract.json"
SCENARIOS_CSV_PATH = REPO_ROOT / "data" / "processed" / "water_simulation_scenarios.csv"

CANONICAL_SETTLEMENTS = ("S1", "S2", "S3", "S4", "S5")
EXPECTED_SETTLEMENT_NAMES = {
    "S1": "Habbanya Erg",
    "S2": "The Great Flat",
    "S3": "The Minor Erg",
    "S4": "The Funeral Plain",
    "S5": "Imperial Basin",
}
PRANAV_PROTECTED_FILES = (
    "data/raw/hero_grid.json",
    "src/simulation/grid_generator.py",
    "src/simulation/view_grid.py",
    "docs/WORKFLOW.md",
    "README.md",
    "memory.txt",
)


def test_water_pipeline_artifacts_and_contract_alignment() -> None:
    """Verify hero_grid -> dataset -> model/contract -> scenarios artifact chain."""
    assert HERO_GRID_PATH.exists()
    assert DATASET_CSV_PATH.exists()
    assert MODEL_PATH.exists()
    assert CONTRACT_PATH.exists()
    assert SCENARIOS_CSV_PATH.exists()

    # Model size constraint (< 50 MB)
    assert MODEL_PATH.stat().st_size < 50 * 1024 * 1024

    grid = json.loads(HERO_GRID_PATH.read_text(encoding="utf-8"))
    base_anchor = grid["facilities"]["BASE"]["anchor"]
    bx, by = int(base_anchor[0]), int(base_anchor[1])

    # Dataset checks (10,000 rows, 2,000 per S1-S5, aligned with hero_grid.json)
    dataset_df = pd.read_csv(DATASET_CSV_PATH)
    assert len(dataset_df) == 10000
    assert not dataset_df.isna().any().any()
    assert dataset_df["settlement_id"].value_counts().to_dict() == {
        sid: 2000 for sid in CANONICAL_SETTLEMENTS
    }
    for sid in CANONICAL_SETTLEMENTS:
        zone = grid["zones"][sid]
        ax, ay = int(zone["anchor"][0]), int(zone["anchor"][1])
        expected_dist = round(math.hypot(ax - bx, ay - by), 4)
        sub = dataset_df[dataset_df["settlement_id"] == sid]
        assert set(sub["settlement_name"].unique()) == {EXPECTED_SETTLEMENT_NAMES[sid]}
        assert set(sub["grid_x"].unique()) == {ax}
        assert set(sub["grid_y"].unique()) == {ay}
        assert float(sub["distance_from_base"].iloc[0]) == pytest.approx(expected_dist, abs=1e-4)

    # Contract & model prediction check
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert len(contract["model_features"]) == 14
    assert contract["target_column"] == "water_demand"

    pred_example = predict_water_demand([contract["example_payload"]], model_path=MODEL_PATH)
    assert len(pred_example) == 1
    assert isinstance(pred_example[0], float) and math.isfinite(pred_example[0]) and pred_example[0] > 0.0

    req = dict(contract["example_scenario_request"])
    sid = req.pop("settlement_id")
    assembled_row = build_feature_row(sid, req, grid_path=HERO_GRID_PATH)
    assert set(assembled_row.keys()) == set(contract["model_features"])
    pred_assembled = predict_water_demand([assembled_row], model_path=MODEL_PATH)
    assert pred_assembled[0] == pytest.approx(pred_example[0], rel=1e-6)

    # Simulation scenarios check (500 rows, 100 per S1-S5, NO target column)
    scenarios_df = pd.read_csv(SCENARIOS_CSV_PATH)
    assert len(scenarios_df) == 500
    assert "water_demand" not in scenarios_df.columns
    assert not scenarios_df.isna().any().any()
    assert scenarios_df["settlement_id"].value_counts().to_dict() == {
        sid: 100 for sid in CANONICAL_SETTLEMENTS
    }
    for feat in contract["dynamic_scenario_features"]:
        low = float(contract["features"][feat]["min"])
        high = float(contract["features"][feat]["max"])
        assert float(scenarios_df[feat].min()) >= low
        assert float(scenarios_df[feat].max()) <= high


@pytest.mark.parametrize("settlement_id", CANONICAL_SETTLEMENTS)
@pytest.mark.parametrize(
    ("reserve_regime", "reserves"),
    [
        ("abundant", 900000.0),
        ("constrained", 120000.0),
        ("zero", 0.0),
    ],
)
def test_water_pipeline_end_to_end_across_settlements_and_reserves(
    settlement_id: str,
    reserve_regime: str,
    reserves: float,
) -> None:
    """Verify run_scenario_prediction end-to-end across S1-S5 and abundant/constrained/zero reserves."""
    result = run_scenario_prediction(
        settlement_id=settlement_id,
        total_available_reserves=reserves,
        scenarios_csv=SCENARIOS_CSV_PATH,
        model_path=MODEL_PATH,
        grid_path=HERO_GRID_PATH,
        seed=1042,
    )

    # Strict JSON-safety (no NaN or Infinity anywhere in output)
    serialized = json.dumps(result, allow_nan=False)
    assert len(serialized) > 0

    assert result["selected_settlement_id"] == settlement_id
    assert result["settlement_metadata"]["settlement_name"] == EXPECTED_SETTLEMENT_NAMES[settlement_id]
    assert "water_demand" not in result["selected_scenario"]
    assert set(result["network_predictions"].keys()) == set(CANONICAL_SETTLEMENTS)
    assert all(math.isfinite(v) and v > 0.0 for v in result["network_predictions"].values())
    assert result["predicted_water_demand"] == result["network_predictions"][settlement_id]

    opt = result["optimization"]
    summary = opt["summary"]
    allocations = opt["allocations"]
    assert len(allocations) == 5
    assert {a["settlement_id"] for a in allocations} == set(CANONICAL_SETTLEMENTS)
    assert result["selected_allocation"]["settlement_id"] == settlement_id
    assert summary["total_allocated_liters"] <= reserves + 1e-6
    assert summary["remaining_reserves"] >= 0.0
    assert summary["total_allocated_liters"] + summary["remaining_reserves"] == pytest.approx(reserves, abs=0.02)

    if reserve_regime == "zero":
        assert summary["total_allocated_liters"] == 0.0
        assert summary["remaining_reserves"] == 0.0
        assert all(a["allocated_liters"] == 0.0 for a in allocations)
    elif reserve_regime == "abundant":
        assert summary["unmet_immediate_deficit"] == 0.0
        assert summary["overall_status"] == "optimal"
    else:
        assert summary["overall_status"] in {"optimal", "buffer_constrained", "critical_shortage"}


def test_pranav_existing_files_unmodified() -> None:
    """Ensure Pranav's pre-existing repo files exist and have no modifications in git diff."""
    for rel_path in PRANAV_PROTECTED_FILES:
        assert (REPO_ROOT / rel_path).exists(), f"Missing protected file: {rel_path}"

    diff_proc = subprocess.run(
        ["git", "diff", "--name-only"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    modified_files = {line.strip() for line in diff_proc.stdout.splitlines() if line.strip()}
    overlap = modified_files.intersection(PRANAV_PROTECTED_FILES)
    assert not overlap, f"Pranav's protected files were modified: {sorted(overlap)}"
