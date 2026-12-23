"""
Generate a synthetic spice-extraction dataset for Arrakis Pulse.

Inputs:
  data/raw/hero_grid.json        (or --grid)
  data/raw/climate_data.csv       (or --climate)

Output:
  data/processed/spice_extraction_dataset.csv (or --output)

IMPORTANT:
- Zone geography is copied from hero_grid.json.
- Temperature, wind_speed and moisture are sampled from the supplied Earth-desert
  analogue climate dataset.
- Spice density, deposit depth, sandstorm intensity, equipment efficiency,
  operating hours and spice_yield are synthetic simulation variables.
- spice_yield is generated from the transparent illustrative formula below.
  It is NOT measured Arrakis data.
"""

from pathlib import Path
import argparse
import json
import numpy as np
import pandas as pd

ZONE_IDS = ["E1", "E2", "E3", "E4", "E5"]
RECORDS_PER_ZONE = 2000
RANDOM_SEED = 42

STATIC_COLUMNS = [
    "avg_elevation",
    "elevation_variance",
    "area_cells",
    "favourable_terrain_pct",
]
NUMERIC_MODEL_FEATURES = [
    "avg_elevation",
    "elevation_variance",
    "area_cells",
    "favourable_terrain_pct",
    "spice_density",
    "deposit_depth",
    "temperature",
    "wind_speed",
    "moisture",
    "sandstorm_intensity",
    "equipment_efficiency",
    "operating_hours",
]
MODEL_FEATURES = ["zone_id"] + NUMERIC_MODEL_FEATURES
TARGET = "spice_yield"


def load_zones(grid_path: Path) -> dict:
    with grid_path.open("r", encoding="utf-8") as f:
        grid = json.load(f)

    zones = grid.get("zones", {})
    result = {}

    for zone_id in ZONE_IDS:
        if zone_id not in zones:
            raise ValueError(f"Missing extraction zone {zone_id} in {grid_path}")

        zone = zones[zone_id]
        if zone.get("type") != "extraction":
            raise ValueError(f"{zone_id} is not marked as an extraction zone")

        required = ["name"] + STATIC_COLUMNS
        missing = [key for key in required if key not in zone]
        if missing:
            raise ValueError(f"{zone_id} is missing grid fields: {missing}")

        result[zone_id] = {
            "zone_id": zone_id,
            "zone_name": zone["name"],
            **{key: zone[key] for key in STATIC_COLUMNS},
        }

    return result


def load_climate(climate_path: Path) -> pd.DataFrame:
    climate = pd.read_csv(climate_path)
    required = ["date", "temperature", "wind_speed", "moisture", "reference_region"]
    missing = [col for col in required if col not in climate.columns]
    if missing:
        raise ValueError(f"Climate CSV is missing columns: {missing}")

    climate = climate[required].copy()
    for col in ["temperature", "wind_speed", "moisture"]:
        climate[col] = pd.to_numeric(climate[col], errors="coerce")

    climate = climate.dropna(subset=["temperature", "wind_speed", "moisture"])
    if climate.empty:
        raise ValueError("No valid climate rows found.")
    if (climate[["temperature", "wind_speed", "moisture"]] < 0).any().any():
        raise ValueError("Climate values must be non-negative.")
    return climate.reset_index(drop=True)


def calculate_sandstorm_intensity(wind_speed, moisture, max_wind, rng):
    # A simple synthetic index in [0, 1], not a measured storm classification.
    wind_component = np.clip(wind_speed / max(max_wind, 1e-9), 0, 1)
    dryness_component = np.clip(1 - moisture / 100.0, 0, 1)
    noise = rng.normal(0, 0.035, size=len(wind_speed))
    return np.clip(0.75 * wind_component + 0.25 * dryness_component + noise, 0, 1)


def calculate_spice_yield(df: pd.DataFrame) -> pd.Series:
    """
    Illustrative synthetic tonnes/day model.

    yield = area capacity
            * resource factor
            * terrain factor
            * temperature factor
            * wind factor
            * moisture factor
            * storm factor
            * equipment efficiency
            * (operating hours / 12)

    Coefficients are simulation assumptions for a demo, not real-world constants.
    """
    area_capacity = df["area_cells"] * 0.12
    resource_factor = (
        (0.30 + 0.70 * df["spice_density"])
        * (0.65 + 0.35 * (df["deposit_depth"] / 8.0))
    )
    terrain_factor = 0.70 + 0.30 * df["favourable_terrain_pct"]

    # Extraction is assumed most suitable near 28 C, with gradual penalties away
    # from that illustrative operating temperature.
    temperature_factor = np.exp(-0.5 * ((df["temperature"] - 28.0) / 18.0) ** 2)
    wind_factor = np.exp(-np.maximum(df["wind_speed"] - 3.0, 0) / 15.0)
    moisture_factor = np.exp(-df["moisture"] / 130.0)
    storm_factor = 1.0 - 0.65 * df["sandstorm_intensity"]
    operating_factor = df["operating_hours"] / 12.0

    result = (
        area_capacity
        * resource_factor
        * terrain_factor
        * temperature_factor
        * wind_factor
        * moisture_factor
        * storm_factor
        * df["equipment_efficiency"]
        * operating_factor
    )
    return result.clip(lower=0).round(3)


def generate_dataset(grid_path: Path, climate_path: Path, output_path: Path):
    rng = np.random.default_rng(RANDOM_SEED)
    zones = load_zones(grid_path)
    climate = load_climate(climate_path)
    max_wind = float(climate["wind_speed"].max())

    records = []
    for zone_id in ZONE_IDS:
        zone = zones[zone_id]
        sampled = climate.iloc[
            rng.integers(0, len(climate), size=RECORDS_PER_ZONE)
        ].reset_index(drop=True)

        n = RECORDS_PER_ZONE
        frame = pd.DataFrame({
            "zone_id": [zone_id] * n,
            "zone_name": [zone["zone_name"]] * n,
            **{key: [zone[key]] * n for key in STATIC_COLUMNS},
            # Synthetic scenario variables (assumed ranges, not measured).
            "spice_density": rng.uniform(0.35, 0.95, n).round(4),
            "deposit_depth": rng.uniform(1.5, 8.0, n).round(3),
            "temperature": sampled["temperature"].to_numpy(),
            "wind_speed": sampled["wind_speed"].to_numpy(),
            "moisture": sampled["moisture"].to_numpy(),
            "equipment_efficiency": rng.uniform(0.65, 0.98, n).round(4),
            "operating_hours": rng.uniform(6.0, 16.0, n).round(2),
            # Metadata for traceability; not used as model features.
            "climate_date": sampled["date"].to_numpy(),
            "reference_region": sampled["reference_region"].to_numpy(),
        })

        frame["sandstorm_intensity"] = calculate_sandstorm_intensity(
            frame["wind_speed"].to_numpy(),
            frame["moisture"].to_numpy(),
            max_wind,
            rng,
        ).round(4)

        frame[TARGET] = calculate_spice_yield(frame)
        records.append(frame)

    dataset = pd.concat(records, ignore_index=True)

    # Keep agreed feature/target columns first, then provenance metadata.
    ordered = [
        "zone_id", "zone_name",
        "avg_elevation", "elevation_variance", "area_cells",
        "favourable_terrain_pct", "spice_density", "deposit_depth",
        "temperature", "wind_speed", "moisture", "sandstorm_intensity",
        "equipment_efficiency", "operating_hours", TARGET,
        "climate_date", "reference_region",
    ]
    dataset = dataset[ordered]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    dataset.to_csv(output_path, index=False)

    print(f"Saved: {output_path}")
    print(f"Rows: {len(dataset):,}")
    print(f"Rows per zone: {dataset.groupby('zone_id').size().to_dict()}")
    print(f"Columns: {len(dataset.columns)}")
    print(f"Missing values: {int(dataset.isna().sum().sum())}")
    print(f"spice_yield range (tonnes/day): "
          f"{dataset[TARGET].min():.3f} to {dataset[TARGET].max():.3f}")
    print("\nMean simulated yield by zone (tonnes/day):")
    print(dataset.groupby(["zone_id", "zone_name"])[TARGET].mean().round(3))


def main():
    parser = argparse.ArgumentParser(description="Generate Arrakis spice dataset.")
    parser.add_argument("--grid", default="data/raw/hero_grid.json")
    parser.add_argument("--climate", default="data/raw/climate_data.csv")
    parser.add_argument("--output", default="data/processed/spice_extraction_dataset.csv")
    args = parser.parse_args()

    generate_dataset(Path(args.grid), Path(args.climate), Path(args.output))


if __name__ == "__main__":
    main()
