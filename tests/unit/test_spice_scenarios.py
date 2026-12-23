"""Unit tests for Spice Extraction Scenarios & Predictor."""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import pytest

from src.analytics import spice_scenarios
from src.analytics.spice_model import (
    DEFAULT_MODEL_PATH,
    EXPECTED_ZONE_IDS,
    MODEL_FEATURES,
    TARGET_COLUMN,
    predict_spice_yield,
)
from src.analytics.spice_scenarios import (
    DEFAULT_GRID_PATH,
    DEFAULT_SCENARIOS_CSV,
    SCENARIO_COLUMNS,
    SCENARIO_LABELS,
    build_feature_row,
    generate_spice_scenarios,
    run_scenario_prediction,
    save_spice_scenarios,
    select_scenario_record,
    validate_scenarios_df,
)


def test_reuses_spice_model_imports() -> None:
    """Ensure scenario module imports canonical constants and predictor from spice_model."""
    assert spice_scenarios.EXPECTED_ZONE_IDS is EXPECTED_ZONE_IDS
    assert spice_scenarios.MODEL_FEATURES is MODEL_FEATURES
    assert spice_scenarios.TARGET_COLUMN is TARGET_COLUMN
    assert spice_scenarios.predict_spice_yield is predict_spice_yield


def test_generated_scenarios_schema_counts_and_no_target() -> None:
    """Verify 500 rows (100 per E1-E5), exact schema, balanced regimes, and no spice_yield."""
    df = generate_spice_scenarios(rows_per_zone=100, seed=1042)

    assert len(df) == 500
    assert list(df.columns) == SCENARIO_COLUMNS
    assert TARGET_COLUMN not in df.columns
    assert not df.isna().any().any()
    assert df["scenario_id"].is_unique
    assert df["scenario_id"].iloc[0] == "SP001"
    assert df["scenario_id"].iloc[-1] == "SP500"

    zone_counts = df["zone_id"].value_counts().to_dict()
    assert zone_counts == {zone_id: 100 for zone_id in EXPECTED_ZONE_IDS}
    assert set(df["scenario_label"].unique()) == set(SCENARIO_LABELS)

    label_counts = df["scenario_label"].value_counts().to_dict()
    assert label_counts == {label: 100 for label in SCENARIO_LABELS}

    validate_scenarios_df(df, expected_rows_per_zone=100)


def test_determinism_and_save_roundtrip(tmp_path: Path) -> None:
    """Verify deterministic generation and CSV save/reload roundtrip."""
    df_a = generate_spice_scenarios(rows_per_zone=100, seed=1042)
    df_b = generate_spice_scenarios(rows_per_zone=100, seed=1042)
    pd.testing.assert_frame_equal(df_a, df_b)

    out_csv = tmp_path / "spice_extraction_scenarios.csv"
    saved_path = save_spice_scenarios(output_csv=out_csv, rows_per_zone=100, seed=1042)
    assert saved_path == out_csv
    assert out_csv.exists()

    reloaded = pd.read_csv(out_csv)
    validate_scenarios_df(reloaded, expected_rows_per_zone=100)
    assert TARGET_COLUMN not in reloaded.columns


def test_select_scenario_record_validation(tmp_path: Path) -> None:
    """Verify selection by seed, by valid ID, and rejection of mismatches/invalid IDs."""
    out_csv = tmp_path / "spice_extraction_scenarios.csv"
    save_spice_scenarios(output_csv=out_csv, rows_per_zone=100, seed=1042)

    rec = select_scenario_record("E1", scenario_id="SP001", scenarios_csv=out_csv)
    assert rec["scenario_id"] == "SP001"
    assert rec["zone_id"] == "E1"

    # SP001 belongs to E1, so requesting it under E2 must fail.
    with pytest.raises(ValueError, match="belongs to zone"):
        select_scenario_record("E2", scenario_id="SP001", scenarios_csv=out_csv)

    with pytest.raises(ValueError, match="Invalid zone_id"):
        select_scenario_record("E001", scenarios_csv=out_csv)

    with pytest.raises(ValueError, match="not found"):
        select_scenario_record("E1", scenario_id="SP999", scenarios_csv=out_csv)


def test_validate_rejects_target_column() -> None:
    """Ensure validation fails if spice_yield is accidentally present."""
    df = generate_spice_scenarios(rows_per_zone=10, seed=1042)
    df[TARGET_COLUMN] = 1.0

    with pytest.raises(ValueError, match="must NOT contain"):
        validate_scenarios_df(df)


@pytest.mark.skipif(
    not (DEFAULT_MODEL_PATH.exists() and DEFAULT_GRID_PATH.exists()),
    reason="Model or hero_grid.json not present in workspace.",
)
def test_build_feature_row_and_prediction_smoke(tmp_path: Path) -> None:
    """Verify build_feature_row matches contract and produces a finite yield prediction."""
    out_csv = tmp_path / "spice_extraction_scenarios.csv"
    save_spice_scenarios(output_csv=out_csv, rows_per_zone=100, seed=1042)

    result = run_scenario_prediction(
        zone_id="E1",
        scenarios_csv=out_csv,
        model_path=DEFAULT_MODEL_PATH,
        seed=1042,
    )
    row = build_feature_row(result["selected_scenario"])
    assert list(row.keys()) == MODEL_FEATURES

    pred = result["predicted_spice_yield_tonnes_per_day"]
    assert isinstance(pred, float)
    assert math.isfinite(pred)
    assert pred >= 0.0


@pytest.mark.skipif(
    not DEFAULT_SCENARIOS_CSV.exists(),
    reason="Processed spice_extraction_scenarios.csv not yet generated.",
)
def test_processed_scenarios_csv_valid() -> None:
    """Check the repository's generated scenario CSV if present."""
    df = pd.read_csv(DEFAULT_SCENARIOS_CSV)
    validate_scenarios_df(df, expected_rows_per_zone=100)