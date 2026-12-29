"""Generate spice extraction data using the independent Sandstorm model."""
from pathlib import Path
import argparse, json
import numpy as np
import pandas as pd
from src.analytics.sandstorm_prediction import predict_sandstorm

ZONE_IDS = ["E1", "E2", "E3", "E4", "E5"]
RECORDS_PER_ZONE = 2000
SEED = 42
STATIC = ["avg_elevation", "elevation_variance", "area_cells", "favourable_terrain_pct"]

def load_zones(path):
    grid = json.loads(Path(path).read_text(encoding="utf-8"))
    zones = grid.get("zones", {})
    out = {}
    for zid in ZONE_IDS:
        z = zones.get(zid)
        if not z or z.get("type") != "extraction":
            raise ValueError(f"Missing extraction zone {zid}")
        missing = [k for k in ["name"] + STATIC if k not in z]
        if missing: raise ValueError(f"{zid} missing fields: {missing}")
        out[zid] = {"zone_id": zid, "zone_name": z["name"], **{k: z[k] for k in STATIC}}
    return out

def load_climate(path):
    df = pd.read_csv(path)
    required = ["date", "temperature", "wind_speed", "moisture", "reference_region"]
    missing = [c for c in required if c not in df]
    if missing: raise ValueError(f"Climate CSV missing: {missing}")
    for c in ["temperature", "wind_speed", "moisture"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["temperature", "wind_speed", "moisture"])
    if df.empty: raise ValueError("No valid climate rows.")
    return df.reset_index(drop=True)

def calculate_spice_yield(df):
    area_capacity = df["area_cells"] * 0.12
    resource = (0.30 + 0.70 * df["spice_density"]) * (0.65 + 0.35 * (df["deposit_depth"] / 8.0))
    terrain = 0.70 + 0.30 * df["favourable_terrain_pct"]
    temp = np.exp(-0.5 * ((df["temperature"] - 28.0) / 18.0) ** 2)
    wind = np.exp(-np.maximum(df["wind_speed"] - 3.0, 0) / 15.0)
    moisture = np.exp(-df["moisture"] / 130.0)
    storm = 1.0 - 0.65 * df["sandstorm_intensity"]
    operating = df["operating_hours"] / 12.0
    return (area_capacity * resource * terrain * temp * wind * moisture * storm
            * df["equipment_efficiency"] * operating).clip(lower=0).round(3)

def generate_dataset(grid_path, climate_path, output_path, sandstorm_model=None):
    rng = np.random.default_rng(SEED)
    zones, climate = load_zones(grid_path), load_climate(climate_path)
    frames = []
    for zid in ZONE_IDS:
        sampled = climate.iloc[rng.integers(0, len(climate), RECORDS_PER_ZONE)].reset_index(drop=True)
        n = len(sampled)
        frame = pd.DataFrame({
            "zone_id": zid, "zone_name": zones[zid]["zone_name"],
            **{k: zones[zid][k] for k in STATIC},
            "spice_density": rng.uniform(.35, .95, n).round(4),
            "deposit_depth": rng.uniform(1.5, 8.0, n).round(3),
            "temperature": sampled.temperature.to_numpy(),
            "wind_speed": sampled.wind_speed.to_numpy(),
            "moisture": sampled.moisture.to_numpy(),
            "equipment_efficiency": rng.uniform(.65, .98, n).round(4),
            "operating_hours": rng.uniform(6, 16, n).round(2),
            "climate_date": sampled.date.astype(str).to_numpy(),
            "reference_region": sampled.reference_region.astype(str).to_numpy()
        })
        records = frame[["zone_id", "temperature", "wind_speed", "moisture"]].to_dict("records")
        storm_predictions = predict_sandstorm(records, sandstorm_model)
        frame["sandstorm_intensity"] = [x["sandstorm_intensity"] for x in storm_predictions]
        frame["spice_yield"] = calculate_spice_yield(frame)
        frames.append(frame)
    result = pd.concat(frames, ignore_index=True)
    cols = ["zone_id","zone_name",*STATIC,"spice_density","deposit_depth","temperature",
            "wind_speed","moisture","sandstorm_intensity","equipment_efficiency",
            "operating_hours","spice_yield","climate_date","reference_region"]
    result = result[cols]
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False)
    print(f"Saved {len(result)} rows to {output_path}")
    print("Mean yield by zone:")
    print(result.groupby(["zone_id","zone_name"]).spice_yield.mean().round(3))

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--grid", default="data/raw/hero_grid.json")
    p.add_argument("--climate", default="data/raw/climate_data.csv")
    p.add_argument("--output", default="data/processed/spice_extraction_dataset.csv")
    p.add_argument("--sandstorm-model", default="data/processed/sandstorm_model.joblib")
    a = p.parse_args()
    generate_dataset(a.grid, a.climate, a.output, a.sandstorm_model)
