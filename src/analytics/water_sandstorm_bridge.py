"""Bridge between Water scenario inputs (S1-S5) and Sandstorm predictions (E1-E5)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.analytics.sandstorm_prediction import DEFAULT_MODEL as DEFAULT_SANDSTORM_MODEL_PATH
from src.analytics.sandstorm_prediction import predict_sandstorm

SETTLEMENT_TO_STORM_ZONE: dict[str, str] = {
    "S1": "E1",
    "S2": "E2",
    "S3": "E3",
    "S4": "E4",
    "S5": "E5",
}


def build_sandstorm_records(
    rows: list[dict[str, Any]],
    wind_kmh_to_ms: bool = True,
) -> list[dict[str, Any]]:
    """Convert Water scenario rows to Sandstorm model inputs without mutating originals."""
    records: list[dict[str, Any]] = []
    for row in rows:
        sid = str(row["settlement_id"])
        if sid not in SETTLEMENT_TO_STORM_ZONE:
            raise ValueError(f"Unsupported settlement_id for sandstorm bridge: {sid!r}")

        wind_val = float(row["wind_speed"])
        if wind_kmh_to_ms:
            wind_val = wind_val / 3.6

        moisture_pct = max(0.0, min(100.0, float(row["moisture"]) * 100.0))
        records.append(
            {
                "zone_id": SETTLEMENT_TO_STORM_ZONE[sid],
                "temperature": float(row["temperature"]),  # Already °C; do not rescale
                "wind_speed": wind_val,
                "moisture": moisture_pct,
            }
        )
    return records


def predict_water_sandstorm_intensities(
    rows: list[dict[str, Any]],
    model_path: Path | str = DEFAULT_SANDSTORM_MODEL_PATH,
    wind_kmh_to_ms: bool = True,
) -> list[float]:
    """Predict [0, 1] sandstorm_intensity values for Water scenario rows."""
    if not rows:
        return []
    storm_records = build_sandstorm_records(rows, wind_kmh_to_ms=wind_kmh_to_ms)
    preds = predict_sandstorm(storm_records, model_path=model_path)
    return [float(min(1.0, max(0.0, p["sandstorm_intensity"]))) for p in preds]