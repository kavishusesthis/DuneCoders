"""Generate synthetic sandworm seismic sensor dataset.

Validates all 25 sensors in data/raw/sandworm_sensors.json against
data/raw/hero_grid.json, loads shared physical model parameters from
data/processed/sandworm_physics_config.json, and simulates both normal
background ("No Activity") events and curving sandworm movement trajectories
across the 50x50 grid.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT_GRID = "data/raw/hero_grid.json"
DEFAULT_SENSORS = "data/raw/sandworm_sensors.json"
DEFAULT_CONFIG = "data/processed/sandworm_physics_config.json"
DEFAULT_OUTPUT = "data/processed/sandworm_dataset.csv"


def load_config(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_sensors(grid_path: str | Path, sensors_path: str | Path) -> tuple[list[dict], list[str]]:
    """Validate sensor bounds, row/col alignment, and zone membership."""
    grid = json.loads(Path(grid_path).read_text(encoding="utf-8"))
    sensors = json.loads(Path(sensors_path).read_text(encoding="utf-8"))

    meta = grid.get("metadata", {})
    width = int(meta["width"])
    height = int(meta["height"])

    lookup: dict[str, dict] = {}
    for fid, f in grid.get("facilities", {}).items():
        lookup[fid] = {
            "name": f["name"],
            "anchor": tuple(f["anchor"]),
            "cells": set(map(tuple, f["cells"])),
        }
    for zid, z in grid.get("zones", {}).items():
        lookup[zid] = {
            "name": z["name"],
            "anchor": tuple(z["anchor"]),
            "cells": set(map(tuple, z["cells"])),
        }

    anomalies: list[str] = []
    seen_ids: set[str] = set()
    seen_coords: set[tuple[int, int]] = set()

    for s in sensors:
        sid = s["sensor_id"]
        x, y = int(s["x"]), int(s["y"])
        row, col = int(s["row"]), int(s["col"])
        zid, zname = s["zone_id"], s["zone_name"]

        if sid in seen_ids:
            anomalies.append(f"{sid}: duplicate sensor_id")
        seen_ids.add(sid)

        if (x, y) in seen_coords:
            anomalies.append(f"{sid}: duplicate coordinates {(x, y)}")
        seen_coords.add((x, y))

        if not (0 <= x < width and 0 <= y < height):
            anomalies.append(f"{sid}: out of bounds x={x}, y={y}")

        if row != y or col != x:
            anomalies.append(f"{sid}: row/col mismatch (row={row}, col={col}, x={x}, y={y})")

        if zid is not None:
            if zid not in lookup:
                anomalies.append(f"{sid}: unknown zone_id {zid}")
            else:
                ref = lookup[zid]
                if ref["name"] != zname:
                    anomalies.append(f"{sid}: zone_name mismatch ({zname!r} vs {ref['name']!r})")
                if ref["anchor"] != (x, y):
                    anomalies.append(f"{sid}: anchor mismatch ({(x, y)} vs {ref['anchor']})")
                if (x, y) not in ref["cells"]:
                    anomalies.append(f"{sid}: coords {(x, y)} not inside {zid} cells")
        else:
            for ref_id, ref in lookup.items():
                if (x, y) in ref["cells"]:
                    anomalies.append(
                        f"{sid}: null zone_id in raw file but inside {ref_id} ({ref['name']})"
                    )

    return sensors, anomalies


def signal_attenuation(distance: np.ndarray, cfg: dict) -> np.ndarray:
    """Smooth monotonic seismic signal attenuation with distance."""
    amp = float(cfg["reference_amplitude"])
    alpha = float(cfg["attenuation"]["attenuation_alpha"])
    scale = float(cfg["attenuation"]["distance_scale"])
    return amp * np.exp(-alpha * distance) / (1.0 + distance / scale)


def classify_risk(distance: np.ndarray, thresholds: dict) -> np.ndarray:
    high_max = float(thresholds["high_risk_max_distance"])
    med_max = float(thresholds["medium_risk_max_distance"])
    return np.where(
        distance <= high_max,
        "High Risk",
        np.where(distance <= med_max, "Medium Risk", "Low Risk"),
    )


def build_zone_exclusion_set(grid_data: dict, buffer_cells: int = 2) -> set[tuple[int, int]]:
    """Return blocked (x, y) cells covering BASE, S1-S5, E1-E5 plus a safety buffer."""
    meta = grid_data.get("metadata", {})
    width = int(meta.get("width", 50))
    height = int(meta.get("height", 50))
    buffer_cells = max(0, int(buffer_cells))

    core_cells: set[tuple[int, int]] = set()
    for section in ("facilities", "zones"):
        for entry in grid_data.get(section, {}).values():
            anchor = entry.get("anchor")
            if anchor is not None and len(anchor) == 2:
                core_cells.add((int(anchor[0]), int(anchor[1])))
            for cell in entry.get("cells", []):
                core_cells.add((int(cell[0]), int(cell[1])))

    blocked: set[tuple[int, int]] = set()
    for cx, cy in core_cells:
        for dx in range(-buffer_cells, buffer_cells + 1):
            nx = cx + dx
            if not (0 <= nx < width):
                continue
            for dy in range(-buffer_cells, buffer_cells + 1):
                ny = cy + dy
                if 0 <= ny < height:
                    blocked.add((nx, ny))
    return blocked


def _is_clear_cell(
    x: float,
    y: float,
    blocked_cells: set[tuple[int, int]],
    min_coord: float,
    max_coord: float,
) -> bool:
    if not (min_coord <= x <= max_coord and min_coord <= y <= max_coord):
        return False
    return (int(round(x)), int(round(y))) not in blocked_cells


def _find_clear_step(
    wx: float,
    wy: float,
    heading_deg: float,
    step_len: float,
    blocked_cells: set[tuple[int, int]],
    min_coord: float = 2.0,
    max_coord: float = 47.0,
) -> tuple[float, float, float]:
    """Advance along heading_deg, steering around blocked_cells when needed."""
    angle_offsets = (
        0.0, 15.0, -15.0, 30.0, -30.0, 45.0, -45.0, 60.0, -60.0,
        75.0, -75.0, 90.0, -90.0, 110.0, -110.0, 135.0, -135.0,
        160.0, -160.0, 180.0,
    )
    for offset in angle_offsets:
        cand_deg = (heading_deg + offset) % 360.0
        rad = math.radians(cand_deg)
        nx = wx + step_len * math.cos(rad)
        ny = wy + step_len * math.sin(rad)
        mx = wx + 0.5 * step_len * math.cos(rad)
        my = wy + 0.5 * step_len * math.sin(rad)
        if _is_clear_cell(mx, my, blocked_cells, min_coord, max_coord) and _is_clear_cell(
            nx, ny, blocked_cells, min_coord, max_coord
        ):
            return nx, ny, cand_deg
    # Fallback if surrounded: hold position and reverse heading
    return wx, wy, (heading_deg + 180.0) % 360.0


def simulate_trajectory(
    rng: np.random.Generator,
    n_steps: int,
    dt: float,
    min_coord: float = 2.0,
    max_coord: float = 47.0,
    blocked_cells: set[tuple[int, int]] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Generate a smooth curving worm trajectory that avoids blocked zones."""
    blocked = blocked_cells if blocked_cells is not None else set()
    lo = int(math.ceil(min_coord))
    hi = int(math.floor(max_coord))
    open_cells = [
        (x, y)
        for x in range(lo, hi + 1)
        for y in range(lo, hi + 1)
        if (x, y) not in blocked
    ]
    if not open_cells:
        raise ValueError("No open-desert spawn cells available outside blocked_cells.")

    spawn_x, spawn_y = open_cells[int(rng.integers(0, len(open_cells)))]
    wx = float(spawn_x)
    wy = float(spawn_y)
    heading_deg = float(rng.uniform(0.0, 360.0))
    base_speed = float(rng.uniform(0.35, 1.15))  # grid cells per second

    xs = np.empty(n_steps, dtype=float)
    ys = np.empty(n_steps, dtype=float)
    speeds = np.empty(n_steps, dtype=float)
    headings = np.empty(n_steps, dtype=float)

    for t in range(n_steps):
        xs[t] = wx
        ys[t] = wy
        speed = float(np.clip(base_speed + rng.normal(0.0, 0.06), 0.25, 1.4))
        speeds[t] = speed
        headings[t] = heading_deg % 360.0

        step_len = speed * dt
        nx, ny, heading_deg = _find_clear_step(
            wx, wy, heading_deg, step_len, blocked, min_coord=min_coord, max_coord=max_coord
        )
        wx, wy = nx, ny
        heading_deg = (heading_deg + float(rng.normal(0.0, 8.0))) % 360.0

    return xs, ys, speeds, headings


def generate_dataset(
    grid_path: str | Path = DEFAULT_GRID,
    sensors_path: str | Path = DEFAULT_SENSORS,
    config_path: str | Path = DEFAULT_CONFIG,
    output_path: str | Path = DEFAULT_OUTPUT,
    n_background_events: int = 20,
    n_worm_events: int = 40,
    timesteps_per_event: int = 20,
    buffer_cells: int = 2,
) -> pd.DataFrame:
    cfg = load_config(config_path)
    grid_data = json.loads(Path(grid_path).read_text(encoding="utf-8"))
    blocked_cells = build_zone_exclusion_set(grid_data, buffer_cells=buffer_cells)
    sensors, anomalies = validate_sensors(grid_path, sensors_path)

    print(f"Built zone exclusion set with {len(blocked_cells)} blocked cells (buffer_cells={buffer_cells}).")

    print(f"Validated {len(sensors)} sensors against {grid_path}.")
    if anomalies:
        print(f"Found {len(anomalies)} validation anomaly(ies):")
        for note in anomalies:
            print(f"  - {note}")
    else:
        print("All sensors validated with zero anomalies.")

    rng = np.random.default_rng(int(cfg["random_seed"]))
    dt = float(cfg["time_step_s"])
    wave_speed = float(cfg["wave_speed"])
    noise_cfg = cfg["noise"]
    risk_cfg = cfg["risk_thresholds"]

    sensor_ids = np.array([s["sensor_id"] for s in sensors])
    rows = np.array([int(s["row"]) for s in sensors], dtype=int)
    cols = np.array([int(s["col"]) for s in sensors], dtype=int)
    xs = np.array([float(s["x"]) for s in sensors], dtype=float)
    ys = np.array([float(s["y"]) for s in sensors], dtype=float)
    zone_ids = np.array(
        [s["zone_id"] if s["zone_id"] is not None else "OPEN_DESERT" for s in sensors]
    )
    n_sensors = len(sensors)

    # Interleave event types deterministically while preserving clear event IDs
    event_flags = [0] * n_background_events + [1] * n_worm_events
    rng.shuffle(event_flags)

    records: list[pd.DataFrame] = []
    for ev_idx, has_worm in enumerate(event_flags, start=1):
        event_id = f"SW_{ev_idx:03d}" if has_worm else f"BG_{ev_idx:03d}"
        if has_worm:
            wx_arr, wy_arr, speed_arr, dir_arr = simulate_trajectory(
                rng, timesteps_per_event, dt, blocked_cells=blocked_cells
            )
        else:
            wx_arr = wy_arr = speed_arr = dir_arr = None

        for t in range(timesteps_per_event):
            time_s = round(t * dt, 3)
            bg_noise = np.clip(
                rng.normal(
                    float(noise_cfg["background_noise_mean"]),
                    float(noise_cfg["background_noise_std"]),
                    size=n_sensors,
                ),
                float(noise_cfg["background_noise_min"]),
                None,
            )
            ac_bg = np.clip(
                rng.normal(
                    float(noise_cfg["acoustic_background_mean"]),
                    float(noise_cfg["acoustic_background_std"]),
                    size=n_sensors,
                ),
                0.05,
                None,
            )

            if has_worm:
                wx = wx_arr[t]
                wy = wy_arr[t]
                dists = np.sqrt((xs - wx) ** 2 + (ys - wy) ** 2)
                true_sig = signal_attenuation(dists, cfg)
                sig_obs = np.clip(
                    true_sig + rng.normal(0.0, float(noise_cfg["signal_noise_std"]), size=n_sensors),
                    0.0,
                    None,
                )
                vib_reading = bg_noise + sig_obs
                arrival_t = np.clip(
                    time_s
                    + dists / wave_speed
                    + rng.normal(0.0, float(noise_cfg["arrival_time_noise_std"]), size=n_sensors),
                    time_s,
                    None,
                )
                acoustic = np.clip(
                    ac_bg
                    + float(noise_cfg["acoustic_scale"]) * true_sig
                    + rng.normal(0.0, float(noise_cfg["acoustic_noise_std"]), size=n_sensors),
                    0.0,
                    None,
                )
                risk = classify_risk(dists, risk_cfg)
                worm_row_col = np.full(n_sensors, round(wy, 4))
                worm_col_col = np.full(n_sensors, round(wx, 4))
                worm_dist_col = np.round(dists, 4)
                worm_speed_col = np.full(n_sensors, round(speed_arr[t], 4))
                worm_dir_col = np.full(n_sensors, round(dir_arr[t], 2))
            else:
                # Pure background conditions: occasional tiny ambient ripples only
                sig_obs = np.clip(
                    np.abs(rng.normal(0.0, float(noise_cfg["signal_noise_std"]) * 0.35, size=n_sensors)),
                    0.0,
                    None,
                )
                vib_reading = bg_noise + sig_obs
                arrival_t = np.full(n_sensors, -1.0)
                acoustic = np.clip(
                    ac_bg + rng.normal(0.0, float(noise_cfg["acoustic_noise_std"]) * 0.5, size=n_sensors),
                    0.0,
                    None,
                )
                risk = np.full(n_sensors, "No Activity")
                worm_row_col = np.full(n_sensors, np.nan)
                worm_col_col = np.full(n_sensors, np.nan)
                worm_dist_col = np.full(n_sensors, np.nan)
                worm_speed_col = np.full(n_sensors, np.nan)
                worm_dir_col = np.full(n_sensors, np.nan)

            records.append(
                pd.DataFrame(
                    {
                        "event_id": event_id,
                        "timestep": t,
                        "time_s": time_s,
                        "sensor_id": sensor_ids,
                        "row": rows,
                        "col": cols,
                        "x": xs.astype(int),
                        "y": ys.astype(int),
                        "zone_id": zone_ids,
                        "background_noise": np.round(bg_noise, 4),
                        "vibration_reading": np.round(vib_reading, 4),
                        "signal_strength": np.round(sig_obs, 4),
                        "arrival_time_s": np.round(arrival_t, 4),
                        "acoustic_reading": np.round(acoustic, 4),
                        "has_sandworm": np.full(n_sensors, has_worm, dtype=int),
                        "risk_level": risk,
                        "worm_row": worm_row_col,
                        "worm_col": worm_col_col,
                        "worm_distance_to_sensor": worm_dist_col,
                        "worm_speed": worm_speed_col,
                        "worm_direction_deg": worm_dir_col,
                    }
                )
            )

    df = pd.concat(records, ignore_index=True)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)

    print(f"\nSaved {len(df):,} rows ({len(event_flags)} events x {timesteps_per_event} steps x {n_sensors} sensors) to {out}")
    print("\nRisk level distribution:")
    for cls, cnt in df["risk_level"].value_counts().items():
        print(f"  {cls:12s}: {cnt:6d} ({100.0 * cnt / len(df):5.2f}%)")
    print("\nhas_sandworm distribution:")
    for val, cnt in df["has_sandworm"].value_counts().sort_index().items():
        print(f"  {val}: {cnt:6d} ({100.0 * cnt / len(df):5.2f}%)")

    feature_cols = [
        "event_id", "timestep", "time_s", "sensor_id", "row", "col", "x", "y",
        "zone_id", "background_noise", "vibration_reading", "signal_strength",
        "arrival_time_s", "acoustic_reading", "has_sandworm", "risk_level",
    ]
    nan_features = df[feature_cols].isna().sum()
    bad_nans = nan_features[nan_features > 0]
    if not bad_nans.empty:
        raise ValueError(f"Unexpected NaNs in feature columns:\n{bad_nans}")
    print("\nNo unexpected NaNs in feature columns.")

    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic sandworm sensor dataset.")
    parser.add_argument("--grid", default=DEFAULT_GRID)
    parser.add_argument("--sensors", default=DEFAULT_SENSORS)
    parser.add_argument("--config", default=DEFAULT_CONFIG)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--bg-events", type=int, default=20)
    parser.add_argument("--worm-events", type=int, default=40)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--buffer-cells", type=int, default=2)
    args = parser.parse_args()
    generate_dataset(
        grid_path=args.grid,
        sensors_path=args.sensors,
        config_path=args.config,
        output_path=args.output,
        n_background_events=args.bg_events,
        n_worm_events=args.worm_events,
        timesteps_per_event=args.steps,
        buffer_cells=args.buffer_cells,
    )
