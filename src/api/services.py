from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from src.analytics.sandstorm_prediction import (
    DEFAULT_MODEL as SANDSTORM_MODEL_PATH,
    predict_sandstorm as run_sandstorm_prediction,
)
from src.analytics.sandworm_prediction import (
    DEFAULT_MODEL as SANDWORM_MODEL_PATH,
    predict_sandworm_status,
)
from src.analytics.sandworm_tracking import (
    DEFAULT_PHYSICS_CONFIG_PATH as SANDWORM_PHYSICS_CONFIG_PATH,
    SandwormTracker,
)
from src.analytics.spice_model import (
    DEFAULT_CONTRACT_PATH as SPICE_CONTRACT_PATH,
    DEFAULT_METRICS_PATH as SPICE_METRICS_PATH,
    DEFAULT_MODEL_PATH as SPICE_MODEL_PATH,
    EXPECTED_ZONE_IDS as CANONICAL_EXTRACTION_IDS,
    MODEL_FEATURES as SPICE_MODEL_FEATURES,
)
from src.analytics.spice_scenarios import (
    DEFAULT_SCENARIOS_CSV as SPICE_SCENARIOS_CSV,
    build_feature_row as build_spice_feature_row,
    select_scenario_record as select_spice_scenario,
)
from src.analytics.water_model import (
    CANONICAL_SETTLEMENT_IDS,
    DEFAULT_CONTRACT_PATH as WATER_CONTRACT_PATH,
    DEFAULT_GRID_PATH,
    DEFAULT_METRICS_PATH as WATER_METRICS_PATH,
    DEFAULT_MODEL_PATH as WATER_MODEL_PATH,
    MODEL_FEATURES as WATER_MODEL_FEATURES,
    build_feature_row as build_water_feature_row,
)
from src.analytics.water_scenarios import (
    DEFAULT_SCENARIOS_CSV as WATER_SCENARIOS_CSV,
    _load_settlement_metadata_entry,
    select_scenario_record as select_water_scenario,
)
from src.optimization.spice_optimizer import optimize_spice_extraction
from src.optimization.water_optimizer import optimize_water_distribution
from src.pathfinding.astar import find_optimal_path

REPO_ROOT = Path(__file__).resolve().parents[2]
WATER_SUMMARY_PATH = REPO_ROOT / "data" / "processed" / "water_dataset_summary.json"
SENSORS_PATH = REPO_ROOT / "data" / "raw" / "sandworm_sensors.json"

SANDSTORM_CONTRACT_PATH = REPO_ROOT / "data" / "processed" / "sandstorm_input_contract.json"
SANDSTORM_METRICS_PATH = REPO_ROOT / "data" / "processed" / "sandstorm_model_metrics.json"
SANDWORM_CONTRACT_PATH = REPO_ROOT / "data" / "processed" / "sandworm_input_contract.json"
SANDWORM_METRICS_PATH = REPO_ROOT / "data" / "processed" / "sandworm_model_metrics.json"

WIND_CARDINALS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]

# Base prevailing wind direction per scenario label (degrees, meteorological)
SCENARIO_BASE_WIND_DIR: dict[str, float] = {
    "heatwave": 135.0,        # SE hot desert winds
    "sandstorm": 315.0,       # NW Coriolis-driven storm front
    "dry_conditions": 90.0,   # E dry trade winds
    "nominal": 225.0,         # SW steady flow
    "high_efficiency": 270.0, # W calm laminar flow
    "high_recovery": 270.0,   # W calm laminar flow
}

# Map frontend scenario labels to CSV labels where naming differs
SPICE_LABEL_MAP: dict[str, str] = {
    "high_recovery": "high_efficiency",
    "dry_conditions": "dry",
}
WATER_LABEL_MAP: dict[str, str] = {
    "high_efficiency": "high_recovery",
    "dry_conditions": "dry",
}


def _read_json(path: Path) -> Any:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _risk_level(intensity: float) -> str:
    if intensity < 0.33:
        return "Low"
    if intensity < 0.66:
        return "Medium"
    return "High"


def _wind_direction(scenario_label: str, zone_id: str, seed: int | None = None) -> tuple[float, str]:
    base = SCENARIO_BASE_WIND_DIR.get(scenario_label, 225.0)
    digest = hashlib.sha256(f"{scenario_label}:{zone_id}:{seed}".encode("utf-8")).digest()
    jitter = ((digest[0] / 255.0) - 0.5) * 30.0  # +/- 15 deg deterministic local variation
    deg = round((base + jitter) % 360.0, 1)
    cardinal = WIND_CARDINALS[int((deg + 22.5) // 45.0) % 8]
    return deg, cardinal


def _build_zone_environment(
    zone_id: str,
    zone_type: str,
    record: dict[str, Any],
    seed: int | None = None,
) -> dict[str, Any]:
    label = str(record.get("scenario_label", "nominal"))
    temp_c = round(float(record["temperature"]), 2)
    raw_wind = float(record["wind_speed"])
    raw_moisture = float(record["moisture"])
    intensity = round(min(1.0, max(0.0, float(record["sandstorm_intensity"]))), 4)

    if zone_type == "settlement":
        # Water CSV: wind_speed is km/h, moisture is 0.05-0.45 ratio
        wind_kmh = round(raw_wind, 2)
        wind_ms = round(raw_wind / 3.6, 2)
        moisture_ratio = round(raw_moisture, 4)
        moisture_pct = round(raw_moisture * 100.0, 2)
    else:
        # Spice CSV: wind_speed is m/s, moisture is 0-100%
        wind_ms = round(raw_wind, 2)
        wind_kmh = round(raw_wind * 3.6, 2)
        moisture_pct = round(raw_moisture, 2)
        moisture_ratio = round(raw_moisture / 100.0, 4)

    wind_dir_deg, wind_dir_cardinal = _wind_direction(label, zone_id, seed)

    return {
        "zone_id": zone_id,
        "zone_type": zone_type,
        "scenario_id": record.get("scenario_id"),
        "scenario_label": label,
        "temperature_c": temp_c,
        "wind_speed_ms": wind_ms,
        "wind_speed_kmh": wind_kmh,
        "wind_direction_deg": wind_dir_deg,
        "wind_direction_cardinal": wind_dir_cardinal,
        "moisture_pct": moisture_pct,
        "moisture_ratio": moisture_ratio,
        "sandstorm_intensity": intensity,
        "sandstorm_risk_level": _risk_level(intensity),
    }


def _select_by_label(
    csv_path: Path,
    id_col: str,
    zone_id: str,
    scenario_label: str,
    seed: int | None = None,
) -> dict[str, Any]:
    df = pd.read_csv(csv_path)
    sub = df[df[id_col] == zone_id]
    matched = sub[sub["scenario_label"].str.lower() == scenario_label.lower()]
    pool = matched if not matched.empty else sub
    if pool.empty:
        raise ValueError(f"No scenario rows found for {id_col}={zone_id}.")
    if seed is not None:
        return pool.sample(n=1, random_state=seed).iloc[0].to_dict()
    return pool.iloc[0].to_dict()


def _annotate_water_status(optimization: dict[str, Any]) -> dict[str, Any]:
    summary = optimization.get("summary", {})
    status = summary.get("overall_status")
    summary["is_error"] = status == "critical_shortage"
    summary["status_note"] = (
        "Buffer constrained is a valid non-error state when immediate 1-day demand is met."
        if status == "buffer_constrained"
        else None
    )
    return optimization


def build_zone_exclusion_set(
    grid_data: dict[str, Any],
    buffer_cells: int = 2,
) -> set[tuple[int, int]]:
    """Return all grid cells belonging to BASE/S1-S5/E1-E5 plus a safety buffer."""
    blocked: set[tuple[int, int]] = set()
    for cell in grid_data.get("grid", []):
        if cell.get("zone_id") is not None:
            cx, cy = int(cell["x"]), int(cell["y"])
            for dx in range(-buffer_cells, buffer_cells + 1):
                for dy in range(-buffer_cells, buffer_cells + 1):
                    blocked.add((cx + dx, cy + dy))

    for fac in grid_data.get("facilities", {}).values():
        for fx, fy in fac.get("cells", []):
            for dx in range(-buffer_cells, buffer_cells + 1):
                for dy in range(-buffer_cells, buffer_cells + 1):
                    blocked.add((int(fx) + dx, int(fy) + dy))

    return blocked


def _find_clear_step(
    wx: float,
    wy: float,
    heading_deg: float,
    speed: float,
    blocked_cells: set[tuple[int, int]],
) -> tuple[tuple[float, float], float]:
    candidate_offsets = [0, 30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180]
    for offset in candidate_offsets:
        ang = (heading_deg + offset) % 360.0
        rad = math.radians(ang)
        nx = max(1.0, min(48.0, wx + speed * math.cos(rad)))
        ny = max(1.0, min(48.0, wy + speed * math.sin(rad)))
        if (round(nx), round(ny)) not in blocked_cells:
            return (round(nx, 3), round(ny, 3)), round(ang, 2)

    return (round(wx, 3), round(wy, 3)), round((heading_deg + 180.0) % 360.0, 2)


def step_sandworm_toward_activity(
    current_pos: tuple[float, float],
    heading_deg: float,
    zone_anchors: dict[str, tuple[int, int]],
    zone_activity_weights: dict[str, float],
    blocked_cells: set[tuple[int, int]],
    *,
    speed: float = 1.8,
    attraction_strength: float = 0.35,
    random_turn_std_deg: float = 28.0,
    seed: int | None = None,
) -> tuple[tuple[float, float], float]:
    """Advance the sandworm with randomized drift biased toward active extraction zones."""
    rng = random.Random(seed)
    wx, wy = current_pos

    zones = [z for z in zone_anchors if zone_activity_weights.get(z, 0.0) > 0]
    if zones:
        weights = [zone_activity_weights[z] for z in zones]
        target_zone = rng.choices(zones, weights=weights, k=1)[0]
        tx, ty = zone_anchors[target_zone]
        target_angle = math.degrees(math.atan2(ty - wy, tx - wx))
        diff = ((target_angle - heading_deg + 180.0) % 360.0) - 180.0
        heading_deg = heading_deg + attraction_strength * diff

    heading_deg = (heading_deg + rng.gauss(0.0, random_turn_std_deg)) % 360.0
    return _find_clear_step(wx, wy, heading_deg, speed, blocked_cells)


def generate_sensor_readings_for_worm(
    worm_pos: tuple[float, float],
    sensors: list[dict[str, Any]],
    *,
    time_s: float = 0.0,
    seed: int | None = None,
) -> list[dict[str, Any]]:
    """Generate noisy 25-sensor readings matching sandworm_physics_config.json."""
    rng = random.Random(seed)
    wx, wy = worm_pos
    readings: list[dict[str, Any]] = []

    for s in sensors:
        sx, sy = float(s["x"]), float(s["y"])
        d = math.hypot(sx - wx, sy - wy)
        base_signal = 100.0 * math.exp(-0.045 * d) / (1.0 + d / 8.0)
        bg_noise = max(0.05, rng.gauss(2.2, 0.8))
        signal = max(0.0, base_signal + rng.gauss(0.0, 0.8))
        vibration = bg_noise + signal
        acoustic = max(0.0, 0.72 * signal + rng.gauss(1.8, 0.6) + rng.gauss(0.0, 0.9))

        readings.append(
            {
                "sensor_id": s["sensor_id"],
                "zone_id": s.get("zone_id") or "OPEN_DESERT",
                "x": sx,
                "y": sy,
                "row": int(s["row"]),
                "col": int(s["col"]),
                "background_noise": round(bg_noise, 4),
                "vibration_reading": round(vibration, 4),
                "signal_strength": round(signal, 4),
                "acoustic_reading": round(acoustic, 4),
                "time_s": time_s,
            }
        )
    return readings


class AppState:
    """Holds preloaded grid data, sensors, ML pipelines, contracts, metrics, and trackers."""

    def __init__(self) -> None:
        self.grid: dict[str, Any] = {}
        self.sensors: list[dict[str, Any]] = []
        self.water_model: Any = None
        self.spice_model: Any = None
        self.sandstorm_model: Any = None
        self.sandworm_model: Any = None
        self.sandworm_tracker: SandwormTracker | None = None
        self.water_contract: dict[str, Any] = {}
        self.spice_contract: dict[str, Any] = {}
        self.sandstorm_contract: dict[str, Any] = {}
        self.sandworm_contract: dict[str, Any] = {}
        self.water_metrics: dict[str, Any] = {}
        self.spice_metrics: dict[str, Any] = {}
        self.sandstorm_metrics: dict[str, Any] = {}
        self.sandworm_metrics: dict[str, Any] = {}
        self.sandworm_physics_config: dict[str, Any] = {}
        self.water_dataset_summary: dict[str, Any] = {}
        self.worm_pos: tuple[float, float] = (12.0, 10.0)
        self.worm_heading_deg: float = 45.0
        self.worm_time_s: float = 0.0

    def load_all(self) -> None:
        if not DEFAULT_GRID_PATH.exists():
            raise FileNotFoundError(f"Grid file not found: {DEFAULT_GRID_PATH}")
        if not WATER_MODEL_PATH.exists():
            raise FileNotFoundError(f"Water model not found: {WATER_MODEL_PATH}")
        if not SPICE_MODEL_PATH.exists():
            raise FileNotFoundError(f"Spice model not found: {SPICE_MODEL_PATH}")
        if not SANDSTORM_MODEL_PATH.exists():
            raise FileNotFoundError(f"Sandstorm model not found: {SANDSTORM_MODEL_PATH}")
        if not SANDWORM_MODEL_PATH.exists():
            raise FileNotFoundError(f"Sandworm model not found: {SANDWORM_MODEL_PATH}")

        self.grid = _read_json(DEFAULT_GRID_PATH)
        self.sensors = _read_json(SENSORS_PATH) if SENSORS_PATH.exists() else []
        self.water_model = joblib.load(WATER_MODEL_PATH)
        self.spice_model = joblib.load(SPICE_MODEL_PATH)
        self.sandstorm_model = joblib.load(SANDSTORM_MODEL_PATH)
        self.sandworm_model = joblib.load(SANDWORM_MODEL_PATH)
        self.sandworm_tracker = SandwormTracker()

        self.water_contract = _read_json(WATER_CONTRACT_PATH)
        self.spice_contract = _read_json(SPICE_CONTRACT_PATH)
        self.sandstorm_contract = _read_json(SANDSTORM_CONTRACT_PATH)
        self.sandworm_contract = _read_json(SANDWORM_CONTRACT_PATH)

        self.water_metrics = _read_json(WATER_METRICS_PATH)
        self.spice_metrics = _read_json(SPICE_METRICS_PATH)
        self.sandstorm_metrics = _read_json(SANDSTORM_METRICS_PATH)
        self.sandworm_metrics = _read_json(SANDWORM_METRICS_PATH)
        self.sandworm_physics_config = _read_json(SANDWORM_PHYSICS_CONFIG_PATH)
        self.water_dataset_summary = _read_json(WATER_SUMMARY_PATH)

    def get_sensors(
        self,
        zone_id: str | None = None,
        sensor_type: str | None = None,
    ) -> list[dict[str, Any]]:
        results = self.sensors
        if zone_id is not None:
            results = [s for s in results if s.get("zone_id") == zone_id]
        if sensor_type is not None:
            results = [s for s in results if s.get("sensor_type") == sensor_type]
        return results

    def predict_water(self, rows: list[dict[str, Any]]) -> list[float]:
        df = pd.DataFrame(rows)[WATER_MODEL_FEATURES]
        return [round(float(v), 4) for v in self.water_model.predict(df)]

    def predict_spice(self, rows: list[dict[str, Any]]) -> list[float]:
        df = pd.DataFrame(rows)[SPICE_MODEL_FEATURES]
        return [round(float(v), 4) for v in self.spice_model.predict(df)]

    def predict_sandstorm(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return run_sandstorm_prediction(rows, model_path=SANDSTORM_MODEL_PATH)

    def predict_sandworm(
        self,
        sensor_readings: list[dict[str, Any]],
        delta_t: float = 1.0,
        use_tracker: bool = True,
    ) -> dict[str, Any]:
        tracker = self.sandworm_tracker if use_tracker else None
        return predict_sandworm_status(
            sensor_readings=sensor_readings,
            tracker=tracker,
            delta_t=delta_t,
            model_path=SANDWORM_MODEL_PATH,
            sensors_path=SENSORS_PATH,
            physics_config_path=SANDWORM_PHYSICS_CONFIG_PATH,
            hero_grid_path=DEFAULT_GRID_PATH,
        )

    def reset_sandworm_tracker(self) -> None:
        self.sandworm_tracker = SandwormTracker()
        self.worm_pos = (12.0, 10.0)
        self.worm_heading_deg = 45.0
        self.worm_time_s = 0.0

    def step_sandworm_simulation(
        self,
        scenario_label: str = "nominal",
        delta_t: float = 1.0,
        speed: float = 1.8,
        attraction_strength: float = 0.35,
        random_turn_std_deg: float = 28.0,
        buffer_cells: int = 2,
        seed: int | None = None,
    ) -> dict[str, Any]:
        blocked_cells = build_zone_exclusion_set(self.grid, buffer_cells=buffer_cells)
        env = self.simulate_environment(scenario_label=scenario_label, seed=seed)
        zones = self.grid.get("zones", {})
        zone_anchors = {
            zid: (int(zones[zid]["anchor"][0]), int(zones[zid]["anchor"][1]))
            for zid in CANONICAL_EXTRACTION_IDS
            if zid in zones
        }
        zone_weights = {
            zid: float(env["predictions"]["spice_yield_tonnes_per_day"].get(zid, 1.0))
            for zid in zone_anchors
        }

        self.worm_pos, self.worm_heading_deg = step_sandworm_toward_activity(
            current_pos=self.worm_pos,
            heading_deg=self.worm_heading_deg,
            zone_anchors=zone_anchors,
            zone_activity_weights=zone_weights,
            blocked_cells=blocked_cells,
            speed=speed,
            attraction_strength=attraction_strength,
            random_turn_std_deg=random_turn_std_deg,
            seed=seed,
        )
        self.worm_time_s += delta_t

        readings = generate_sensor_readings_for_worm(
            worm_pos=self.worm_pos,
            sensors=self.sensors,
            time_s=self.worm_time_s,
            seed=seed,
        )
        prediction = self.predict_sandworm(readings, delta_t=delta_t, use_tracker=True)
        return {
            "time_s": round(self.worm_time_s, 2),
            "ground_truth_pos": {"x": self.worm_pos[0], "y": self.worm_pos[1]},
            "heading_deg": self.worm_heading_deg,
            "sensor_readings": readings,
            "prediction": prediction,
        }

    def simulate_water(
        self,
        settlement_id: str,
        scenario_id: str | None = None,
        total_available_reserves: float = 250000.0,
        seed: int | None = None,
    ) -> dict[str, Any]:
        selected = select_water_scenario(
            settlement_id=settlement_id,
            scenario_id=scenario_id,
            scenarios_csv=WATER_SCENARIOS_CSV,
            seed=seed,
        )
        metadata = _load_settlement_metadata_entry(settlement_id, grid_path=DEFAULT_GRID_PATH)

        network_scenarios: dict[str, dict[str, Any]] = {}
        offset = 1
        for sid in CANONICAL_SETTLEMENT_IDS:
            if sid == settlement_id:
                network_scenarios[sid] = selected
            else:
                comp_seed = (seed + offset) if seed is not None else None
                offset += 1
                network_scenarios[sid] = select_water_scenario(
                    settlement_id=sid,
                    scenario_id=None,
                    scenarios_csv=WATER_SCENARIOS_CSV,
                    seed=comp_seed,
                )

        feature_rows = [
            build_water_feature_row(sid, network_scenarios[sid], grid_path=DEFAULT_GRID_PATH)
            for sid in CANONICAL_SETTLEMENT_IDS
        ]
        preds = self.predict_water(feature_rows)
        network_predictions = {
            sid: round(float(pred), 2)
            for sid, pred in zip(CANONICAL_SETTLEMENT_IDS, preds)
        }

        zones = self.grid.get("zones", {})
        settlement_states = [
            {
                "settlement_id": sid,
                "settlement_name": zones.get(sid, {}).get("name", sid),
                "predicted_demand": network_predictions[sid],
                "water_stock": float(network_scenarios[sid]["water_stock"]),
                "population": int(network_scenarios[sid]["population"]),
            }
            for sid in CANONICAL_SETTLEMENT_IDS
        ]

        optimization = _annotate_water_status(
            optimize_water_distribution(
                settlement_states=settlement_states,
                total_available_reserves=total_available_reserves,
            )
        )
        selected_allocation = next(
            a for a in optimization["allocations"] if a["settlement_id"] == settlement_id
        )
        environment = {
            sid: _build_zone_environment(sid, "settlement", network_scenarios[sid], seed)
            for sid in CANONICAL_SETTLEMENT_IDS
        }
        return {
            "selected_settlement_id": settlement_id,
            "selected_scenario": selected,
            "settlement_metadata": metadata,
            "environment": environment,
            "predicted_water_demand": network_predictions[settlement_id],
            "network_predictions": network_predictions,
            "optimization": optimization,
            "selected_allocation": selected_allocation,
        }

    def simulate_spice(
        self,
        zone_id: str,
        scenario_id: str | None = None,
        seed: int | None = None,
    ) -> dict[str, Any]:
        selected = select_spice_scenario(
            zone_id=zone_id,
            scenario_id=scenario_id,
            scenarios_csv=SPICE_SCENARIOS_CSV,
            seed=seed,
        )
        feature_row = build_spice_feature_row(selected)
        predicted = self.predict_spice([feature_row])[0]
        return {
            "selected_zone_id": zone_id,
            "selected_scenario": selected,
            "environment": _build_zone_environment(zone_id, "extraction", selected, seed),
            "predicted_spice_yield_tonnes_per_day": predicted,
        }

    def simulate_environment(
        self,
        scenario_label: str = "nominal",
        total_available_reserves: float = 250000.0,
        total_harvest_budget_tonnes: float = 100.0,
        storm_throttle_threshold: float = 0.70,
        seed: int | None = None,
    ) -> dict[str, Any]:
        water_label = WATER_LABEL_MAP.get(scenario_label, scenario_label)
        spice_label = SPICE_LABEL_MAP.get(scenario_label, scenario_label)

        # 1. Water settlements (S1-S5)
        water_scenarios: dict[str, dict[str, Any]] = {}
        water_env: dict[str, dict[str, Any]] = {}
        for i, sid in enumerate(CANONICAL_SETTLEMENT_IDS):
            z_seed = (seed + i) if seed is not None else None
            rec = _select_by_label(WATER_SCENARIOS_CSV, "settlement_id", sid, water_label, z_seed)
            water_scenarios[sid] = rec
            water_env[sid] = _build_zone_environment(sid, "settlement", rec, z_seed)

        water_features = [
            build_water_feature_row(sid, water_scenarios[sid], grid_path=DEFAULT_GRID_PATH)
            for sid in CANONICAL_SETTLEMENT_IDS
        ]
        water_preds = {
            sid: round(float(pred), 2)
            for sid, pred in zip(CANONICAL_SETTLEMENT_IDS, self.predict_water(water_features))
        }
        zones = self.grid.get("zones", {})
        settlement_states = [
            {
                "settlement_id": sid,
                "settlement_name": zones.get(sid, {}).get("name", sid),
                "predicted_demand": water_preds[sid],
                "water_stock": float(water_scenarios[sid]["water_stock"]),
                "population": int(water_scenarios[sid]["population"]),
            }
            for sid in CANONICAL_SETTLEMENT_IDS
        ]
        water_opt = _annotate_water_status(
            optimize_water_distribution(
                settlement_states=settlement_states,
                total_available_reserves=total_available_reserves,
            )
        )

        # 2. Spice extraction zones (E1-E5)
        spice_scenarios: dict[str, dict[str, Any]] = {}
        spice_env: dict[str, dict[str, Any]] = {}
        for i, zid in enumerate(CANONICAL_EXTRACTION_IDS):
            z_seed = (seed + 100 + i) if seed is not None else None
            rec = _select_by_label(SPICE_SCENARIOS_CSV, "zone_id", zid, spice_label, z_seed)
            spice_scenarios[zid] = rec
            spice_env[zid] = _build_zone_environment(zid, "extraction", rec, z_seed)

        spice_features = [
            build_spice_feature_row(spice_scenarios[zid])
            for zid in CANONICAL_EXTRACTION_IDS
        ]
        spice_preds = {
            zid: round(float(pred), 4)
            for zid, pred in zip(CANONICAL_EXTRACTION_IDS, self.predict_spice(spice_features))
        }
        zone_states = [
            {
                "zone_id": zid,
                "zone_name": zones.get(zid, {}).get("name", zid),
                "predicted_spice_yield": spice_preds[zid],
                "sandstorm_intensity": spice_env[zid]["sandstorm_intensity"],
                "equipment_efficiency": float(spice_scenarios[zid]["equipment_efficiency"]),
                "operating_hours": float(spice_scenarios[zid]["operating_hours"]),
            }
            for zid in CANONICAL_EXTRACTION_IDS
        ]
        spice_opt = optimize_spice_extraction(
            zone_states=zone_states,
            total_harvest_budget_tonnes=total_harvest_budget_tonnes,
            storm_throttle_threshold=storm_throttle_threshold,
        )

        all_env = {**water_env, **spice_env}
        avg_storm = round(
            sum(z["sandstorm_intensity"] for z in spice_env.values()) / len(spice_env), 4
        )
        avg_wind_dir, avg_cardinal = _wind_direction(scenario_label, "GLOBAL", seed)

        return {
            "scenario_label": scenario_label,
            "global_environment": {
                "mean_extraction_sandstorm_intensity": avg_storm,
                "mean_extraction_risk_level": _risk_level(avg_storm),
                "prevailing_wind_direction_deg": avg_wind_dir,
                "prevailing_wind_direction_cardinal": avg_cardinal,
            },
            "environment": {
                "settlements": water_env,
                "extraction_zones": spice_env,
                "by_zone": all_env,
            },
            "predictions": {
                "water_demand_liters_per_day": water_preds,
                "spice_yield_tonnes_per_day": spice_preds,
            },
            "optimization": {
                "water": water_opt,
                "spice": spice_opt,
            },
        }

    def optimize_path(
        self,
        start: str | dict[str, int],
        goal: str | dict[str, int],
        scenario_label: str = "nominal",
        seed: int | None = None,
        mode: str = "balanced",
        avoid_high_sandstorm: bool = False,
        avoid_high_sandworm: bool = True,
        zone_storm_overrides: dict[str, float] | None = None,
        sandworm_status: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        env_payload = self.simulate_environment(scenario_label=scenario_label, seed=seed)
        storm_map = {
            zid: float(z["sandstorm_intensity"])
            for zid, z in env_payload["environment"]["by_zone"].items()
        }
        if zone_storm_overrides:
            storm_map.update(zone_storm_overrides)

        return find_optimal_path(
            grid_data=self.grid,
            start=start,
            goal=goal,
            zone_storm_intensity=storm_map,
            sandworm_status=sandworm_status,
            mode=mode,
            avoid_high_sandstorm=avoid_high_sandstorm,
            avoid_high_sandworm=avoid_high_sandworm,
        )
