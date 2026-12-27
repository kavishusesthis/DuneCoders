from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from src.analytics.spice_model import (
    DEFAULT_CONTRACT_PATH as SPICE_CONTRACT_PATH,
    DEFAULT_METRICS_PATH as SPICE_METRICS_PATH,
    DEFAULT_MODEL_PATH as SPICE_MODEL_PATH,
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

REPO_ROOT = Path(__file__).resolve().parents[2]
WATER_SUMMARY_PATH = REPO_ROOT / "data" / "processed" / "water_dataset_summary.json"
SENSORS_PATH = REPO_ROOT / "data" / "raw" / "sandworm_sensors.json"


def _read_json(path: Path) -> Any:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


class AppState:
    """Holds preloaded grid data, sensors, ML pipelines, contracts, and metrics."""

    def __init__(self) -> None:
        self.grid: dict[str, Any] = {}
        self.sensors: list[dict[str, Any]] = []
        self.water_model: Any = None
        self.spice_model: Any = None
        self.water_contract: dict[str, Any] = {}
        self.spice_contract: dict[str, Any] = {}
        self.water_metrics: dict[str, Any] = {}
        self.spice_metrics: dict[str, Any] = {}
        self.water_dataset_summary: dict[str, Any] = {}

    def load_all(self) -> None:
        if not DEFAULT_GRID_PATH.exists():
            raise FileNotFoundError(f"Grid file not found: {DEFAULT_GRID_PATH}")
        if not WATER_MODEL_PATH.exists():
            raise FileNotFoundError(f"Water model not found: {WATER_MODEL_PATH}")
        if not SPICE_MODEL_PATH.exists():
            raise FileNotFoundError(f"Spice model not found: {SPICE_MODEL_PATH}")

        self.grid = _read_json(DEFAULT_GRID_PATH)
        self.sensors = _read_json(SENSORS_PATH) if SENSORS_PATH.exists() else []
        self.water_model = joblib.load(WATER_MODEL_PATH)
        self.spice_model = joblib.load(SPICE_MODEL_PATH)
        self.water_contract = _read_json(WATER_CONTRACT_PATH)
        self.spice_contract = _read_json(SPICE_CONTRACT_PATH)
        self.water_metrics = _read_json(WATER_METRICS_PATH)
        self.spice_metrics = _read_json(SPICE_METRICS_PATH)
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

        optimization = optimize_water_distribution(
            settlement_states=settlement_states,
            total_available_reserves=total_available_reserves,
        )
        selected_allocation = next(
            a for a in optimization["allocations"] if a["settlement_id"] == settlement_id
        )
        return {
            "selected_settlement_id": settlement_id,
            "selected_scenario": selected,
            "settlement_metadata": metadata,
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
            "predicted_spice_yield_tonnes_per_day": predicted,
        }