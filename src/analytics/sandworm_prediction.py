"""Unified Sandworm activity classification, tracking, and risk prediction."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from src.analytics.sandworm_tracking import (
    DEFAULT_HERO_GRID_PATH,
    DEFAULT_PHYSICS_CONFIG_PATH,
    DEFAULT_SENSORS_PATH,
    SandwormTracker,
    assess_extraction_zone_risk,
    load_physics_config,
    load_sensors,
    multilaterate_position,
    predict_next_position,
)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = ROOT / "data/processed/sandworm_model.joblib"

CLASS_LABELS = ["No Activity", "Low Risk", "Medium Risk", "High Risk"]
RISK_ORDER = {label: idx for idx, label in enumerate(CLASS_LABELS)}
MODEL_FEATURES = [
    "zone_id",
    "x",
    "y",
    "background_noise",
    "vibration_reading",
    "signal_strength",
    "acoustic_reading",
]

_CACHE: dict[str, Any] = {}


def _load_model(model_path: Path | str = DEFAULT_MODEL):
    key = f"model:{Path(model_path).resolve()}"
    if key not in _CACHE:
        _CACHE[key] = joblib.load(Path(model_path))
    return _CACHE[key]


def _load_sensor_index(sensors_path: Path | str = DEFAULT_SENSORS_PATH) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    key = f"sensors:{Path(sensors_path).resolve()}"
    if key not in _CACHE:
        sensors = load_sensors(sensors_path)
        _CACHE[key] = (sensors, {str(s["sensor_id"]): s for s in sensors})
    return _CACHE[key]


def _load_physics(config_path: Path | str = DEFAULT_PHYSICS_CONFIG_PATH) -> dict[str, Any]:
    key = f"physics:{Path(config_path).resolve()}"
    if key not in _CACHE:
        _CACHE[key] = load_physics_config(config_path)
    return _CACHE[key]


def _empty_movement() -> dict[str, Any]:
    return {
        "speed": 0.0,
        "direction_deg": None,
        "direction_label": None,
        "velocity_x": 0.0,
        "velocity_y": 0.0,
        "displacement": 0.0,
        "trail": [],
    }


def _to_json_float(val: Any, default: float = 0.0, digits: int = 5) -> float:
    try:
        f = float(val)
        if not math.isfinite(f):
            return default
        return round(f, digits)
    except (TypeError, ValueError):
        return default


def _enrich_readings(
    sensor_readings: list[dict[str, Any]] | pd.DataFrame,
    sensor_index: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    records = (
        sensor_readings.to_dict(orient="records")
        if isinstance(sensor_readings, pd.DataFrame)
        else list(sensor_readings)
    )
    enriched: list[dict[str, Any]] = []
    for raw in records:
        row = dict(raw)
        sid = str(row.get("sensor_id", ""))
        meta = sensor_index.get(sid, {})

        x = row.get("x", row.get("col", meta.get("x")))
        y = row.get("y", row.get("row", meta.get("y")))
        if x is None or y is None:
            raise ValueError(f"Missing coordinates for sensor reading: {sid or row}")

        zone_id = row.get("zone_id", meta.get("zone_id"))
        if zone_id is None or (isinstance(zone_id, float) and math.isnan(zone_id)) or str(zone_id).strip() == "":
            zone_id = "OPEN_DESERT"

        background_noise = float(row.get("background_noise", 0.0))
        vibration = float(row.get("vibration_reading", background_noise))
        signal_strength = row.get("signal_strength")
        if signal_strength is None or (isinstance(signal_strength, float) and math.isnan(signal_strength)):
            signal_strength = max(0.0, vibration - background_noise)
        acoustic = row.get("acoustic_reading", 0.0)
        if acoustic is None or (isinstance(acoustic, float) and math.isnan(acoustic)):
            acoustic = 0.0

        enriched_row: dict[str, Any] = {
            "sensor_id": sid or f"S_{int(round(float(x)))}_{int(round(float(y)))}",
            "zone_id": str(zone_id),
            "zone_name": row.get("zone_name", meta.get("zone_name")),
            "x": float(x),
            "y": float(y),
            "col": int(round(float(x))),
            "row": int(round(float(y))),
            "background_noise": background_noise,
            "vibration_reading": vibration,
            "signal_strength": float(signal_strength),
            "acoustic_reading": float(acoustic),
        }
        if "arrival_time_s" in row and row["arrival_time_s"] is not None:
            enriched_row["arrival_time_s"] = float(row["arrival_time_s"])
        if "distance" in row and row["distance"] is not None:
            enriched_row["distance"] = float(row["distance"])
        if "time_s" in row and row["time_s"] is not None:
            enriched_row["time_s"] = float(row["time_s"])
        enriched.append(enriched_row)
    return enriched


def _summarize_frame_predictions(
    preds: np.ndarray,
    probas: np.ndarray,
    model_classes: list[str],
    enriched: list[dict[str, Any]],
) -> tuple[bool, float, str, dict[str, float]]:
    # Map model class ordering to canonical CLASS_LABELS ordering.
    class_idx = {str(c): i for i, c in enumerate(model_classes)}
    ordered_probs = np.zeros((len(enriched), len(CLASS_LABELS)), dtype=float)
    for j, label in enumerate(CLASS_LABELS):
        if label in class_idx:
            ordered_probs[:, j] = probas[:, class_idx[label]]

    # Overall frame risk = highest predicted risk among all sensors.
    pred_ranks = [RISK_ORDER.get(str(p), 0) for p in preds]
    max_rank = max(pred_ranks)
    risk_level = CLASS_LABELS[max_rank]

    # Pick the representative sensor: highest-risk tier, then strongest signal.
    candidates = [i for i, r in enumerate(pred_ranks) if r == max_rank]
    rep_idx = max(candidates, key=lambda i: enriched[i]["signal_strength"])

    # Frame activity probability = max P(any activity) across sensors.
    no_activity_col = 0
    activity_probs = 1.0 - ordered_probs[:, no_activity_col]
    activity_probability = float(np.clip(np.max(activity_probs), 0.0, 1.0))

    class_probabilities = {
        label: round(float(ordered_probs[rep_idx, j]), 5)
        for j, label in enumerate(CLASS_LABELS)
    }

    activity_detected = bool(risk_level != "No Activity")
    return activity_detected, round(activity_probability, 5), risk_level, class_probabilities


def _format_sensors_payload(
    enriched: list[dict[str, Any]],
    preds: np.ndarray,
    all_sensors: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_id = {r["sensor_id"]: (r, str(p)) for r, p in zip(enriched, preds)}
    output: list[dict[str, Any]] = []
    seen: set[str] = set()

    for s in all_sensors:
        sid = str(s["sensor_id"])
        seen.add(sid)
        if sid in by_id:
            r, pred_label = by_id[sid]
            output.append(
                {
                    "sensor_id": sid,
                    "zone_id": s.get("zone_id"),
                    "zone_name": s.get("zone_name"),
                    "row": int(s["row"]),
                    "col": int(s["col"]),
                    "x": float(s["x"]),
                    "y": float(s["y"]),
                    "vibration_reading": _to_json_float(r["vibration_reading"], digits=4),
                    "signal_strength": _to_json_float(r["signal_strength"], digits=4),
                    "acoustic_reading": _to_json_float(r["acoustic_reading"], digits=4),
                    "background_noise": _to_json_float(r["background_noise"], digits=4),
                    "risk_level": pred_label,
                }
            )
        else:
            output.append(
                {
                    "sensor_id": sid,
                    "zone_id": s.get("zone_id"),
                    "zone_name": s.get("zone_name"),
                    "row": int(s["row"]),
                    "col": int(s["col"]),
                    "x": float(s["x"]),
                    "y": float(s["y"]),
                    "vibration_reading": 0.0,
                    "signal_strength": 0.0,
                    "acoustic_reading": 0.0,
                    "background_noise": 0.0,
                    "risk_level": "No Activity",
                }
            )

    for sid, (r, pred_label) in by_id.items():
        if sid not in seen:
            output.append(
                {
                    "sensor_id": sid,
                    "zone_id": r["zone_id"],
                    "zone_name": r.get("zone_name"),
                    "row": int(r["row"]),
                    "col": int(r["col"]),
                    "x": float(r["x"]),
                    "y": float(r["y"]),
                    "vibration_reading": _to_json_float(r["vibration_reading"], digits=4),
                    "signal_strength": _to_json_float(r["signal_strength"], digits=4),
                    "acoustic_reading": _to_json_float(r["acoustic_reading"], digits=4),
                    "background_noise": _to_json_float(r["background_noise"], digits=4),
                    "risk_level": pred_label,
                }
            )
    return output


def predict_sandworm_status(
    sensor_readings: list[dict[str, Any]] | pd.DataFrame,
    tracker: SandwormTracker | None = None,
    delta_t: float = 1.0,
    *,
    model_path: Path | str = DEFAULT_MODEL,
    sensors_path: Path | str = DEFAULT_SENSORS_PATH,
    physics_config_path: Path | str = DEFAULT_PHYSICS_CONFIG_PATH,
    hero_grid_path: Path | str = DEFAULT_HERO_GRID_PATH,
) -> dict[str, Any]:
    """Run full sandworm detection, risk classification, localization, tracking, and alerts.

    Returns a JSON-serializable payload containing fields required by both
    the FastAPI/A* backend (Pranav) and the Three.js frontend (Nishthi).
    """
    model = _load_model(model_path)
    all_sensors, sensor_index = _load_sensor_index(sensors_path)
    physics_config = _load_physics(physics_config_path)

    enriched = _enrich_readings(sensor_readings, sensor_index)
    if not enriched:
        return {
            "activity_detected": False,
            "activity_probability": 0.0,
            "risk_level": "No Activity",
            "class_probabilities": {
                label: (1.0 if label == "No Activity" else 0.0)
                for label in CLASS_LABELS
            },
            "estimated_location": None,
            "movement": tracker.get_latest_state() if tracker is not None else _empty_movement(),
            "predicted_next_location": None,
            "affected_grid_cells": [],
            "extraction_zone_risks": [],
            "safety_alerts": [],
            "sensors": _format_sensors_payload([], np.array([]), all_sensors),
        }

    X = pd.DataFrame([{col: r[col] for col in MODEL_FEATURES} for r in enriched])
    preds = model.predict(X)
    probas = model.predict_proba(X)
    model_classes = [str(c) for c in model.classes_]

    activity_detected, activity_probability, risk_level, class_probabilities = (
        _summarize_frame_predictions(preds, probas, model_classes, enriched)
    )
    sensors_payload = _format_sensors_payload(enriched, preds, all_sensors)

    if not activity_detected:
        return {
            "activity_detected": False,
            "activity_probability": activity_probability,
            "risk_level": risk_level,
            "class_probabilities": class_probabilities,
            "estimated_location": None,
            "movement": tracker.get_latest_state() if tracker is not None else _empty_movement(),
            "predicted_next_location": None,
            "affected_grid_cells": [],
            "extraction_zone_risks": [],
            "safety_alerts": [],
            "sensors": sensors_payload,
        }

    # Multilateration to estimate current worm coordinates.
    loc_result = multilaterate_position(enriched, physics_config=physics_config)
    estimated_location = {
        "row": int(loc_result["row"]),
        "col": int(loc_result["col"]),
        "x": _to_json_float(loc_result["x"], digits=4),
        "y": _to_json_float(loc_result["y"], digits=4),
        "residual_error": _to_json_float(loc_result["residual_error"], digits=4),
    }

    frame_times = [r["time_s"] for r in enriched if "time_s" in r]
    frame_time_s = float(frame_times[0]) if frame_times else None

    if tracker is not None:
        movement = tracker.update_from_multilateration(loc_result, time_s=frame_time_s)
    else:
        single_tracker = SandwormTracker()
        movement = single_tracker.update_from_multilateration(loc_result, time_s=frame_time_s)

    pred_raw = predict_next_position(
        loc_result["x"],
        loc_result["y"],
        movement["velocity_x"],
        movement["velocity_y"],
        delta_t=float(delta_t),
    )
    predicted_next_location = {
        "row": int(pred_raw["row"]),
        "col": int(pred_raw["col"]),
        "x": _to_json_float(pred_raw["x"], digits=4),
        "y": _to_json_float(pred_raw["y"], digits=4),
        "delta_t": _to_json_float(pred_raw["delta_t"], digits=4),
    }

    risk_assessment = assess_extraction_zone_risk(
        loc_result,
        predicted_next_location,
        hero_grid_path=hero_grid_path,
        sensors_path=sensors_path,
    )

    return {
        "activity_detected": True,
        "activity_probability": activity_probability,
        "risk_level": risk_level,
        "class_probabilities": class_probabilities,
        "estimated_location": estimated_location,
        "movement": movement,
        "predicted_next_location": predicted_next_location,
        "affected_grid_cells": risk_assessment["affected_grid_cells"],
        "extraction_zone_risks": risk_assessment["extraction_zone_risks"],
        "safety_alerts": [str(a) for a in risk_assessment["safety_alerts"]],
        "sensors": sensors_payload,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True, help="JSON file of sensor readings")
    p.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    p.add_argument("--delta-t", type=float, default=1.0)
    a = p.parse_args()
    payload = json.loads(a.input.read_text(encoding="utf-8"))
    readings = payload if isinstance(payload, list) else payload.get("sensor_readings", [payload])
    result = predict_sandworm_status(readings, delta_t=a.delta_t, model_path=a.model)
    print(json.dumps(result, indent=2))
