"""Generate independent synthetic sandstorm training data.

This is a transparent scenario simulator, not measured Arrakis weather.
The target is generated from a separate environmental severity model:
wind stress (non-linear), dryness, heat contribution, and persistence-like
scenario variation. The old Spice formula is not used.
"""
from pathlib import Path
import argparse
import json
import numpy as np
import pandas as pd

ZONE_IDS = ["E1", "E2", "E3", "E4", "E5"]
ROWS_PER_ZONE = 2000
SEED = 20261227

def load_zones(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    zones = data.get("zones", {})
    out = {}
    for zid in ZONE_IDS:
        z = zones.get(zid)
        if not z or z.get("type") != "extraction":
            raise ValueError(f"Missing extraction zone {zid}")
        out[zid] = {"zone_id": zid, "zone_name": z["name"]}
    return out

def load_climate(path):
    df = pd.read_csv(path)
    required = ["date", "temperature", "wind_speed", "moisture", "reference_region"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Climate CSV missing columns: {missing}")
    for c in ["temperature", "wind_speed", "moisture"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["temperature", "wind_speed", "moisture"])
    if df.empty:
        raise ValueError("No valid climate rows.")
    if (df["wind_speed"] < 0).any() or (df["moisture"] < 0).any():
        raise ValueError("Wind and moisture must be non-negative.")
    return df.reset_index(drop=True)

def generate_dataset(grid_path, climate_path, output_path, rows_per_zone=ROWS_PER_ZONE, seed=SEED):
    rng = np.random.default_rng(seed)
    zones = load_zones(grid_path)
    climate = load_climate(climate_path)
    # Normalize against robust high-percentile reference values so rare extremes
    # do not compress the ordinary range. These are dataset scaling constants.
    wind_ref = max(float(climate.wind_speed.quantile(0.95)), 1e-6)
    temp_min = float(climate.temperature.min())
    temp_span = max(float(climate.temperature.quantile(0.95) - temp_min), 1e-6)

    frames = []
    for zid in ZONE_IDS:
        sampled = climate.iloc[rng.integers(0, len(climate), rows_per_zone)].reset_index(drop=True)
        wind = sampled.wind_speed.to_numpy(float)
        temp = sampled.temperature.to_numpy(float)
        moisture = sampled.moisture.to_numpy(float)

        wind_stress = np.clip(wind / wind_ref, 0, 1.6) ** 1.5
        dryness = np.clip(1.0 - moisture / 100.0, 0, 1)
        heat = np.clip((temp - temp_min) / temp_span, 0, 1.3)
        # Scenario variability represents unobserved local gusts/surface conditions.
        local_factor = rng.lognormal(mean=0.0, sigma=0.12, size=rows_per_zone)
        interaction = 0.15 * wind_stress * dryness
        raw = (0.58 * wind_stress + 0.24 * dryness + 0.10 * heat + interaction) * local_factor
        intensity = np.clip(raw / 1.20, 0, 1)

        frames.append(pd.DataFrame({
            "zone_id": zid,
            "zone_name": zones[zid]["zone_name"],
            "temperature": temp.round(3),
            "wind_speed": wind.round(3),
            "moisture": moisture.round(3),
            "wind_stress_index": wind_stress.round(5),
            "dryness_index": dryness.round(5),
            "heat_index": heat.round(5),
            "sandstorm_intensity": intensity.round(5),
            "climate_date": sampled.date.astype(str),
            "reference_region": sampled.reference_region.astype(str),
        }))
    result = pd.concat(frames, ignore_index=True)
    result.to_csv(output_path, index=False)
    print(f"Saved {len(result)} rows to {output_path}")
    print("Intensity range:", round(result.sandstorm_intensity.min(), 4),
          "to", round(result.sandstorm_intensity.max(), 4))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--grid", default="data/raw/hero_grid.json")
    p.add_argument("--climate", default="data/raw/climate_data.csv")
    p.add_argument("--output", default="data/processed/sandstorm_dataset.csv")
    p.add_argument("--rows-per-zone", type=int, default=ROWS_PER_ZONE)
    a = p.parse_args()
    generate_dataset(a.grid, a.climate, a.output, a.rows_per_zone)
