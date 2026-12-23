"""Spice Extraction Scenario Records (500 rows, no target) & Predictor.

Generates 500 deterministic scenario records (100 per extraction zone E1-E5)
across five operational regimes (nominal, heatwave, sandstorm, dry_conditions,
high_efficiency) strictly without a `spice_yield` target column, and provides
helpers for Member 3 to select scenarios and invoke `predict_spice_yield`.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
from typing import Any

import numpy as np
import pandas as pd

from src.analytics.spice_model import (
    DEFAULT_MODEL_PATH,
    EXPECTED_ZONE_IDS,
    MODEL_FEATURES,
    NUMERICAL_FEATURES,
    TARGET_COLUMN,
    predict_spice_yield,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GRID_PATH = REPO_ROOT / "data" / "raw" / "hero_grid.json"
DEFAULT_CONTRACT_PATH = REPO_ROOT / "data" / "processed" / "spice_input_contract.json"
DEFAULT_SCENARIOS_CSV = REPO_ROOT / "data" / "processed" / "spice_extraction_scenarios.csv"

SCENARIO_LABELS: tuple[str, ...] = (
    "nominal",
    "heatwave",
    "sandstorm",
    "dry_conditions",
    "high_efficiency",
)

DYNAMIC_SCENARIO_FEATURES: tuple[str, ...] = (
    "spice_density",
    "deposit_depth",
    "temperature",
    "wind_speed",
    "moisture",
    "sandstorm_intensity",
    "equipment_efficiency",
    "operating_hours",
)

STATIC_ZONE_FEATURES: tuple[str, ...] = (
    "avg_elevation",
    "elevation_variance",
    "area_cells",
    "favourable_terrain_pct",
)

SCENARIO_COLUMNS: list[str] = [
    "scenario_id",
    "zone_id",
    "scenario_label",
    *STATIC_ZONE_FEATURES,
    *DYNAMIC_SCENARIO_FEATURES,
]

DEFAULT_FEATURE_BOUNDS: dict[str, tuple[float, float]] = {
    "avg_elevation": (0.0, 2.0),
    "elevation_variance": (0.0, 1.0),
    "area_cells": (1.0, 10000.0),
    "favourable_terrain_pct": (0.0, 1.0),
    "spice_density": (0.05, 1.0),
    "deposit_depth": (0.5, 12.0),
    "temperature": (-10.0, 60.0),
    "wind_speed": (0.0, 50.0),
    "moisture": (0.0, 100.0),
    "sandstorm_intensity": (0.0, 1.0),
    "equipment_efficiency": (0.30, 1.0),
    "operating_hours": (1.0, 24.0),
}


def _load_static_zone_lookup(grid_path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load static extraction zone geography from hero_grid.json."""
    resolved_grid = Path(grid_path) if grid_path is not None else DEFAULT_GRID_PATH
    if not resolved_grid.exists():
        raise FileNotFoundError(f"Hero grid JSON not found: {resolved_grid}")

    with resolved_grid.open("r", encoding="utf-8") as fh:
        grid = json.load(fh)

    zones = grid.get("zones", {})
    lookup: dict[str, dict[str, Any]] = {}
    for zone_id in EXPECTED_ZONE_IDS:
        if zone_id not in zones:
            raise ValueError(f"Missing extraction zone '{zone_id}' in {resolved_grid}")
        zone = zones[zone_id]
        if zone.get("type") != "extraction":
            raise ValueError(f"Zone '{zone_id}' is not marked as type 'extraction'.")
        lookup[zone_id] = {
            "zone_name": str(zone["name"]),
            "avg_elevation": float(zone["avg_elevation"]),
            "elevation_variance": float(zone["elevation_variance"]),
            "area_cells": int(zone["area_cells"]),
            "favourable_terrain_pct": float(zone["favourable_terrain_pct"]),
        }
    return lookup


def _load_feature_bounds(contract_path: Path | None = None) -> dict[str, tuple[float, float]]:
    """Load optional bounds overrides from spice_input_contract.json, falling back to defaults."""
    resolved_contract = Path(contract_path) if contract_path is not None else DEFAULT_CONTRACT_PATH
    bounds = dict(DEFAULT_FEATURE_BOUNDS)
    if resolved_contract.exists():
        with resolved_contract.open("r", encoding="utf-8") as fh:
            contract = json.load(fh)
        features_meta = contract.get("feature_bounds", {})
        for feat, limits in features_meta.items():
            if feat in bounds and isinstance(limits, dict) and "min" in limits and "max" in limits:
                bounds[feat] = (float(limits["min"]), float(limits["max"]))
    return bounds


def _sample_regime_features(
    rng: np.random.Generator,
    zone_idx: int,
    label: str,
    bounds: dict[str, tuple[float, float]],
) -> dict[str, float]:
    """Sample one realistic scenario row for a given operational regime."""
    temp_offsets = (0.6, 0.2, 1.0, -0.3, -0.5)
    temp_offset = temp_offsets[zone_idx]

    if label == "nominal":
        temperature = rng.normal(24.0 + temp_offset, 5.5)
        wind_speed = rng.normal(3.8, 1.2)
        moisture = rng.uniform(16.0, 36.0)
        sandstorm_intensity = rng.beta(2.0, 3.5)
        spice_density = rng.uniform(0.45, 0.88)
        deposit_depth = rng.uniform(2.5, 7.5)
        equipment_efficiency = rng.uniform(0.75, 0.94)
        operating_hours = rng.uniform(9.5, 14.0)
    elif label == "heatwave":
        temperature = rng.uniform(35.0, 48.0) + max(0.0, temp_offset * 0.5)
        wind_speed = rng.uniform(3.0, 9.5)
        moisture = rng.uniform(6.0, 18.0)
        sandstorm_intensity = rng.uniform(0.30, 0.72)
        spice_density = rng.uniform(0.40, 0.85)
        deposit_depth = rng.uniform(2.0, 7.5)
        equipment_efficiency = rng.uniform(0.66, 0.86)
        operating_hours = rng.uniform(7.5, 12.5)
    elif label == "sandstorm":
        temperature = rng.uniform(18.0, 37.0)
        wind_speed = rng.uniform(8.5, 18.0)
        moisture = rng.uniform(5.5, 22.0)
        sandstorm_intensity = rng.uniform(0.72, 0.99)
        spice_density = rng.uniform(0.38, 0.82)
        deposit_depth = rng.uniform(2.0, 7.2)
        equipment_efficiency = rng.uniform(0.65, 0.82)
        operating_hours = rng.uniform(6.0, 10.5)
    elif label == "dry_conditions":
        temperature = rng.uniform(26.0, 41.0)
        wind_speed = rng.uniform(4.0, 11.5)
        moisture = rng.uniform(5.5, 11.5)
        sandstorm_intensity = rng.uniform(0.45, 0.82)
        spice_density = rng.uniform(0.45, 0.90)
        deposit_depth = rng.uniform(2.5, 7.8)
        equipment_efficiency = rng.uniform(0.70, 0.90)
        operating_hours = rng.uniform(8.0, 13.5)
    elif label == "high_efficiency":
        temperature = rng.uniform(21.0, 32.0)
        wind_speed = rng.uniform(1.0, 4.5)
        moisture = rng.uniform(12.0, 28.0)
        sandstorm_intensity = rng.uniform(0.05, 0.30)
        spice_density = rng.uniform(0.72, 0.95)
        deposit_depth = rng.uniform(5.0, 8.0)
        equipment_efficiency = rng.uniform(0.90, 0.98)
        operating_hours = rng.uniform(13.0, 16.0)
    else:
        raise ValueError(f"Unsupported scenario_label: {label!r}")

    raw_values: dict[str, float] = {
        "spice_density": float(spice_density),
        "deposit_depth": float(deposit_depth),
        "temperature": float(temperature),
        "wind_speed": float(wind_speed),
        "moisture": float(moisture),
        "sandstorm_intensity": float(sandstorm_intensity),
        "equipment_efficiency": float(equipment_efficiency),
        "operating_hours": float(operating_hours),
    }

    clipped: dict[str, float] = {}
    for feat in DYNAMIC_SCENARIO_FEATURES:
        low, high = bounds[feat]
        val = min(high, max(low, raw_values[feat]))
        if feat in ("spice_density", "sandstorm_intensity", "equipment_efficiency"):
            clipped[feat] = round(float(val), 4)
        elif feat == "deposit_depth":
            clipped[feat] = round(float(val), 3)
        else:
            clipped[feat] = round(float(val), 2)
    return clipped


def generate_spice_scenarios(
    rows_per_zone: int = 100,
    seed: int = 1042,
    grid_path: Path | None = None,
    contract_path: Path | None = None,
) -> pd.DataFrame:
    """Generate deterministic spice extraction scenario records (NO target column)."""
    if isinstance(rows_per_zone, bool) or not isinstance(rows_per_zone, int) or rows_per_zone < 1:
        raise ValueError("rows_per_zone must be a positive integer.")

    zone_lookup = _load_static_zone_lookup(grid_path)
    bounds = _load_feature_bounds(contract_path)
    rng = np.random.default_rng(seed)

    records: list[dict[str, Any]] = []
    counter = 1
    for z_idx, zone_id in enumerate(EXPECTED_ZONE_IDS):
        zone_static = zone_lookup[zone_id]
        labels = [SCENARIO_LABELS[i % len(SCENARIO_LABELS)] for i in range(rows_per_zone)]
        rng.shuffle(labels)
        for label in labels:
            sampled = _sample_regime_features(rng, z_idx, label, bounds)
            row: dict[str, Any] = {
                "scenario_id": f"SP{counter:03d}",
                "zone_id": zone_id,
                "scenario_label": label,
                "avg_elevation": zone_static["avg_elevation"],
                "elevation_variance": zone_static["elevation_variance"],
                "area_cells": zone_static["area_cells"],
                "favourable_terrain_pct": zone_static["favourable_terrain_pct"],
                **sampled,
            }
            records.append(row)
            counter += 1

    df = pd.DataFrame(records, columns=SCENARIO_COLUMNS)
    if TARGET_COLUMN in df.columns:
        raise ValueError(f"Generated scenarios must not contain '{TARGET_COLUMN}'.")
    return df


def validate_scenarios_df(
    df: pd.DataFrame,
    contract_path: Path | None = None,
    expected_rows_per_zone: int | None = None,
) -> None:
    """Validate schema, bounds, uniqueness, and strict absence of `spice_yield`."""
    if TARGET_COLUMN in df.columns:
        raise ValueError(f"spice_extraction_scenarios must NOT contain '{TARGET_COLUMN}' column.")
    if list(df.columns) != SCENARIO_COLUMNS:
        raise ValueError(f"Column mismatch: expected {SCENARIO_COLUMNS}, got {list(df.columns)}")
    if df.empty:
        raise ValueError("Scenario DataFrame is empty.")
    if df.isna().any().any():
        raise ValueError("Scenario DataFrame contains NaN/null values.")
    if df["scenario_id"].duplicated().any():
        raise ValueError("Duplicate scenario_id values found.")
    if not set(df["zone_id"]).issubset(set(EXPECTED_ZONE_IDS)):
        raise ValueError(f"Invalid zone_id found in scenarios. Expected subset of {EXPECTED_ZONE_IDS}.")
    if not set(df["scenario_label"]).issubset(set(SCENARIO_LABELS)):
        raise ValueError(f"Invalid scenario_label found in scenarios. Expected subset of {SCENARIO_LABELS}.")

    if expected_rows_per_zone is not None:
        counts = df.groupby("zone_id").size().to_dict()
        for zone_id in EXPECTED_ZONE_IDS:
            if counts.get(zone_id, 0) != expected_rows_per_zone:
                raise ValueError(
                    f"Expected {expected_rows_per_zone} rows for {zone_id}, got {counts.get(zone_id, 0)}."
                )

    bounds = _load_feature_bounds(contract_path)
    for feat in [*STATIC_ZONE_FEATURES, *DYNAMIC_SCENARIO_FEATURES]:
        low, high = bounds[feat]
        col_min = float(df[feat].min())
        col_max = float(df[feat].max())
        if col_min < low or col_max > high:
            raise ValueError(
                f"Feature '{feat}' out of bounds [{low}, {high}]: got [{col_min}, {col_max}]"
            )

    missing_model_features = [f for f in MODEL_FEATURES if f not in df.columns]
    if missing_model_features:
        raise ValueError(f"Scenarios missing model features: {missing_model_features}")


def save_spice_scenarios(
    output_csv: Path | None = None,
    rows_per_zone: int = 100,
    seed: int = 1042,
    grid_path: Path | None = None,
    contract_path: Path | None = None,
) -> Path:
    """Generate, validate, and save the spice extraction scenarios CSV (no target column)."""
    csv_path = Path(output_csv) if output_csv is not None else DEFAULT_SCENARIOS_CSV
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    df = generate_spice_scenarios(
        rows_per_zone=rows_per_zone,
        seed=seed,
        grid_path=grid_path,
        contract_path=contract_path,
    )
    validate_scenarios_df(df, contract_path=contract_path, expected_rows_per_zone=rows_per_zone)
    df.to_csv(csv_path, index=False)
    return csv_path


def _normalize_scenario_row(row: pd.Series) -> dict[str, Any]:
    """Convert a scenario DataFrame row into a clean native Python dict."""
    record: dict[str, Any] = {
        "scenario_id": str(row["scenario_id"]),
        "zone_id": str(row["zone_id"]),
        "scenario_label": str(row["scenario_label"]),
        "avg_elevation": float(row["avg_elevation"]),
        "elevation_variance": float(row["elevation_variance"]),
        "area_cells": int(row["area_cells"]),
        "favourable_terrain_pct": float(row["favourable_terrain_pct"]),
    }
    for feat in DYNAMIC_SCENARIO_FEATURES:
        record[feat] = float(row[feat])
    return record


def select_scenario_record(
    zone_id: str,
    scenario_id: str | None = None,
    scenarios_csv: Path | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Select one scenario record for `zone_id` by ID or deterministic seed."""
    if not isinstance(zone_id, str) or zone_id not in EXPECTED_ZONE_IDS:
        raise ValueError(f"Invalid zone_id '{zone_id}'. Expected one of {EXPECTED_ZONE_IDS}.")

    csv_path = Path(scenarios_csv) if scenarios_csv is not None else DEFAULT_SCENARIOS_CSV
    if not csv_path.exists():
        raise FileNotFoundError(f"Scenarios CSV not found: {csv_path}")

    df = pd.read_csv(csv_path)
    if TARGET_COLUMN in df.columns:
        raise ValueError(f"Scenarios CSV must not contain '{TARGET_COLUMN}' column.")

    if scenario_id is not None:
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise ValueError(f"Invalid scenario_id: {scenario_id!r}")
        matches = df[df["scenario_id"] == scenario_id]
        if matches.empty:
            raise ValueError(f"Scenario ID '{scenario_id}' not found in {csv_path}.")
        row = matches.iloc[0]
        if str(row["zone_id"]) != zone_id:
            raise ValueError(
                f"Scenario ID '{scenario_id}' belongs to zone '{row['zone_id']}', not '{zone_id}'."
            )
        return _normalize_scenario_row(row)

    subset = df[df["zone_id"] == zone_id]
    if subset.empty:
        raise ValueError(f"No scenario records found for zone '{zone_id}' in {csv_path}.")

    rng = random.Random(seed) if seed is not None else random.Random()
    chosen_idx = rng.randrange(len(subset))
    return _normalize_scenario_row(subset.iloc[chosen_idx])


def build_feature_row(scenario_record: dict[str, Any]) -> dict[str, Any]:
    """Extract the exact feature dictionary expected by `predict_spice_yield`."""
    row = {feat: scenario_record[feat] for feat in MODEL_FEATURES}
    row["area_cells"] = int(row["area_cells"])
    for feat in NUMERICAL_FEATURES:
        if feat != "area_cells":
            row[feat] = float(row[feat])
    return row


def run_scenario_prediction(
    zone_id: str,
    scenario_id: str | None = None,
    scenarios_csv: Path | None = None,
    model_path: Path | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Select a scenario for `zone_id` and run Random Forest yield prediction."""
    selected_scenario = select_scenario_record(
        zone_id=zone_id,
        scenario_id=scenario_id,
        scenarios_csv=scenarios_csv,
        seed=seed,
    )
    feature_row = build_feature_row(selected_scenario)
    resolved_model = Path(model_path) if model_path is not None else DEFAULT_MODEL_PATH
    predicted_yield = predict_spice_yield([feature_row], model_path=resolved_model)[0]

    return {
        "selected_zone_id": zone_id,
        "selected_scenario": selected_scenario,
        "predicted_spice_yield_tonnes_per_day": round(float(predicted_yield), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 500 spice extraction scenario records (E1-E5, no target) and run smoke prediction."
    )
    parser.add_argument("--output-csv", type=Path, default=None, help="Output scenarios CSV path")
    parser.add_argument("--rows-per-zone", type=int, default=100, help="Rows per zone (default: 100)")
    parser.add_argument("--seed", type=int, default=1042, help="Deterministic RNG seed (default: 1042)")
    parser.add_argument("--zone-id", type=str, default="E1", help="Zone ID for smoke prediction")
    args = parser.parse_args()

    csv_path = save_spice_scenarios(
        output_csv=args.output_csv,
        rows_per_zone=args.rows_per_zone,
        seed=args.seed,
    )
    smoke = run_scenario_prediction(
        zone_id=args.zone_id,
        scenarios_csv=csv_path,
        seed=args.seed,
    )
    summary = {
        "scenarios_csv": str(csv_path),
        "selected_zone_id": smoke["selected_zone_id"],
        "selected_scenario_id": smoke["selected_scenario"]["scenario_id"],
        "selected_scenario_label": smoke["selected_scenario"]["scenario_label"],
        "predicted_spice_yield_tonnes_per_day": smoke["predicted_spice_yield_tonnes_per_day"],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()