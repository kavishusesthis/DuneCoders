from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field

SettlementId = Literal["S1", "S2", "S3", "S4", "S5"]
ExtractionZoneId = Literal["E1", "E2", "E3", "E4", "E5"]
ScenarioLabel = Literal[
    "heatwave",
    "sandstorm",
    "dry_conditions",
    "nominal",
    "high_efficiency",
    "high_recovery",
]


# ---------------------------------------------------------------------------
# Sensors
# ---------------------------------------------------------------------------
class SensorNode(BaseModel):
    sensor_id: str
    zone_id: str | None = None
    zone_name: str
    x: int
    y: int
    row: int
    col: int
    sensor_type: str
    optional_channels: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Predictions (Direct ML Models)
# ---------------------------------------------------------------------------
class WaterPredictionRequest(BaseModel):
    settlement_id: SettlementId
    avg_elevation: float = Field(..., ge=0.0, le=1.0)
    favourable_terrain_pct: float = Field(..., ge=0.7, le=1.0)
    distance_from_base: float = Field(..., ge=0.0, le=71.0)
    temperature: float = Field(..., ge=18.0, le=54.0)
    wind_speed: float = Field(..., ge=2.0, le=75.0)
    moisture: float = Field(..., ge=0.05, le=0.45)
    solar_irradiance: float = Field(..., ge=150.0, le=1050.0)
    sandstorm_intensity: float = Field(..., ge=0.0, le=1.0)
    population: int = Field(..., ge=350, le=2500)
    water_stock: float = Field(..., ge=5000.0, le=250000.0)
    daily_consumption: float = Field(..., ge=7000.0, le=220000.0)
    recycling_efficiency: float = Field(..., ge=0.55, le=0.95)
    infrastructure_health: float = Field(..., ge=0.5, le=1.0)


class WaterPredictionResponse(BaseModel):
    settlement_id: SettlementId
    predicted_water_demand: float
    unit: str = "Liters/day"


class SpicePredictionRequest(BaseModel):
    zone_id: ExtractionZoneId
    avg_elevation: float = Field(..., ge=0.0, le=2.0)
    elevation_variance: float = Field(..., ge=0.0, le=1.0)
    area_cells: int = Field(..., ge=1, le=10000)
    favourable_terrain_pct: float = Field(..., ge=0.0, le=1.0)
    spice_density: float = Field(..., ge=0.05, le=1.0)
    deposit_depth: float = Field(..., ge=0.5, le=12.0)
    temperature: float = Field(..., ge=-10.0, le=60.0)
    wind_speed: float = Field(..., ge=0.0, le=50.0)
    moisture: float = Field(..., ge=0.0, le=100.0)
    sandstorm_intensity: float = Field(..., ge=0.0, le=1.0)
    equipment_efficiency: float = Field(..., ge=0.30, le=1.0)
    operating_hours: float = Field(..., ge=1.0, le=24.0)


class SpicePredictionResponse(BaseModel):
    zone_id: ExtractionZoneId
    predicted_spice_yield: float
    unit: str = "tonnes/day"


class SandstormPredictionRequest(BaseModel):
    zone_id: ExtractionZoneId
    temperature: float
    wind_speed: float = Field(..., ge=0.0)
    moisture: float = Field(..., ge=0.0, le=100.0)


class SandstormPredictionResponse(BaseModel):
    zone_id: ExtractionZoneId
    sandstorm_intensity: float = Field(..., ge=0.0, le=1.0)
    risk_level: Literal["Low", "Medium", "High"]


class SandwormSensorReading(BaseModel):
    sensor_id: str | None = None
    zone_id: str | None = None
    zone_name: str | None = None
    x: float | None = None
    y: float | None = None
    row: int | None = None
    col: int | None = None
    background_noise: float = 0.0
    vibration_reading: float | None = None
    signal_strength: float | None = None
    acoustic_reading: float = 0.0
    arrival_time_s: float | None = None
    time_s: float | None = None


class SandwormPredictionRequest(BaseModel):
    sensor_readings: list[SandwormSensorReading] = Field(..., min_length=1)
    delta_t: float = Field(default=1.0, gt=0.0)
    use_tracker: bool = True


class SandwormStepRequest(BaseModel):
    scenario_label: ScenarioLabel = "nominal"
    delta_t: float = Field(default=1.0, gt=0.0)
    speed: float = Field(default=1.8, gt=0.0)
    attraction_strength: float = Field(default=0.35, ge=0.0, le=1.0)
    random_turn_std_deg: float = Field(default=28.0, ge=0.0, le=180.0)
    buffer_cells: int = Field(default=2, ge=0, le=5)
    seed: int | None = None


# ---------------------------------------------------------------------------
# Optimization & Pathfinding
# ---------------------------------------------------------------------------
class SettlementStateInput(BaseModel):
    settlement_id: SettlementId
    settlement_name: str | None = None
    predicted_demand: float = Field(..., ge=0.0)
    water_stock: float = Field(..., ge=0.0)
    priority_weight: float = Field(default=1.0, gt=0.0)
    population: int | None = Field(default=None, ge=0)


class WaterOptimizeRequest(BaseModel):
    settlement_states: list[SettlementStateInput] = Field(..., min_length=1)
    total_available_reserves: float = Field(..., ge=0.0)
    target_buffer_days: float = Field(default=2.0, ge=1.0)
    reserve_buffer_pct: float = Field(default=0.10, ge=0.0, le=0.9)
    allow_emergency_drawdown: bool = True


class ZoneStateInput(BaseModel):
    zone_id: ExtractionZoneId
    zone_name: str | None = None
    predicted_spice_yield: float = Field(..., ge=0.0)
    sandstorm_intensity: float = Field(default=0.0, ge=0.0, le=1.0)
    equipment_efficiency: float = Field(default=0.85, ge=0.0, le=1.0)
    operating_hours: float = Field(default=12.0, ge=0.0, le=24.0)


class SpiceOptimizeRequest(BaseModel):
    zone_states: list[ZoneStateInput] = Field(..., min_length=1)
    total_harvest_budget_tonnes: float = Field(..., ge=0.0)
    storm_throttle_threshold: float = Field(default=0.70, ge=0.0, le=1.0)


class PathOptimizeRequest(BaseModel):
    start: str | dict[str, int]
    goal: str | dict[str, int]
    scenario_label: ScenarioLabel = "nominal"
    seed: int | None = None
    mode: Literal["fastest", "balanced", "safest"] = "balanced"
    avoid_high_sandstorm: bool = False
    avoid_high_sandworm: bool = True
    zone_storm_overrides: dict[str, float] | None = None
    sandworm_status: dict | None = None


# ---------------------------------------------------------------------------
# Scenarios & Simulations
# ---------------------------------------------------------------------------
class WaterSimulateRequest(BaseModel):
    settlement_id: SettlementId
    scenario_id: str | None = None
    total_available_reserves: float = Field(default=250000.0, ge=0.0)
    seed: int | None = None


class SpiceSimulateRequest(BaseModel):
    zone_id: ExtractionZoneId
    scenario_id: str | None = None
    seed: int | None = None


# ---------------------------------------------------------------------------
# Environment (Three.js Visual Effects)
# ---------------------------------------------------------------------------
class ZoneEnvironment(BaseModel):
    zone_id: str
    zone_type: Literal["settlement", "extraction"]
    scenario_id: str | None = None
    scenario_label: str
    temperature_c: float
    wind_speed_ms: float
    wind_speed_kmh: float
    wind_direction_deg: float = Field(..., ge=0.0, lt=360.0)
    wind_direction_cardinal: str
    moisture_pct: float = Field(..., ge=0.0, le=100.0)
    moisture_ratio: float = Field(..., ge=0.0, le=1.0)
    sandstorm_intensity: float = Field(..., ge=0.0, le=1.0)
    sandstorm_risk_level: Literal["Low", "Medium", "High"]


class EnvironmentScenarioRequest(BaseModel):
    scenario_label: ScenarioLabel = "nominal"
    total_available_reserves: float = Field(default=250000.0, ge=0.0)
    total_harvest_budget_tonnes: float = Field(default=100.0, ge=0.0)
    storm_throttle_threshold: float = Field(default=0.70, ge=0.0, le=1.0)
    seed: int | None = None




