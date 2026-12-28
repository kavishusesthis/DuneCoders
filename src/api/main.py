from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd

from src.analytics.spice_scenarios import DEFAULT_SCENARIOS_CSV as SPICE_SCENARIOS_CSV
from src.analytics.water_scenarios import DEFAULT_SCENARIOS_CSV as WATER_SCENARIOS_CSV
from src.api.schemas import (
    EnvironmentScenarioRequest,
    PathOptimizeRequest,
    SandstormPredictionRequest,
    SandstormPredictionResponse,
    SandwormPredictionRequest,
    SandwormStepRequest,
    SensorNode,
    SpiceOptimizeRequest,
    SpicePredictionRequest,
    SpicePredictionResponse,
    SpiceSimulateRequest,
    WaterOptimizeRequest,
    WaterPredictionRequest,
    WaterPredictionResponse,
    WaterSimulateRequest,
)
from src.api.services import AppState
from src.optimization.spice_optimizer import optimize_spice_extraction
from src.optimization.water_optimizer import optimize_water_distribution

state = AppState()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    state.load_all()
    yield


app = FastAPI(
    title="DuneCoders — Arrakis Pulse API",
    version="1.0.0",
    description="FastAPI backend connecting the Arrakis grid, sensors, ML models, scenarios, optimizers, and A* pathfinding.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "grid_loaded": bool(state.grid),
        "sensors_loaded": len(state.sensors),
        "water_model_loaded": state.water_model is not None,
        "spice_model_loaded": state.spice_model is not None,
        "sandstorm_model_loaded": state.sandstorm_model is not None,
        "sandworm_model_loaded": state.sandworm_model is not None,
    }


# --- Environment / Grid & Sensors ---
@app.get("/api/grid")
def get_grid() -> dict[str, Any]:
    return state.grid


@app.get("/api/zones")
def get_zones() -> dict[str, Any]:
    return {
        "facilities": state.grid.get("facilities", {}),
        "zones": state.grid.get("zones", {}),
    }


@app.get("/api/zones/{zone_id}")
def get_zone(zone_id: str) -> dict[str, Any]:
    if zone_id == "BASE":
        return {"zone_id": "BASE", **state.grid.get("facilities", {}).get("BASE", {})}
    zones = state.grid.get("zones", {})
    if zone_id not in zones:
        raise HTTPException(status_code=404, detail=f"Zone '{zone_id}' not found.")
    return {"zone_id": zone_id, **zones[zone_id]}


@app.get("/api/sensors", response_model=list[SensorNode])
def list_sensors(
    zone_id: str | None = Query(default=None, description="Filter by zone ID (e.g. BASE, S1, E1)"),
    sensor_type: str | None = Query(default=None, description="Filter by sensor type (e.g. vibration)"),
) -> list[dict[str, Any]]:
    return state.get_sensors(zone_id=zone_id, sensor_type=sensor_type)


# --- ML Predictions ---
@app.post("/api/predict/water", response_model=WaterPredictionResponse)
def predict_water(payload: WaterPredictionRequest) -> WaterPredictionResponse:
    pred = state.predict_water([payload.model_dump()])[0]
    return WaterPredictionResponse(
        settlement_id=payload.settlement_id,
        predicted_water_demand=pred,
    )


@app.post("/api/predict/spice", response_model=SpicePredictionResponse)
def predict_spice(payload: SpicePredictionRequest) -> SpicePredictionResponse:
    pred = state.predict_spice([payload.model_dump()])[0]
    return SpicePredictionResponse(
        zone_id=payload.zone_id,
        predicted_spice_yield=pred,
    )


@app.post("/api/predict/sandstorm", response_model=SandstormPredictionResponse)
def predict_sandstorm(payload: SandstormPredictionRequest) -> SandstormPredictionResponse:
    try:
        result = state.predict_sandstorm([payload.model_dump()])[0]
        return SandstormPredictionResponse(**result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/predict/sandworm")
def predict_sandworm(payload: SandwormPredictionRequest) -> dict[str, Any]:
    try:
        readings = [r.model_dump(exclude_none=True) for r in payload.sensor_readings]
        return state.predict_sandworm(
            sensor_readings=readings,
            delta_t=payload.delta_t,
            use_tracker=payload.use_tracker,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/sandworm/step")
def step_sandworm(payload: SandwormStepRequest) -> dict[str, Any]:
    try:
        return state.step_sandworm_simulation(
            scenario_label=payload.scenario_label,
            delta_t=payload.delta_t,
            speed=payload.speed,
            attraction_strength=payload.attraction_strength,
            random_turn_std_deg=payload.random_turn_std_deg,
            buffer_cells=payload.buffer_cells,
            seed=payload.seed,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/sandworm/tracker/reset")
def reset_sandworm_tracker() -> dict[str, str]:
    state.reset_sandworm_tracker()
    return {"status": "reset"}


# --- Optimization & Pathfinding ---
@app.post("/api/optimize/water")
def optimize_water(payload: WaterOptimizeRequest) -> dict[str, Any]:
    try:
        result = optimize_water_distribution(
            settlement_states=[s.model_dump() for s in payload.settlement_states],
            total_available_reserves=payload.total_available_reserves,
            target_buffer_days=payload.target_buffer_days,
            reserve_buffer_pct=payload.reserve_buffer_pct,
            allow_emergency_drawdown=payload.allow_emergency_drawdown,
        )
        status = result["summary"]["overall_status"]
        result["summary"]["is_error"] = status == "critical_shortage"
        result["summary"]["status_note"] = (
            "Buffer constrained is a valid non-error state when immediate 1-day demand is met."
            if status == "buffer_constrained"
            else None
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/optimize/spice")
def optimize_spice(payload: SpiceOptimizeRequest) -> dict[str, Any]:
    try:
        return optimize_spice_extraction(
            zone_states=[z.model_dump() for z in payload.zone_states],
            total_harvest_budget_tonnes=payload.total_harvest_budget_tonnes,
            storm_throttle_threshold=payload.storm_throttle_threshold,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/optimize/path")
def optimize_path(payload: PathOptimizeRequest) -> dict[str, Any]:
    try:
        return state.optimize_path(
            start=payload.start,
            goal=payload.goal,
            scenario_label=payload.scenario_label,
            seed=payload.seed,
            mode=payload.mode,
            avoid_high_sandstorm=payload.avoid_high_sandstorm,
            avoid_high_sandworm=payload.avoid_high_sandworm,
            zone_storm_overrides=payload.zone_storm_overrides,
            sandworm_status=payload.sandworm_status,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Scenarios & Simulations ---
@app.get("/api/scenarios/water")
def list_water_scenarios(
    settlement_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
) -> list[dict[str, Any]]:
    if not WATER_SCENARIOS_CSV.exists():
        raise HTTPException(status_code=404, detail="water_simulation_scenarios.csv not found.")
    df = pd.read_csv(WATER_SCENARIOS_CSV)
    if settlement_id:
        df = df[df["settlement_id"] == settlement_id]
    return df.head(limit).to_dict(orient="records")


@app.get("/api/scenarios/spice")
def list_spice_scenarios(
    zone_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
) -> list[dict[str, Any]]:
    if not SPICE_SCENARIOS_CSV.exists():
        raise HTTPException(status_code=404, detail="spice_extraction_scenarios.csv not found.")
    df = pd.read_csv(SPICE_SCENARIOS_CSV)
    if zone_id:
        df = df[df["zone_id"] == zone_id]
    return df.head(limit).to_dict(orient="records")


@app.post("/api/simulate/water")
def simulate_water(payload: WaterSimulateRequest) -> dict[str, Any]:
    try:
        return state.simulate_water(
            settlement_id=payload.settlement_id,
            scenario_id=payload.scenario_id,
            total_available_reserves=payload.total_available_reserves,
            seed=payload.seed,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/simulate/spice")
def simulate_spice(payload: SpiceSimulateRequest) -> dict[str, Any]:
    try:
        return state.simulate_spice(
            zone_id=payload.zone_id,
            scenario_id=payload.scenario_id,
            seed=payload.seed,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/environment/scenario")
def simulate_environment(payload: EnvironmentScenarioRequest) -> dict[str, Any]:
    try:
        return state.simulate_environment(
            scenario_label=payload.scenario_label,
            total_available_reserves=payload.total_available_reserves,
            total_harvest_budget_tonnes=payload.total_harvest_budget_tonnes,
            storm_throttle_threshold=payload.storm_throttle_threshold,
            seed=payload.seed,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# --- Contracts, Metrics & Dataset Summary ---
@app.get("/api/contracts/water")
def get_water_contract() -> dict[str, Any]:
    return state.water_contract


@app.get("/api/contracts/spice")
def get_spice_contract() -> dict[str, Any]:
    return state.spice_contract


@app.get("/api/contracts/sandstorm")
def get_sandstorm_contract() -> dict[str, Any]:
    return state.sandstorm_contract


@app.get("/api/contracts/sandworm")
def get_sandworm_contract() -> dict[str, Any]:
    return state.sandworm_contract


@app.get("/api/metrics/water")
def get_water_metrics() -> dict[str, Any]:
    return state.water_metrics


@app.get("/api/metrics/spice")
def get_spice_metrics() -> dict[str, Any]:
    return state.spice_metrics


@app.get("/api/metrics/sandstorm")
def get_sandstorm_metrics() -> dict[str, Any]:
    return state.sandstorm_metrics


@app.get("/api/metrics/sandworm")
def get_sandworm_metrics() -> dict[str, Any]:
    return state.sandworm_metrics


@app.get("/api/config/sandworm-physics")
def get_sandworm_physics_config() -> dict[str, Any]:
    return state.sandworm_physics_config


@app.get("/api/dataset/summary")
def get_dataset_summary() -> dict[str, Any]:
    return state.water_dataset_summary
