"""Predict sandstorm intensity from environmental inputs."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = ROOT / "data/processed/sandstorm_model.joblib"
FEATURES = ["zone_id", "temperature", "wind_speed", "moisture"]


def predict_sandstorm(
    records: list[dict[str, Any]] | pd.DataFrame,
    model_path: Path | str = DEFAULT_MODEL,
) -> list[dict[str, Any]]:
    frame = records.copy() if isinstance(records, pd.DataFrame) else pd.DataFrame(records)
    if frame.empty:
        return []

    missing = [c for c in FEATURES if c not in frame.columns]
    if missing:
        raise ValueError(f"Missing features: {missing}")

    numeric_frame = frame[["temperature", "wind_speed", "moisture"]].apply(
        pd.to_numeric, errors="coerce"
    )
    if numeric_frame.isna().any().any():
        raise ValueError("Sandstorm prediction inputs contain missing or non-numeric values.")
    values_arr = numeric_frame.to_numpy(dtype=float)
    if not all(math.isfinite(x) for row in values_arr for x in row):
        raise ValueError("Sandstorm prediction inputs must be finite.")

    model_input = frame[FEATURES].copy()
    model_input[["temperature", "wind_speed", "moisture"]] = numeric_frame

    model = joblib.load(Path(model_path))
    values = model.predict(model_input)

    output: list[dict[str, Any]] = []
    for row, value in zip(frame.to_dict(orient="records"), values):
        intensity = float(min(1.0, max(0.0, value)))
        risk = "Low" if intensity < 0.33 else ("Medium" if intensity < 0.66 else "High")
        output.append(
            {
                "zone_id": row["zone_id"],
                "sandstorm_intensity": round(intensity, 4),
                "risk_level": risk,
            }
        )
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    a = p.parse_args()
    payload = json.loads(a.input.read_text(encoding="utf-8"))
    records = payload if isinstance(payload, list) else payload.get("records", [payload])
    print(json.dumps(predict_sandstorm(records, a.model), indent=2))
