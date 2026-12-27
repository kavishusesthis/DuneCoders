"""Water Management Dataset Preparation for Arrakis Pulse (ST3).

Generates 10,000 hybrid synthetic + real-world-grounded water management records
(2,000 per settlement S1-S5) anchored to Pranav's `data/raw/hero_grid.json`,
NASA POWER hyper-arid climate ranges, and WHO daily water consumption baselines.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GRID_PATH = REPO_ROOT / "data" / "raw" / "hero_grid.json"
DEFAULT_OUTPUT_CSV = REPO_ROOT / "data" / "processed" / "water_management_dataset.csv"
DEFAULT_SUMMARY_JSON = REPO_ROOT / "data" / "processed" / "water_dataset_summary.json"

CANONICAL_SETTLEMENT_IDS: tuple[str, ...] = ("S1", "S2", "S3", "S4", "S5")

DATASET_COLUMNS: list[str] = [
    "settlement_id",
    "settlement_name",
    "grid_x",
    "grid_y",
    "avg_elevation",
    "favourable_terrain_pct",
    "distance_from_base",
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
    "water_demand",
]

VALID_RANGES: dict[str, tuple[float, float]] = {
    "grid_x": (0, 49),
    "grid_y": (0, 49),
    "avg_elevation": (0.0, 1.0),
    "favourable_terrain_pct": (0.70, 1.0),
    "distance_from_base": (0.0, 71.0),
    "temperature": (18.0, 54.0),
    "wind_speed": (2.0, 75.0),
    "moisture": (0.05, 0.45),
    "solar_irradiance": (150.0, 1050.0),
    "sandstorm_intensity": (0.0, 1.0),
    "population": (350, 2500),
    "water_stock": (5000.0, 250000.0),
    "daily_consumption": (7000.0, 220000.0),
    "recycling_efficiency": (0.55, 0.95),
    "infrastructure_health": (0.50, 1.00),
    "water_demand": (8000.0, 350000.0),
}

EXPECTED_CORRELATION_SIGNS: dict[str, str] = {
    "population": "positive",
    "daily_consumption": "positive",
    "temperature": "positive",
    "sandstorm_intensity": "positive",
    "solar_irradiance": "positive",
    "moisture": "negative",
    "recycling_efficiency": "negative",
    "infrastructure_health": "negative",
}

# Subtle settlement-specific baselines grounded in geography/scale while keeping
# broad overlap across all S1-S5 settlements.
_SETTLEMENT_PROFILES: dict[str, dict[str, float]] = {
    "S1": {"pop_mean": 1520.0, "pop_std": 430.0, "temp_offset": 1.6, "wind_offset": 3.0, "storm_alpha": 1.7, "storm_beta": 3.5},
    "S2": {"pop_mean": 1380.0, "pop_std": 410.0, "temp_offset": 0.4, "wind_offset": 5.0, "storm_alpha": 1.6, "storm_beta": 3.7},
    "S3": {"pop_mean": 1240.0, "pop_std": 390.0, "temp_offset": 2.1, "wind_offset": 4.0, "storm_alpha": 1.9, "storm_beta": 3.3},
    "S4": {"pop_mean": 1460.0, "pop_std": 420.0, "temp_offset": -0.5, "wind_offset": 1.5, "storm_alpha": 1.5, "storm_beta": 3.8},
    "S5": {"pop_mean": 1650.0, "pop_std": 440.0, "temp_offset": -1.2, "wind_offset": -1.0, "storm_alpha": 1.4, "storm_beta": 4.0},
}


def load_settlement_metadata(grid_path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load S1-S5 settlement metadata and distance from BASE in hero_grid.json."""
    resolved_path = Path(grid_path) if grid_path is not None else DEFAULT_GRID_PATH
    if not resolved_path.exists():
        raise FileNotFoundError(f"Grid file not found: {resolved_path}")

    with resolved_path.open("r", encoding="utf-8") as fh:
        grid_data = json.load(fh)

    facilities = grid_data.get("facilities", {})
    if "BASE" not in facilities:
        raise ValueError("Missing 'BASE' facility in hero_grid.json")
    base = facilities["BASE"]
    bx, by = int(base["anchor"][0]), int(base["anchor"][1])

    zones = grid_data.get("zones", {})
    metadata: dict[str, dict[str, Any]] = {}
    for sid in CANONICAL_SETTLEMENT_IDS:
        if sid not in zones:
            raise ValueError(f"Missing settlement '{sid}' in hero_grid.json")
        zone = zones[sid]
        ax, ay = int(zone["anchor"][0]), int(zone["anchor"][1])
        dist = round(math.hypot(ax - bx, ay - by), 4)
        metadata[sid] = {
            "settlement_id": sid,
            "settlement_name": str(zone["name"]),
            "grid_x": ax,
            "grid_y": ay,
            "avg_elevation": float(zone["avg_elevation"]),
            "favourable_terrain_pct": float(zone["favourable_terrain_pct"]),
            "elevation_variance": float(zone.get("elevation_variance", 0.0)),
            "area_cells": int(zone.get("area_cells", 0)),
            "distance_from_base": dist,
            "base_anchor": [bx, by],
            "base_name": str(base.get("name", "Arrakeen Command")),
        }
    return metadata


def generate_water_dataset(
    grid_path: Path | None = None,
    rows_per_settlement: int = 2000,
    seed: int = 42,
    use_sandstorm_bridge: bool = True,
) -> pd.DataFrame:
    """Generate hybrid NASA POWER + WHO water management records across S1-S5."""
    if rows_per_settlement < 1:
        raise ValueError("rows_per_settlement must be >= 1")

    settlements = load_settlement_metadata(grid_path)
    rng = np.random.default_rng(seed)
    frames: list[pd.DataFrame] = []

    for sid in CANONICAL_SETTLEMENT_IDS:
        meta = settlements[sid]
        profile = _SETTLEMENT_PROFILES[sid]
        n = rows_per_settlement

        # 1. Environmental features grounded in NASA POWER hyper-arid climate ranges
        # Elevation creates mild adiabatic cooling; Erg settlements run slightly hotter.
        elev_cooling = (meta["avg_elevation"] - 0.50) * 8.0
        base_temp = rng.normal(loc=36.5 + profile["temp_offset"] - elev_cooling, scale=6.8, size=n)
        temperature = np.clip(base_temp, 18.0, 54.0)

        # Moisture (0.05-0.45): inversely influenced by extreme heat, plus natural variance
        temp_norm = (temperature - 18.0) / 36.0
        moisture_raw = 0.29 - 0.12 * temp_norm + rng.normal(0.0, 0.065, size=n)
        moisture = np.clip(moisture_raw, 0.05, 0.45)

        # Sandstorm wind prior (km/h) -> bridged through sandstorm_model.joblib (0-1)
        wind_prior = np.clip(
            14.0
            + profile["wind_offset"]
            + 34.0 * rng.beta(profile["storm_alpha"], profile["storm_beta"], size=n)
            + rng.normal(0.0, 8.5, size=n),
            2.0,
            75.0,
        )

        sandstorm_intensity = None
        if use_sandstorm_bridge:
            try:
                from src.analytics.water_sandstorm_bridge import predict_water_sandstorm_intensities

                storm_rows = [
                    {
                        "settlement_id": sid,
                        "temperature": float(temperature[i]),
                        "wind_speed": float(wind_prior[i]),
                        "moisture": float(moisture[i]),
                    }
                    for i in range(n)
                ]
                bridged = predict_water_sandstorm_intensities(storm_rows, wind_kmh_to_ms=True)
                sandstorm_intensity = np.clip(np.asarray(bridged, dtype=float), 0.0, 1.0)
            except (ImportError, FileNotFoundError, OSError, ValueError):
                sandstorm_intensity = None

        if sandstorm_intensity is None:
            sandstorm_intensity = np.clip(
                rng.beta(profile["storm_alpha"], profile["storm_beta"], size=n),
                0.0,
                1.0,
            )

        wind_raw = 14.0 + profile["wind_offset"] + 34.0 * sandstorm_intensity + rng.normal(0.0, 8.5, size=n)
        wind_speed = np.clip(wind_raw, 2.0, 75.0)

        # Solar irradiance (150-1050 W/m^2): higher on hotter clear days, slightly attenuated by dust
        solar_raw = 520.0 + 340.0 * temp_norm - 130.0 * sandstorm_intensity + rng.normal(0.0, 110.0, size=n)
        solar_irradiance = np.clip(solar_raw, 150.0, 1050.0)

        # 2. Operational & WHO baseline features
        pop_raw = rng.normal(loc=profile["pop_mean"], scale=profile["pop_std"], size=n)
        population = np.clip(np.rint(pop_raw), 350, 2500).astype(int)

        # WHO daily water baseline: 20-100 L/person/day, responsive to climate & recovery
        per_capita_liters = np.clip(
            rng.uniform(24.0, 92.0, size=n) + 8.0 * temp_norm + rng.normal(0.0, 4.0, size=n),
            20.0,
            100.0,
        )
        daily_consumption = np.clip(population * per_capita_liters, 7000.0, 220000.0)

        # Stillsuit & vapor recovery efficiency (0.55-0.95)
        terrain_bonus = (meta["favourable_terrain_pct"] - 0.75) * 0.12
        recycling_efficiency = np.clip(
            rng.uniform(0.57, 0.93, size=n) + terrain_bonus + rng.normal(0.0, 0.02, size=n),
            0.55,
            0.95,
        )

        # Cistern & pipe integrity (0.50-1.00); severe sandstorms slightly wear infrastructure
        infrastructure_health = np.clip(
            rng.uniform(0.55, 0.98, size=n) - 0.08 * sandstorm_intensity + rng.normal(0.0, 0.03, size=n),
            0.50,
            1.00,
        )

        # Reservoir water stock (5,000-250,000 L): ~0.8 to 2.8 days of buffer around consumption
        buffer_days = rng.uniform(0.65, 2.65, size=n)
        water_stock = np.clip(
            daily_consumption * buffer_days + rng.normal(0.0, 6000.0, size=n),
            5000.0,
            250000.0,
        )

        # 3. Target: water_demand (liters/day)
        # Driven by WHO baseline consumption + thermal/solar/sandstorm load
        # reduced by ambient moisture, recycling recovery, and infrastructure health.
        thermal_stress = np.maximum(0.0, temperature - 22.0) / 32.0
        solar_stress = (solar_irradiance - 150.0) / 900.0
        moisture_relief = (moisture - 0.05) / 0.40
        recycling_gain = (recycling_efficiency - 0.55) / 0.40
        infra_gain = (infrastructure_health - 0.50) / 0.50

        climate_multiplier = (
            1.0
            + 0.18 * thermal_stress
            + 0.10 * solar_stress
            + 0.18 * sandstorm_intensity
            + 0.03 * (wind_speed / 75.0)
            - 0.11 * moisture_relief
        )
        efficiency_multiplier = (1.0 - 0.20 * recycling_gain) * (1.0 + 0.16 * (1.0 - infra_gain))

        # Additive environmental + operational + static-grid overhead so climate and recovery
        # signals remain clearly learnable across all population sizes.
        additive_drivers = (
            14500.0 * thermal_stress
            + 9500.0 * solar_stress
            + 18500.0 * sandstorm_intensity
            - 11500.0 * moisture_relief
            - 22000.0 * recycling_gain
            - 19500.0 * infra_gain
            + 4000.0 * (1.0 - meta["favourable_terrain_pct"])
            + 110.0 * meta["distance_from_base"]
            + 2000.0 * (0.55 - meta["avg_elevation"])
        )

        raw_demand = daily_consumption * climate_multiplier * efficiency_multiplier + additive_drivers
        noise_mult = rng.normal(1.0, 0.018, size=n)
        noise_add = rng.normal(0.0, 800.0, size=n)
        water_demand = np.clip(raw_demand * noise_mult + noise_add, 8000.0, 350000.0)

        df_zone = pd.DataFrame(
            {
                "settlement_id": sid,
                "settlement_name": meta["settlement_name"],
                "grid_x": np.full(n, meta["grid_x"], dtype=int),
                "grid_y": np.full(n, meta["grid_y"], dtype=int),
                "avg_elevation": np.round(np.full(n, meta["avg_elevation"], dtype=float), 4),
                "favourable_terrain_pct": np.round(np.full(n, meta["favourable_terrain_pct"], dtype=float), 4),
                "distance_from_base": np.round(np.full(n, meta["distance_from_base"], dtype=float), 4),
                "temperature": np.round(temperature, 2),
                "wind_speed": np.round(wind_speed, 2),
                "moisture": np.round(moisture, 4),
                "solar_irradiance": np.round(solar_irradiance, 2),
                "sandstorm_intensity": np.round(sandstorm_intensity, 4),
                "population": population,
                "water_stock": np.round(water_stock, 2),
                "daily_consumption": np.round(daily_consumption, 2),
                "recycling_efficiency": np.round(recycling_efficiency, 4),
                "infrastructure_health": np.round(infrastructure_health, 4),
                "water_demand": np.round(water_demand, 2),
            }
        )
        frames.append(df_zone)

    dataset = pd.concat(frames, ignore_index=True)
    return dataset[DATASET_COLUMNS]


def validate_water_dataset(df: pd.DataFrame, expected_rows_per_settlement: int | None = None) -> dict[str, Any]:
    """Validate dataset schema, completeness, valid bounds, and feature-target correlation signs."""
    if list(df.columns) != DATASET_COLUMNS:
        raise ValueError(f"Column mismatch: expected {DATASET_COLUMNS}, got {list(df.columns)}")
    if df.isna().any().any():
        raise ValueError("Dataset contains NaN/null values")
    if df.duplicated().any():
        raise ValueError("Dataset contains duplicate rows")

    counts = df["settlement_id"].value_counts().to_dict()
    for sid in CANONICAL_SETTLEMENT_IDS:
        if sid not in counts:
            raise ValueError(f"Missing settlement_id {sid}")
        if expected_rows_per_settlement is not None and counts[sid] != expected_rows_per_settlement:
            raise ValueError(f"Expected {expected_rows_per_settlement} rows for {sid}, got {counts[sid]}")

    for col, (low, high) in VALID_RANGES.items():
        col_min = float(df[col].min())
        col_max = float(df[col].max())
        if col_min < low or col_max > high:
            raise ValueError(f"Column '{col}' out of range [{low}, {high}]: got [{col_min}, {col_max}]")

    numeric_cols = [c for c in DATASET_COLUMNS if c not in ("settlement_id", "settlement_name")]
    correlations: dict[str, float] = {}
    for col in numeric_cols:
        if col == "water_demand":
            continue
        std_val = float(df[col].std())
        if std_val == 0.0:
            correlations[col] = 0.0
        else:
            correlations[col] = round(float(df[col].corr(df["water_demand"])), 6)

    correlation_checks: dict[str, dict[str, Any]] = {}
    for feature, expected_sign in EXPECTED_CORRELATION_SIGNS.items():
        corr_val = correlations[feature]
        passed = corr_val > 0.0 if expected_sign == "positive" else corr_val < 0.0
        correlation_checks[feature] = {
            "expected_sign": expected_sign,
            "pearson_r": corr_val,
            "passed": passed,
        }
        if not passed:
            raise ValueError(
                f"Correlation check failed for '{feature}': expected {expected_sign}, got {corr_val}"
            )

    return {
        "rows_per_settlement": {sid: int(counts[sid]) for sid in CANONICAL_SETTLEMENT_IDS},
        "correlations": correlations,
        "correlation_checks": correlation_checks,
    }


def save_water_dataset(
    output_csv: Path | None = None,
    summary_json: Path | None = None,
    grid_path: Path | None = None,
    rows_per_settlement: int = 2000,
    seed: int = 42,
    use_sandstorm_bridge: bool = True,
) -> tuple[Path, Path]:
    """Generate, validate, and save the water management CSV and summary JSON."""
    csv_path = Path(output_csv) if output_csv is not None else DEFAULT_OUTPUT_CSV
    json_path = Path(summary_json) if summary_json is not None else DEFAULT_SUMMARY_JSON

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    settlements = load_settlement_metadata(grid_path)
    df = generate_water_dataset(
        grid_path=grid_path,
        rows_per_settlement=rows_per_settlement,
        seed=seed,
        use_sandstorm_bridge=use_sandstorm_bridge,
    )
    validation = validate_water_dataset(df, expected_rows_per_settlement=rows_per_settlement)

    df.to_csv(csv_path, index=False)

    numeric_cols = [c for c in DATASET_COLUMNS if c not in ("settlement_id", "settlement_name")]
    numeric_stats = {
        col: {
            "min": round(float(df[col].min()), 4),
            "max": round(float(df[col].max()), 4),
            "mean": round(float(df[col].mean()), 4),
            "std": round(float(df[col].std()), 4),
        }
        for col in numeric_cols
    }

    summary_payload: dict[str, Any] = {
        "dataset_file": str(csv_path),
        "grid_source": str(Path(grid_path) if grid_path is not None else DEFAULT_GRID_PATH),
        "seed": seed,
        "use_sandstorm_bridge": use_sandstorm_bridge,
        "total_rows": int(len(df)),
        "column_count": len(DATASET_COLUMNS),
        "columns": DATASET_COLUMNS,
        "rows_per_settlement": validation["rows_per_settlement"],
        "settlements": settlements,
        "reference_parameters": {
            "nasa_power_arid_climate": {
                "temperature_c": [18.0, 54.0],
                "wind_speed_kmh": [2.0, 75.0],
                "moisture_ratio": [0.05, 0.45],
                "solar_irradiance_wm2": [150.0, 1050.0],
                "note": "Grounded in hyper-arid desert diurnal/seasonal bounds (Sahara/Arabian Peninsula NASA POWER ranges).",
            },
            "who_water_baselines": {
                "per_capita_liters_per_day": [20.0, 100.0],
                "settlement_population_range": [350, 2500],
                "note": "WHO 20 L/p/d minimum survival to 100 L/p/d optimal civic supply, adjusted by thermal load, evaporation, stillsuit recycling, and cistern health.",
            },
        },
        "numeric_stats": numeric_stats,
        "pearson_correlations_with_water_demand": validation["correlations"],
        "correlation_checks": validation["correlation_checks"],
        "null_count": int(df.isna().sum().sum()),
        "duplicate_rows": int(df.duplicated().sum()),
    }

    with json_path.open("w", encoding="utf-8") as fh:
        json.dump(summary_payload, fh, indent=2)

    return csv_path, json_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 10,000 hybrid water management records (S1-S5) grounded in hero_grid.json."
    )
    parser.add_argument("--grid-path", type=Path, default=None, help="Path to hero_grid.json")
    parser.add_argument("--output-csv", type=Path, default=None, help="Output CSV path")
    parser.add_argument("--summary-json", type=Path, default=None, help="Output summary JSON path")
    parser.add_argument("--rows-per-settlement", type=int, default=2000, help="Rows per settlement (default: 2000)")
    parser.add_argument("--seed", type=int, default=42, help="Random seed (default: 42)")
    parser.add_argument(
        "--no-sandstorm-bridge",
        action="store_true",
        help="Disable sandstorm_model.joblib bridging and fall back to Beta sampling.",
    )
    args = parser.parse_args()

    csv_path, json_path = save_water_dataset(
        output_csv=args.output_csv,
        summary_json=args.summary_json,
        grid_path=args.grid_path,
        rows_per_settlement=args.rows_per_settlement,
        seed=args.seed,
        use_sandstorm_bridge=not args.no_sandstorm_bridge,
    )
    print(f"Generated water management dataset: {csv_path}")
    print(f"Generated dataset summary: {json_path}")


if __name__ == "__main__":
    main()

