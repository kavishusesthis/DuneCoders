"""Water Simulation Scenario Records (500 rows, no target) & Predictor (ST6).

Generates 500 deterministic scenario records (100 per settlement S1-S5) across
five operational regimes (nominal, heatwave, sandstorm, drought_low_stock,
high_recovery) strictly without a `water_demand` target column, and integrates
ST4's Random Forest demand predictor with ST5's water distribution optimizer.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
from typing import Any

import numpy as np
import pandas as pd

from src.analytics.water_model import (
    CANONICAL_SETTLEMENT_IDS,
    DEFAULT_GRID_PATH,
    DEFAULT_MODEL_PATH,
    DYNAMIC_SCENARIO_FEATURES,
    FEATURE_METADATA,
    _load_static_grid_lookup,
    build_feature_row,
    predict_water_demand,
)
from src.optimization.water_optimizer import optimize_water_distribution

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCENARIOS_CSV = REPO_ROOT / "data" / "processed" / "water_simulation_scenarios.csv"
DEFAULT_CONTRACT_PATH = REPO_ROOT / "data" / "processed" / "water_input_contract.json"

SCENARIO_LABELS: tuple[str, ...] = (
    "nominal",
    "heatwave",
    "sandstorm",
    "drought_low_stock",
    "high_recovery",
)

SCENARIO_COLUMNS: list[str] = [
    "scenario_id",
    "settlement_id",
    "scenario_label",
    *DYNAMIC_SCENARIO_FEATURES,
]


def _load_feature_bounds(contract_path: Path | None = None) -> dict[str, tuple[float, float]]:
    """Load valid min/max bounds for dynamic features from water_input_contract.json or FEATURE_METADATA."""
    resolved_contract = Path(contract_path) if contract_path is not None else DEFAULT_CONTRACT_PATH
    if resolved_contract.exists():
        with resolved_contract.open("r", encoding="utf-8") as fh:
            contract = json.load(fh)
        features_meta = contract.get("features", {})
        if all(feat in features_meta for feat in DYNAMIC_SCENARIO_FEATURES):
            return {
                feat: (float(features_meta[feat]["min"]), float(features_meta[feat]["max"]))
                for feat in DYNAMIC_SCENARIO_FEATURES
            }
    return {
        feat: (float(FEATURE_METADATA[feat]["min"]), float(FEATURE_METADATA[feat]["max"]))
        for feat in DYNAMIC_SCENARIO_FEATURES
    }


def _sample_regime_features(
    rng: np.random.Generator,
    settlement_idx: int,
    label: str,
    bounds: dict[str, tuple[float, float]],
) -> dict[str, int | float]:
    """Sample one realistic scenario row for a given operational regime within contract bounds."""
    # Mild settlement-specific variation across S1-S5
    pop_centers = (1520.0, 1380.0, 1240.0, 1460.0, 1650.0)
    temp_offsets = (1.2, 0.3, 1.6, -0.4, -0.9)

    pop_center = pop_centers[settlement_idx]
    temp_offset = temp_offsets[settlement_idx]

    if label == "nominal":
        temperature = rng.normal(33.0 + temp_offset, 3.5)
        sandstorm_intensity = rng.beta(1.6, 5.0)
        wind_speed = 14.0 + 22.0 * sandstorm_intensity + rng.normal(0.0, 4.5)
        moisture = rng.uniform(0.18, 0.34)
        solar_irradiance = rng.normal(620.0, 95.0)
        population = int(np.rint(rng.normal(pop_center, 310.0)))
        per_capita = rng.uniform(42.0, 68.0)
        daily_consumption = population * per_capita
        water_stock = daily_consumption * rng.uniform(1.25, 2.25)
        recycling_efficiency = rng.uniform(0.72, 0.86)
        infrastructure_health = rng.uniform(0.76, 0.94)
    elif label == "heatwave":
        temperature = rng.uniform(43.0, 53.5) + max(0.0, temp_offset * 0.5)
        sandstorm_intensity = rng.beta(1.5, 4.5)
        wind_speed = rng.uniform(10.0, 34.0)
        moisture = rng.uniform(0.05, 0.16)
        solar_irradiance = rng.uniform(800.0, 1045.0)
        population = int(np.rint(rng.normal(pop_center, 340.0)))
        per_capita = rng.uniform(62.0, 95.0)
        daily_consumption = population * per_capita
        water_stock = daily_consumption * rng.uniform(0.75, 1.65)
        recycling_efficiency = rng.uniform(0.62, 0.82)
        infrastructure_health = rng.uniform(0.65, 0.90)
    elif label == "sandstorm":
        temperature = rng.uniform(28.0, 44.0)
        sandstorm_intensity = rng.uniform(0.65, 0.99)
        wind_speed = 42.0 + 28.0 * sandstorm_intensity + rng.normal(0.0, 4.0)
        moisture = rng.uniform(0.06, 0.22)
        solar_irradiance = rng.uniform(180.0, 520.0)
        population = int(np.rint(rng.normal(pop_center, 320.0)))
        per_capita = rng.uniform(50.0, 82.0)
        daily_consumption = population * per_capita
        water_stock = daily_consumption * rng.uniform(0.80, 1.75)
        recycling_efficiency = rng.uniform(0.58, 0.78)
        infrastructure_health = rng.uniform(0.51, 0.78)
    elif label == "drought_low_stock":
        temperature = rng.uniform(37.0, 50.0)
        sandstorm_intensity = rng.uniform(0.15, 0.55)
        wind_speed = rng.uniform(12.0, 42.0)
        moisture = rng.uniform(0.05, 0.14)
        solar_irradiance = rng.uniform(700.0, 990.0)
        population = int(np.rint(rng.normal(pop_center + 120.0, 300.0)))
        per_capita = rng.uniform(55.0, 88.0)
        daily_consumption = population * per_capita
        water_stock = daily_consumption * rng.uniform(0.20, 0.65)
        recycling_efficiency = rng.uniform(0.56, 0.74)
        infrastructure_health = rng.uniform(0.52, 0.76)
    elif label == "high_recovery":
        temperature = rng.uniform(19.5, 31.5)
        sandstorm_intensity = rng.uniform(0.0, 0.15)
        wind_speed = rng.uniform(4.0, 20.0)
        moisture = rng.uniform(0.28, 0.44)
        solar_irradiance = rng.uniform(320.0, 680.0)
        population = int(np.rint(rng.normal(pop_center - 80.0, 300.0)))
        per_capita = rng.uniform(28.0, 54.0)
        daily_consumption = population * per_capita
        water_stock = daily_consumption * rng.uniform(1.80, 3.00)
        recycling_efficiency = rng.uniform(0.85, 0.95)
        infrastructure_health = rng.uniform(0.88, 1.00)
    else:
        raise ValueError(f"Unsupported scenario_label: {label!r}")

    raw_values: dict[str, float] = {
        "temperature": float(temperature),
        "wind_speed": float(wind_speed),
        "moisture": float(moisture),
        "solar_irradiance": float(solar_irradiance),
        "sandstorm_intensity": float(sandstorm_intensity),
        "population": float(population),
        "water_stock": float(water_stock),
        "daily_consumption": float(daily_consumption),
        "recycling_efficiency": float(recycling_efficiency),
        "infrastructure_health": float(infrastructure_health),
    }

    clipped: dict[str, int | float] = {}
    for feat in DYNAMIC_SCENARIO_FEATURES:
        low, high = bounds[feat]
        val = min(high, max(low, raw_values[feat]))
        if feat == "population":
            clipped[feat] = int(round(val))
        elif feat in ("moisture", "sandstorm_intensity", "recycling_efficiency", "infrastructure_health"):
            clipped[feat] = round(float(val), 4)
        else:
            clipped[feat] = round(float(val), 2)
    return clipped


def generate_water_scenarios(
    rows_per_settlement: int = 100,
    seed: int = 1042,
) -> pd.DataFrame:
    """Generate deterministic water simulation scenario records (NO target column).

    Produces `rows_per_settlement` records for each canonical settlement S1-S5
    (500 rows total by default) with exact 13-column schema and zero `water_demand`.
    """
    if isinstance(rows_per_settlement, bool) or not isinstance(rows_per_settlement, int) or rows_per_settlement < 1:
        raise ValueError("rows_per_settlement must be a positive integer.")

    bounds = _load_feature_bounds()
    rng = np.random.default_rng(seed)

    records: list[dict[str, Any]] = []
    counter = 1
    for s_idx, sid in enumerate(CANONICAL_SETTLEMENT_IDS):
        # Balanced distribution across the 5 scenario labels
        labels = [SCENARIO_LABELS[i % len(SCENARIO_LABELS)] for i in range(rows_per_settlement)]
        rng.shuffle(labels)
        for label in labels:
            sampled = _sample_regime_features(rng, s_idx, label, bounds)
            row: dict[str, Any] = {
                "scenario_id": f"W{counter:03d}",
                "settlement_id": sid,
                "scenario_label": label,
                **sampled,
            }
            records.append(row)
            counter += 1

    df = pd.DataFrame(records, columns=SCENARIO_COLUMNS)
    
    try:
        storm_rows = [
            {
                "settlement_id": r["settlement_id"],
                "temperature": r["temperature"],
                "wind_speed": r["wind_speed"],
                "moisture": r["moisture"],
            }
            for r in records
        ]
        predicted_storm = predict_water_sandstorm_intensities(
            storm_rows,
            wind_kmh_to_ms=wind_kmh_to_ms,
        )
        low, high = bounds["sandstorm_intensity"]
        df["sandstorm_intensity"] = [
            round(min(high, max(low, val)), 4) for val in predicted_storm
        ]
    except (FileNotFoundError, OSError, ValueError):
        pass
        
    assert "water_demand" not in df.columns
    return df


def validate_scenarios_df(df: pd.DataFrame) -> None:
    """Validate schema, bounds, completeness, and strict absence of `water_demand`."""
    if "water_demand" in df.columns:
        raise ValueError("water_simulation_scenarios must NOT contain 'water_demand' column.")
    if list(df.columns) != SCENARIO_COLUMNS:
        raise ValueError(f"Column mismatch: expected {SCENARIO_COLUMNS}, got {list(df.columns)}")
    if df.isna().any().any():
        raise ValueError("Scenario DataFrame contains NaN/null values.")
    if df["scenario_id"].duplicated().any():
        raise ValueError("Duplicate scenario_id values found.")
    if not set(df["settlement_id"]).issubset(set(CANONICAL_SETTLEMENT_IDS)):
        raise ValueError("Invalid settlement_id found in scenarios.")
    if not set(df["scenario_label"]).issubset(set(SCENARIO_LABELS)):
        raise ValueError("Invalid scenario_label found in scenarios.")

    bounds = _load_feature_bounds()
    for feat, (low, high) in bounds.items():
        col_min = float(df[feat].min())
        col_max = float(df[feat].max())
        if col_min < low or col_max > high:
            raise ValueError(
                f"Feature '{feat}' out of contract bounds [{low}, {high}]: got [{col_min}, {col_max}]"
            )


def save_water_scenarios(
    output_csv: Path | None = None,
    rows_per_settlement: int = 100,
    seed: int = 1042,
) -> Path:
    """Generate, validate, and save the simulation scenarios CSV (no target column)."""
    csv_path = Path(output_csv) if output_csv is not None else DEFAULT_SCENARIOS_CSV
    csv_path.parent.mkdir(parents=True, exist_ok=True)

    df = generate_water_scenarios(rows_per_settlement=rows_per_settlement, seed=seed)
    validate_scenarios_df(df)
    df.to_csv(csv_path, index=False)
    return csv_path


def _normalize_scenario_row(row: pd.Series) -> dict[str, Any]:
    """Convert a scenario DataFrame row into a clean native Python dict."""
    record: dict[str, Any] = {
        "scenario_id": str(row["scenario_id"]),
        "settlement_id": str(row["settlement_id"]),
        "scenario_label": str(row["scenario_label"]),
    }
    for feat in DYNAMIC_SCENARIO_FEATURES:
        if feat == "population":
            record[feat] = int(row[feat])
        else:
            record[feat] = float(row[feat])
    return record


def select_scenario_record(
    settlement_id: str,
    scenario_id: str | None = None,
    scenarios_csv: Path | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Select one scenario record for `settlement_id` by ID or deterministic seed.

    Validates `settlement_id in {"S1".."S5"}`. If `scenario_id` is supplied, validates
    that it exists in `scenarios_csv` AND belongs to `settlement_id` (else `ValueError`).
    """
    if not isinstance(settlement_id, str) or settlement_id not in CANONICAL_SETTLEMENT_IDS:
        raise ValueError(
            f"Invalid settlement_id '{settlement_id}'. Expected one of {CANONICAL_SETTLEMENT_IDS}."
        )

    csv_path = Path(scenarios_csv) if scenarios_csv is not None else DEFAULT_SCENARIOS_CSV
    if not csv_path.exists():
        raise FileNotFoundError(f"Scenarios CSV not found: {csv_path}")

    df = pd.read_csv(csv_path)
    if "water_demand" in df.columns:
        raise ValueError("Scenarios CSV must not contain 'water_demand' column.")

    if scenario_id is not None:
        if not isinstance(scenario_id, str) or not scenario_id.strip():
            raise ValueError(f"Invalid scenario_id: {scenario_id!r}")
        matches = df[df["scenario_id"] == scenario_id]
        if matches.empty:
            raise ValueError(f"Scenario ID '{scenario_id}' not found in {csv_path}.")
        row = matches.iloc[0]
        if str(row["settlement_id"]) != settlement_id:
            raise ValueError(
                f"Scenario ID '{scenario_id}' belongs to settlement '{row['settlement_id']}', "
                f"not '{settlement_id}'."
            )
        return _normalize_scenario_row(row)

    subset = df[df["settlement_id"] == settlement_id]
    if subset.empty:
        raise ValueError(f"No scenario records found for settlement '{settlement_id}' in {csv_path}.")

    rng = random.Random(seed) if seed is not None else random.Random()
    chosen_idx = rng.randrange(len(subset))
    return _normalize_scenario_row(subset.iloc[chosen_idx])


def _load_settlement_metadata_entry(
    settlement_id: str,
    grid_path: Path | None = None,
) -> dict[str, Any]:
    """Build rich settlement metadata dict from hero_grid.json for the selected settlement."""
    static_lookup = _load_static_grid_lookup(grid_path)
    entry = dict(static_lookup[settlement_id])

    resolved_grid = Path(grid_path) if grid_path is not None else DEFAULT_GRID_PATH
    with resolved_grid.open("r", encoding="utf-8") as fh:
        grid_data = json.load(fh)
    zone = grid_data["zones"][settlement_id]
    entry["area_cells"] = int(zone.get("area_cells", 0))
    entry["elevation_variance"] = float(zone.get("elevation_variance", 0.0))
    return entry


def run_scenario_prediction(
    settlement_id: str,
    scenario_id: str | None = None,
    total_available_reserves: float = 250000.0,
    scenarios_csv: Path | None = None,
    model_path: Path | None = None,
    grid_path: Path | None = None,
    seed: int | None = None,
) -> dict[str, Any]:
    """Run end-to-end scenario selection, RF water demand prediction, and network optimization.

    Evaluates all five canonical settlements (S1-S5) together by pairing the
    selected settlement scenario with deterministic companion scenario snapshots
    for the remaining four settlements.
    """
    selected_scenario = select_scenario_record(
        settlement_id=settlement_id,
        scenario_id=scenario_id,
        scenarios_csv=scenarios_csv,
        seed=seed,
    )

    static_lookup = _load_static_grid_lookup(grid_path)
    settlement_metadata = _load_settlement_metadata_entry(settlement_id, grid_path=grid_path)

    network_scenarios: dict[str, dict[str, Any]] = {}
    companion_offset = 1
    for sid in CANONICAL_SETTLEMENT_IDS:
        if sid == settlement_id:
            network_scenarios[sid] = selected_scenario
        else:
            companion_seed = (seed + companion_offset) if seed is not None else None
            companion_offset += 1
            network_scenarios[sid] = select_scenario_record(
                settlement_id=sid,
                scenario_id=None,
                scenarios_csv=scenarios_csv,
                seed=companion_seed,
            )

    feature_rows = [
        build_feature_row(sid, network_scenarios[sid], grid_path=grid_path)
        for sid in CANONICAL_SETTLEMENT_IDS
    ]
    resolved_model = Path(model_path) if model_path is not None else DEFAULT_MODEL_PATH
    predicted_list = predict_water_demand(feature_rows, model_path=resolved_model)

    network_predictions: dict[str, float] = {
        sid: round(float(pred), 2)
        for sid, pred in zip(CANONICAL_SETTLEMENT_IDS, predicted_list)
    }

    settlement_states = [
        {
            "settlement_id": sid,
            "settlement_name": static_lookup[sid]["settlement_name"],
            "predicted_demand": network_predictions[sid],
            "water_stock": float(network_scenarios[sid]["water_stock"]),
            "population": int(network_scenarios[sid]["population"]),
        }
        for sid in CANONICAL_SETTLEMENT_IDS
    ]

    optimization = optimize_water_distribution(
        settlement_states=settlement_states,
        total_available_reserves=total_available_reserves,
    )

    selected_allocation = next(
        alloc for alloc in optimization["allocations"] if alloc["settlement_id"] == settlement_id
    )

    return {
        "selected_settlement_id": settlement_id,
        "selected_scenario": selected_scenario,
        "settlement_metadata": settlement_metadata,
        "predicted_water_demand": network_predictions[settlement_id],
        "network_predictions": network_predictions,
        "optimization": optimization,
        "selected_allocation": selected_allocation,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate 500 water simulation scenario records (S1-S5, no target) and run smoke prediction."
    )
    parser.add_argument("--output-csv", type=Path, default=None, help="Output scenarios CSV path")
    parser.add_argument("--rows-per-settlement", type=int, default=100, help="Rows per settlement (default: 100)")
    parser.add_argument("--seed", type=int, default=1042, help="Deterministic RNG seed (default: 1042)")
    parser.add_argument("--settlement-id", type=str, default="S1", help="Settlement ID for smoke prediction")
    parser.add_argument("--reserves", type=float, default=250000.0, help="Total available reserves (Liters)")
    args = parser.parse_args()

    csv_path = save_water_scenarios(
        output_csv=args.output_csv,
        rows_per_settlement=args.rows_per_settlement,
        seed=args.seed,
    )
    smoke = run_scenario_prediction(
        settlement_id=args.settlement_id,
        total_available_reserves=args.reserves,
        scenarios_csv=csv_path,
        seed=args.seed,
    )
    summary = {
        "scenarios_csv": str(csv_path),
        "selected_settlement_id": smoke["selected_settlement_id"],
        "selected_scenario_id": smoke["selected_scenario"]["scenario_id"],
        "selected_scenario_label": smoke["selected_scenario"]["scenario_label"],
        "predicted_water_demand": smoke["predicted_water_demand"],
        "allocated_liters": smoke["selected_allocation"]["allocated_liters"],
        "allocation_status": smoke["selected_allocation"]["status"],
        "overall_network_status": smoke["optimization"]["summary"]["overall_status"],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
