"""Unit tests for Water Management Dataset Preparation (ST3)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import pytest

from src.analytics.water_dataset import (
    CANONICAL_SETTLEMENT_IDS,
    DATASET_COLUMNS,
    DEFAULT_GRID_PATH,
    DEFAULT_OUTPUT_CSV,
    DEFAULT_SUMMARY_JSON,
    EXPECTED_CORRELATION_SIGNS,
    VALID_RANGES,
    generate_water_dataset,
    load_settlement_metadata,
    save_water_dataset,
    validate_water_dataset,
)

EXPECTED_HERO_SETTLEMENTS = {
    "S1": ("Habbanya Erg", 44, 39, 0.535, 0.8),
    "S2": ("The Great Flat", 6, 42, 0.512, 0.806),
    "S3": ("The Minor Erg", 5, 7, 0.502, 0.708),
    "S4": ("The Funeral Plain", 41, 4, 0.502, 0.808),
    "S5": ("Imperial Basin", 8, 28, 0.517, 0.748),
}


def test_load_settlement_metadata_matches_hero_grid() -> None:
    metadata = load_settlement_metadata(DEFAULT_GRID_PATH)
    assert set(metadata.keys()) == set(CANONICAL_SETTLEMENT_IDS)

    bx, by = 21, 23
    for sid, (name, gx, gy, elev, fav_pct) in EXPECTED_HERO_SETTLEMENTS.items():
        entry = metadata[sid]
        assert entry["settlement_id"] == sid
        assert entry["settlement_name"] == name
        assert entry["grid_x"] == gx
        assert entry["grid_y"] == gy
        assert entry["avg_elevation"] == pytest.approx(elev)
        assert entry["favourable_terrain_pct"] == pytest.approx(fav_pct)
        assert entry["base_anchor"] == [bx, by]
        expected_dist = round(math.hypot(gx - bx, gy - by), 4)
        assert entry["distance_from_base"] == pytest.approx(expected_dist)


def test_load_settlement_metadata_missing_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_settlement_metadata(tmp_path / "does_not_exist.json")


def test_generate_water_dataset_schema_ranges_and_reproducibility() -> None:
    df1 = generate_water_dataset(rows_per_settlement=2000, seed=42)
    df2 = generate_water_dataset(rows_per_settlement=2000, seed=42)

    assert len(df1) == 10000
    assert list(df1.columns) == DATASET_COLUMNS
    assert len(DATASET_COLUMNS) == 18
    assert df1.isna().sum().sum() == 0
    assert df1.duplicated().sum() == 0
    pd.testing.assert_frame_equal(df1, df2)

    counts = df1["settlement_id"].value_counts().to_dict()
    assert counts == {sid: 2000 for sid in CANONICAL_SETTLEMENT_IDS}

    for sid, (name, gx, gy, elev, fav_pct) in EXPECTED_HERO_SETTLEMENTS.items():
        sub = df1[df1["settlement_id"] == sid]
        assert (sub["settlement_name"] == name).all()
        assert (sub["grid_x"] == gx).all()
        assert (sub["grid_y"] == gy).all()
        assert sub["avg_elevation"].nunique() == 1
        assert float(sub["avg_elevation"].iloc[0]) == pytest.approx(elev)
        assert sub["favourable_terrain_pct"].nunique() == 1
        assert float(sub["favourable_terrain_pct"].iloc[0]) == pytest.approx(fav_pct)

    for col, (low, high) in VALID_RANGES.items():
        assert float(df1[col].min()) >= low, f"{col} min below {low}"
        assert float(df1[col].max()) <= high, f"{col} max above {high}"

    assert (df1["water_demand"] > 0.0).all()


def test_feature_target_correlation_signs() -> None:
    df = generate_water_dataset(rows_per_settlement=2000, seed=42)
    validation = validate_water_dataset(df, expected_rows_per_settlement=2000)

    for feature, expected_sign in EXPECTED_CORRELATION_SIGNS.items():
        corr = validation["correlations"][feature]
        if expected_sign == "positive":
            assert corr > 0.0, f"Expected positive correlation for {feature}, got {corr}"
        else:
            assert corr < 0.0, f"Expected negative correlation for {feature}, got {corr}"


def test_save_water_dataset_writes_artifacts_to_tmp(tmp_path: Path) -> None:
    out_csv = tmp_path / "water_management_dataset.csv"
    out_json = tmp_path / "water_dataset_summary.json"

    csv_path, json_path = save_water_dataset(
        output_csv=out_csv,
        summary_json=out_json,
        rows_per_settlement=200,
        seed=42,
    )
    assert csv_path == out_csv
    assert json_path == out_json
    assert out_csv.exists()
    assert out_json.exists()

    df = pd.read_csv(out_csv)
    assert len(df) == 1000
    assert list(df.columns) == DATASET_COLUMNS

    summary = json.loads(out_json.read_text(encoding="utf-8"))
    assert summary["total_rows"] == 1000
    assert summary["rows_per_settlement"] == {sid: 200 for sid in CANONICAL_SETTLEMENT_IDS}
    assert summary["null_count"] == 0
    assert summary["duplicate_rows"] == 0
    assert all(check["passed"] for check in summary["correlation_checks"].values())


def test_committed_processed_artifacts_exist_and_valid() -> None:
    assert DEFAULT_OUTPUT_CSV.exists(), "data/processed/water_management_dataset.csv must exist"
    assert DEFAULT_SUMMARY_JSON.exists(), "data/processed/water_dataset_summary.json must exist"

    df = pd.read_csv(DEFAULT_OUTPUT_CSV)
    assert len(df) == 10000
    validation = validate_water_dataset(df, expected_rows_per_settlement=2000)
    assert validation["rows_per_settlement"] == {sid: 2000 for sid in CANONICAL_SETTLEMENT_IDS}

    summary = json.loads(DEFAULT_SUMMARY_JSON.read_text(encoding="utf-8"))
    assert summary["total_rows"] == 10000
    assert summary["column_count"] == 18
    assert summary["columns"] == DATASET_COLUMNS
    assert summary["null_count"] == 0
    assert summary["duplicate_rows"] == 0
    assert set(summary["settlements"].keys()) == set(CANONICAL_SETTLEMENT_IDS)
    assert all(check["passed"] for check in summary["correlation_checks"].values())


def test_validation_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        generate_water_dataset(rows_per_settlement=0)

    df = generate_water_dataset(rows_per_settlement=50, seed=42)
    df_bad_null = df.copy()
    df_bad_null.loc[0, "temperature"] = None
    with pytest.raises(ValueError, match="NaN"):
        validate_water_dataset(df_bad_null)

    df_bad_range = df.copy()
    df_bad_range.loc[0, "temperature"] = 99.0
    with pytest.raises(ValueError, match="out of range"):
        validate_water_dataset(df_bad_range)
