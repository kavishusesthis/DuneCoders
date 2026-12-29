"""Pure-math sandworm localization, movement tracking, prediction, and zone risk.

Coordinate convention (matching data/raw/hero_grid.json and data/raw/sandworm_sensors.json):
- 50x50 grid with indices in [0, 49]
- x = col (east-west, +x is East)
- y = row (south-north, +y is North; grid_matrix[y][x])
- Angles are measured counter-clockwise from East (+x):
  0° = E, 45° = NE, 90° = N, 135° = NW, 180° = W, 225° = SW, 270° = S, 315° = SE.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Sequence

import numpy as np

try:
    from scipy.optimize import least_squares as _scipy_least_squares
except ImportError:  # pragma: no cover - fallback tested separately
    _scipy_least_squares = None

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SENSORS_PATH = ROOT / "data/raw/sandworm_sensors.json"
DEFAULT_HERO_GRID_PATH = ROOT / "data/raw/hero_grid.json"
DEFAULT_PHYSICS_CONFIG_PATH = ROOT / "data/processed/sandworm_physics_config.json"

GRID_SIZE = 50
GRID_MIN = 0
GRID_MAX = GRID_SIZE - 1

DEFAULT_PHYSICS_CONFIG: dict[str, Any] = {
    "wave_speed": 2.5,
    "reference_amplitude": 100.0,
    "attenuation_model": "exponential",
    "attenuation_coeff": 0.08,
    "attenuation_distance_offset": 1.0,
    "spreading_exponent": 1.0,
    "background_noise_std": 0.5,
    "signal_noise_std": 1.0,
    "arrival_time_noise_std": 0.15,
}

_COMPASS_LABELS = ("E", "NE", "N", "NW", "W", "SW", "S", "SE")


def _clamp(value: float, low: float = GRID_MIN, high: float = GRID_MAX) -> float:
    return float(min(high, max(low, value)))


def load_physics_config(
    config_path: Path | str = DEFAULT_PHYSICS_CONFIG_PATH,
) -> dict[str, Any]:
    """Load physics parameters from JSON, filling any missing keys with defaults."""
    config = dict(DEFAULT_PHYSICS_CONFIG)
    path = Path(config_path)
    if path.exists():
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            config.update(loaded)
    return config


def load_sensors(
    sensors_path: Path | str = DEFAULT_SENSORS_PATH,
) -> list[dict[str, Any]]:
    """Load sensor definitions from data/raw/sandworm_sensors.json."""
    path = Path(sensors_path)
    return json.loads(path.read_text(encoding="utf-8"))


def load_zones(
    hero_grid_path: Path | str = DEFAULT_HERO_GRID_PATH,
    sensors_path: Path | str = DEFAULT_SENSORS_PATH,
) -> dict[str, dict[str, Any]]:
    """Load facilities (BASE) and zones (S1-S5, E1-E5) with anchor [x, y] coords."""
    zones: dict[str, dict[str, Any]] = {}
    grid_path = Path(hero_grid_path)

    if grid_path.exists():
        data = json.loads(grid_path.read_text(encoding="utf-8"))
        for zone_id, info in data.get("facilities", {}).items():
            anchor = info.get("anchor")
            if anchor and len(anchor) == 2:
                x, y = float(anchor[0]), float(anchor[1])
                zones[zone_id] = {
                    "zone_id": zone_id,
                    "name": info.get("name", zone_id),
                    "type": info.get("type", "facility"),
                    "x": x,
                    "y": y,
                    "row": int(round(y)),
                    "col": int(round(x)),
                }
        for zone_id, info in data.get("zones", {}).items():
            anchor = info.get("anchor")
            if anchor and len(anchor) == 2:
                x, y = float(anchor[0]), float(anchor[1])
                zones[zone_id] = {
                    "zone_id": zone_id,
                    "name": info.get("name", zone_id),
                    "type": info.get("type", "zone"),
                    "x": x,
                    "y": y,
                    "row": int(round(y)),
                    "col": int(round(x)),
                }
        return zones

    # Fallback: build zone anchors from sensor records if hero_grid.json is absent.
    for sensor in load_sensors(sensors_path):
        zone_id = sensor.get("zone_id")
        if not zone_id:
            continue
        x = float(sensor["x"])
        y = float(sensor["y"])
        if zone_id == "BASE":
            ztype = "operational_base"
        elif zone_id.startswith("E"):
            ztype = "extraction"
        elif zone_id.startswith("S"):
            ztype = "settlement"
        else:
            ztype = "zone"
        zones[zone_id] = {
            "zone_id": zone_id,
            "name": sensor.get("zone_name", zone_id),
            "type": ztype,
            "x": x,
            "y": y,
            "row": int(round(y)),
            "col": int(round(x)),
        }
    return zones


def _extract_xy(item: dict[str, Any] | Sequence[float]) -> tuple[float, float]:
    """Extract (x, y) coordinates from a dict or (x, y) pair."""
    if isinstance(item, dict):
        if "x" in item and "y" in item:
            return float(item["x"]), float(item["y"])
        if "col" in item and "row" in item:
            return float(item["col"]), float(item["row"])
        raise ValueError("Position dict must contain ('x', 'y') or ('row', 'col').")
    if len(item) == 2:
        return float(item[0]), float(item[1])
    raise ValueError("Position must be a dict or a 2-element (x, y) sequence.")


def _signal_to_distance(signal_strength: float, config: dict[str, Any]) -> float | None:
    """Invert a physics attenuation model from signal strength to distance."""
    if not math.isfinite(signal_strength) or signal_strength <= 0.0:
        return None

    ref_amp = float(
        config.get(
            "reference_amplitude",
            config.get("base_amplitude", DEFAULT_PHYSICS_CONFIG["reference_amplitude"]),
        )
    )
    if ref_amp <= 0.0:
        return None

    ratio = min(max(signal_strength / ref_amp, 1e-6), 1.0)
    att_cfg = config.get("attenuation", {}) if isinstance(config.get("attenuation"), dict) else {}
    if "attenuation_alpha" in att_cfg and "distance_scale" in att_cfg:
        # Exact model: S(d) = A * exp(-alpha * d) / (1.0 + d / distance_scale)
        k = float(att_cfg["attenuation_alpha"])
        d0 = max(float(att_cfg["distance_scale"]), 1e-6)
        lo, hi = 0.0, 100.0
        for _ in range(48):
            mid = 0.5 * (lo + hi)
            pred = math.exp(-k * mid) / (1.0 + mid / d0)
            if pred > ratio:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    model = str(config.get("attenuation_model", "")).lower().strip()

    coeff = config.get(
        "attenuation_coeff",
        config.get("attenuation_rate", config.get("decay_rate", att_cfg.get("attenuation_alpha"))),
    )
    offset = float(
        config.get(
            "attenuation_distance_offset",
            config.get("reference_distance", config.get("distance_offset", att_cfg.get("distance_scale", 1.0))),
        )
    )
    exponent = config.get(
        "spreading_exponent",
        config.get("attenuation_exponent", config.get("power_exponent")),
    )

    if model == "inverse_square":
        return math.sqrt(max(0.0, (ref_amp / signal_strength) - offset**2))

    if model in {"inverse_power", "power_law"} and exponent is not None and float(exponent) > 0:
        p = float(exponent)
        return max(0.0, (ref_amp / signal_strength) ** (1.0 / p) - offset)

    if model == "exponential" and coeff is not None and float(coeff) > 0:
        return max(0.0, -math.log(ratio) / float(coeff))

    if coeff is not None and float(coeff) > 0 and exponent is not None and float(exponent) > 0:
        # Combined model: S(d) = A * exp(-k * d) / (1 + d / d0)^p
        k = float(coeff)
        p = float(exponent)
        d0 = max(offset, 1e-6)
        lo, hi = 0.0, 100.0
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            pred = math.exp(-k * mid) / ((1.0 + mid / d0) ** p)
            if pred > ratio:
                lo = mid
            else:
                hi = mid
        return 0.5 * (lo + hi)

    if coeff is not None and float(coeff) > 0:
        return max(0.0, -math.log(ratio) / float(coeff))

    if exponent is not None and float(exponent) > 0:
        p = float(exponent)
        return max(0.0, (ref_amp / signal_strength) ** (1.0 / p) - offset)

    # Default exponential fallback
    return max(0.0, -math.log(ratio) / DEFAULT_PHYSICS_CONFIG["attenuation_coeff"])


def estimate_distance_from_reading(
    reading: dict[str, Any],
    physics_config: dict[str, Any] | None = None,
    *,
    mode: str = "auto",
    reference_time_s: float | None = None,
) -> tuple[float | None, float, str | None]:
    """Estimate sensor-to-worm distance from one reading.

    Returns (distance, weight, source_name).
    """
    cfg = physics_config if physics_config is not None else DEFAULT_PHYSICS_CONFIG
    wave_speed = float(cfg.get("wave_speed", DEFAULT_PHYSICS_CONFIG["wave_speed"]))

    def _valid_float(key: str) -> float | None:
        val = reading.get(key)
        if val is None:
            return None
        try:
            fval = float(val)
        except (TypeError, ValueError):
            return None
        return fval if math.isfinite(fval) else None

    if mode in {"auto", "distance"}:
        for key in ("distance", "estimated_distance", "d"):
            d_val = _valid_float(key)
            if d_val is not None and d_val >= 0.0:
                weight = 1.0 / (1.0 + 0.05 * d_val)
                return d_val, weight, "distance"
        if mode == "distance":
            return None, 0.0, None

    if mode in {"auto", "arrival_time"}:
        for key in ("arrival_time_s", "arrival_time"):
            t_val = _valid_float(key)
            if t_val is not None and t_val >= 0.0 and wave_speed > 0.0:
                if reference_time_s is not None:
                    t_rel = t_val - reference_time_s
                else:
                    t_rel = t_val
                if t_rel < 0.0:
                    continue
                d_val = t_rel * wave_speed
                sig = _valid_float("signal_strength")
                weight = max(0.2, sig) if (sig is not None and sig > 0) else 1.0 / (1.0 + 0.03 * d_val)
                return d_val, weight, "arrival_time_s"
        if mode == "arrival_time":
            return None, 0.0, None

    if mode in {"auto", "signal_strength"}:
        sig = _valid_float("signal_strength")
        if sig is None:
            sig = _valid_float("vibration_reading")
        if sig is not None and sig > 0.0:
            d_val = _signal_to_distance(sig, cfg)
            if d_val is not None:
                weight = max(0.1, math.sqrt(sig))
                return d_val, weight, "signal_strength"

    return None, 0.0, None


def _numpy_gauss_newton(
    xs: np.ndarray,
    ys: np.ndarray,
    ds: np.ndarray,
    ws: np.ndarray,
    init: np.ndarray,
    grid_min: float,
    grid_max: float,
    max_iter: int = 60,
    tol: float = 1e-6,
) -> tuple[np.ndarray, bool]:
    """Damped Gauss-Newton (Levenberg-Marquardt) fallback when SciPy is absent."""
    pos = init.astype(float).copy()
    lam = 1e-2
    sqrt_w = np.sqrt(ws)
    eps = 1e-8
    converged = False

    def _residual(p: np.ndarray) -> np.ndarray:
        dist = np.sqrt((p[0] - xs) ** 2 + (p[1] - ys) ** 2 + eps)
        return sqrt_w * (dist - ds)

    cur_r = _residual(pos)
    cur_cost = float(np.dot(cur_r, cur_r))

    for _ in range(max_iter):
        diff_x = pos[0] - xs
        diff_y = pos[1] - ys
        dist = np.sqrt(diff_x**2 + diff_y**2 + eps)

        jac = np.column_stack((sqrt_w * diff_x / dist, sqrt_w * diff_y / dist))
        jtj = jac.T @ jac + lam * np.eye(2)
        jtr = jac.T @ cur_r
        try:
            step = -np.linalg.solve(jtj, jtr)
        except np.linalg.LinAlgError:
            lam *= 10.0
            continue

        cand = np.clip(pos + step, grid_min, grid_max)
        cand_r = _residual(cand)
        cand_cost = float(np.dot(cand_r, cand_r))

        if cand_cost < cur_cost:
            improvement = cur_cost - cand_cost
            pos = cand
            cur_r = cand_r
            cur_cost = cand_cost
            lam = max(lam * 0.3, 1e-6)
            if np.linalg.norm(step) < tol or improvement < tol * 1e-2:
                converged = True
                break
        else:
            lam *= 5.0

    return pos, converged


def multilaterate_position(
    sensor_readings: Sequence[dict[str, Any]],
    physics_config: dict[str, Any] | None = None,
    *,
    config_path: Path | str = DEFAULT_PHYSICS_CONFIG_PATH,
    grid_min: float = GRID_MIN,
    grid_max: float = GRID_MAX,
    use_weights: bool = True,
    min_sensors: int = 3,
    mode: str = "auto",
    reference_time_s: float | None = None,
) -> dict[str, Any]:
    """Estimate sandworm (row, col) and (x, y) via weighted least-squares multilateration.

    Solves for (x, y) minimizing residuals of:
        d_i = sqrt((x - x_i)^2 + (y - y_i)^2)

    Accepts readings with coordinates (`x`, `y` or `row`, `col`) plus one of:
    - direct distance (`distance`, `estimated_distance`, `d`)
    - arrival time (`arrival_time_s`, `arrival_time` — supports both relative d/v
      and absolute time_s + d/v timestamps automatically)
    - signal strength (`signal_strength`, `vibration_reading`)
    """
    cfg = physics_config if physics_config is not None else load_physics_config(config_path)

    # Auto-detect absolute arrival_time_s (= time_s + d / wave_speed) when reference_time_s is omitted.
    effective_ref_time = reference_time_s
    if effective_ref_time is None and mode in {"auto", "arrival_time"}:
        frame_times: list[float] = []
        arr_times: list[float] = []
        for r in sensor_readings:
            ts = r.get("time_s")
            at = r.get("arrival_time_s", r.get("arrival_time"))
            if ts is not None and at is not None:
                try:
                    fts, fat = float(ts), float(at)
                    if math.isfinite(fts) and math.isfinite(fat) and fat >= 0.0:
                        frame_times.append(fts)
                        arr_times.append(fat)
                except (TypeError, ValueError):
                    pass
        if frame_times and arr_times:
            t0 = frame_times[0]
            same_frame = all(abs(t - t0) < 1e-6 for t in frame_times)
            if same_frame and t0 > 0.0 and min(arr_times) >= t0 - 0.5:
                effective_ref_time = t0

    xs_list: list[float] = []
    ys_list: list[float] = []
    ds_list: list[float] = []
    ws_list: list[float] = []
    sources: set[str] = set()

    for reading in sensor_readings:
        try:
            sx, sy = _extract_xy(reading)
        except ValueError:
            continue
        dist, weight, source = estimate_distance_from_reading(
            reading, cfg, mode=mode, reference_time_s=effective_ref_time
        )
        if dist is None or not math.isfinite(dist) or source is None:
            continue
        xs_list.append(sx)
        ys_list.append(sy)
        ds_list.append(dist)
        ws_list.append(weight if use_weights else 1.0)
        sources.add(source)

    num_used = len(xs_list)
    if num_used < min_sensors:
        raise ValueError(
            f"Need at least {min_sensors} valid sensor readings for multilateration, got {num_used}."
        )

    xs = np.asarray(xs_list, dtype=float)
    ys = np.asarray(ys_list, dtype=float)
    ds = np.asarray(ds_list, dtype=float)
    ws = np.asarray(ws_list, dtype=float)
    ws = ws / max(float(np.mean(ws)), 1e-9)

    # Initial guess: inverse-distance weighted centroid of closest sensors
    order = np.argsort(ds)
    top_k = order[: min(6, num_used)]
    init_w = 1.0 / (ds[top_k] + 1.0)
    init_x = _clamp(float(np.sum(xs[top_k] * init_w) / np.sum(init_w)), grid_min, grid_max)
    init_y = _clamp(float(np.sum(ys[top_k] * init_w) / np.sum(init_w)), grid_min, grid_max)
    init = np.array([init_x, init_y], dtype=float)

    if _scipy_least_squares is not None:
        sqrt_w = np.sqrt(ws)

        def _residuals(pos: np.ndarray) -> np.ndarray:
            predicted = np.sqrt((pos[0] - xs) ** 2 + (pos[1] - ys) ** 2 + 1e-12)
            return sqrt_w * (predicted - ds)

        sol = _scipy_least_squares(
            _residuals,
            init,
            bounds=([grid_min, grid_min], [grid_max, grid_max]),
            loss="soft_l1",
            f_scale=1.0,
        )
        est_pos = sol.x
        converged = bool(sol.success)
        method = "scipy_least_squares"
    else:
        est_pos, converged = _numpy_gauss_newton(xs, ys, ds, ws, init, grid_min, grid_max)
        method = "numpy_gauss_newton"

    est_x = _clamp(float(est_pos[0]), grid_min, grid_max)
    est_y = _clamp(float(est_pos[1]), grid_min, grid_max)

    # Unweighted RMSE residual error in grid cells
    raw_residuals = np.sqrt((est_x - xs) ** 2 + (est_y - ys) ** 2) - ds
    rmse_residual = float(np.sqrt(np.mean(raw_residuals**2)))

    distance_source = next(iter(sources)) if len(sources) == 1 else "mixed"
    return {
        "row": int(round(est_y)),
        "col": int(round(est_x)),
        "x": round(est_x, 4),
        "y": round(est_y, 4),
        "residual_error": round(rmse_residual, 4),
        "num_sensors_used": num_used,
        "method": method,
        "distance_source": distance_source,
        "converged": converged,
    }


def degrees_to_compass(direction_deg: float | None) -> str:
    """Convert angle in degrees (0=E, 90=N, 180=W, 270=S) to an 8-point compass label."""
    if direction_deg is None or not math.isfinite(direction_deg):
        return "STATIONARY"
    normalized = direction_deg % 360.0
    index = int((normalized + 22.5) // 45.0) % 8
    return _COMPASS_LABELS[index]


class SandwormTracker:
    """Track consecutive estimated sandworm positions over time.

    Maintains an ordered movement trail and computes displacement, speed,
    velocity (v_x, v_y), and movement direction (degrees + compass label).
    """

    def __init__(
        self,
        *,
        max_trail_length: int | None = None,
        grid_min: float = GRID_MIN,
        grid_max: float = GRID_MAX,
    ) -> None:
        self.max_trail_length = max_trail_length
        self.grid_min = float(grid_min)
        self.grid_max = float(grid_max)
        self.trail: list[dict[str, Any]] = []

    def reset(self) -> None:
        """Clear the recorded movement trail."""
        self.trail.clear()

    def update(
        self,
        x: float | None = None,
        y: float | None = None,
        time_s: float | None = None,
        *,
        row: float | None = None,
        col: float | None = None,
        residual_error: float | None = None,
    ) -> dict[str, Any]:
        """Append a new estimated position and return the updated movement state."""
        if x is None:
            x = col
        if y is None:
            y = row
        if x is None or y is None:
            raise ValueError("Provide either (x, y) or (row, col).")

        est_x = _clamp(float(x), self.grid_min, self.grid_max)
        est_y = _clamp(float(y), self.grid_min, self.grid_max)

        if time_s is None:
            cur_time = (self.trail[-1]["time_s"] + 1.0) if self.trail else 0.0
        else:
            cur_time = float(time_s)

        if not self.trail:
            displacement = 0.0
            speed = 0.0
            vx = 0.0
            vy = 0.0
            direction_deg = 0.0
            direction_label = "STATIONARY"
        else:
            prev = self.trail[-1]
            dx = est_x - prev["x"]
            dy = est_y - prev["y"]
            displacement = math.sqrt(dx * dx + dy * dy)
            dt = cur_time - prev["time_s"]

            if dt > 0.0:
                vx = dx / dt
                vy = dy / dt
                speed = displacement / dt
            else:
                vx = 0.0
                vy = 0.0
                speed = 0.0

            if displacement > 1e-6:
                direction_deg = math.degrees(math.atan2(dy, dx)) % 360.0
                direction_label = degrees_to_compass(direction_deg)
            else:
                direction_deg = 0.0
                direction_label = "STATIONARY"

        entry: dict[str, Any] = {
            "time_s": round(cur_time, 4),
            "x": round(est_x, 4),
            "y": round(est_y, 4),
            "row": int(round(est_y)),
            "col": int(round(est_x)),
            "displacement": round(displacement, 4),
            "speed": round(speed, 4),
            "velocity_x": round(vx, 4),
            "velocity_y": round(vy, 4),
            "direction_deg": round(direction_deg, 2),
            "direction_label": direction_label,
        }
        if residual_error is not None and math.isfinite(residual_error):
            entry["residual_error"] = round(float(residual_error), 4)

        self.trail.append(entry)
        if self.max_trail_length is not None and len(self.trail) > self.max_trail_length:
            self.trail = self.trail[-self.max_trail_length :]

        return self.get_latest_state()

    def update_from_multilateration(
        self,
        result: dict[str, Any],
        time_s: float | None = None,
    ) -> dict[str, Any]:
        """Convenience wrapper to ingest a `multilaterate_position` result dict."""
        return self.update(
            x=result.get("x"),
            y=result.get("y"),
            time_s=time_s,
            row=result.get("row"),
            col=result.get("col"),
            residual_error=result.get("residual_error"),
        )

    def get_trail(self) -> list[dict[str, Any]]:
        """Return a shallow copy of the ordered movement trail."""
        return [dict(item) for item in self.trail]

    def get_latest_state(self) -> dict[str, Any]:
        """Return the latest movement snapshot including the ordered trail."""
        if not self.trail:
            return {
                "speed": 0.0,
                "direction_deg": 0.0,
                "direction_label": "STATIONARY",
                "velocity_x": 0.0,
                "velocity_y": 0.0,
                "displacement": 0.0,
                "trail": [],
            }
        latest = self.trail[-1]
        return {
            "speed": latest["speed"],
            "direction_deg": latest["direction_deg"],
            "direction_label": latest["direction_label"],
            "velocity_x": latest["velocity_x"],
            "velocity_y": latest["velocity_y"],
            "displacement": latest["displacement"],
            "trail": self.get_trail(),
        }


def predict_next_position(
    x_current: float,
    y_current: float,
    velocity_x: float,
    velocity_y: float,
    delta_t: float = 1.0,
    *,
    grid_min: float = GRID_MIN,
    grid_max: float = GRID_MAX,
) -> dict[str, Any]:
    """Predict next sandworm position using linear velocity extrapolation.

    x_next = x_current + v_x * delta_t
    y_next = y_current + v_y * delta_t
    """
    raw_x = float(x_current) + float(velocity_x) * float(delta_t)
    raw_y = float(y_current) + float(velocity_y) * float(delta_t)
    clamped_x = _clamp(raw_x, grid_min, grid_max)
    clamped_y = _clamp(raw_y, grid_min, grid_max)
    was_clamped = (clamped_x != raw_x) or (clamped_y != raw_y)

    return {
        "x": round(clamped_x, 4),
        "y": round(clamped_y, 4),
        "row": int(round(clamped_y)),
        "col": int(round(clamped_x)),
        "delta_t": round(float(delta_t), 4),
        "clamped": bool(was_clamped),
    }


def _classify_zone_risk(
    distance: float,
    high_risk_radius: float,
    medium_risk_radius: float,
    low_risk_radius: float,
) -> str:
    if distance <= high_risk_radius:
        return "High Risk"
    if distance <= medium_risk_radius:
        return "Medium Risk"
    if distance <= low_risk_radius:
        return "Low Risk"
    return "Safe"


def _compute_affected_cells(
    center_x: float,
    center_y: float,
    radius: float,
    grid_min: int,
    grid_max: int,
) -> set[tuple[int, int]]:
    """Return integer (x, y) grid cells within Euclidean `radius` of center."""
    cells: set[tuple[int, int]] = set()
    r_ceil = int(math.ceil(radius))
    cx, cy = int(round(center_x)), int(round(center_y))
    for y in range(max(grid_min, cy - r_ceil), min(grid_max, cy + r_ceil) + 1):
        for x in range(max(grid_min, cx - r_ceil), min(grid_max, cx + r_ceil) + 1):
            if math.hypot(x - center_x, y - center_y) <= radius:
                cells.add((x, y))
    return cells


def assess_extraction_zone_risk(
    worm_position: dict[str, Any] | Sequence[float],
    predicted_position: dict[str, Any] | Sequence[float] | None = None,
    *,
    zones: dict[str, dict[str, Any]] | None = None,
    hero_grid_path: Path | str = DEFAULT_HERO_GRID_PATH,
    sensors_path: Path | str = DEFAULT_SENSORS_PATH,
    high_risk_radius: float = 8.0,
    medium_risk_radius: float = 15.0,
    low_risk_radius: float = 22.0,
    impact_radius: float = 5.0,
    predicted_impact_radius: float = 4.0,
    include_settlements: bool = True,
    grid_min: int = GRID_MIN,
    grid_max: int = GRID_MAX,
) -> dict[str, Any]:
    """Assess proximity risk to extraction zones (E1-E5) and BASE/settlements.

    Also computes affected grid cells around current and predicted worm positions
    so route planning (A*) can penalize hazardous tiles.
    """
    wx, wy = _extract_xy(worm_position)
    pred_xy = _extract_xy(predicted_position) if predicted_position is not None else None

    zone_map = zones if zones is not None else load_zones(hero_grid_path, sensors_path)

    extraction_risks: list[dict[str, Any]] = []
    other_risks: list[dict[str, Any]] = []
    high_risk_zones: list[str] = []
    safety_alerts: list[str] = []

    for zone_id, info in zone_map.items():
        zx, zy = float(info["x"]), float(info["y"])
        zname = str(info.get("name", zone_id))
        ztype = str(info.get("type", "zone"))
        is_extraction = ztype == "extraction" or zone_id.startswith("E")

        if not is_extraction and not include_settlements:
            continue

        cur_dist = math.hypot(wx - zx, wy - zy)
        pred_dist = math.hypot(pred_xy[0] - zx, pred_xy[1] - zy) if pred_xy is not None else cur_dist
        min_dist = min(cur_dist, pred_dist)

        risk_level = _classify_zone_risk(
            min_dist, high_risk_radius, medium_risk_radius, low_risk_radius
        )
        record = {
            "zone_id": zone_id,
            "zone_name": zname,
            "zone_type": ztype,
            "x": round(zx, 4),
            "y": round(zy, 4),
            "row": int(round(zy)),
            "col": int(round(zx)),
            "current_distance": round(cur_dist, 4),
            "predicted_distance": round(pred_dist, 4),
            "min_distance": round(min_dist, 4),
            "risk_level": risk_level,
            "at_risk": risk_level != "Safe",
            "approaching": bool(pred_xy is not None and pred_dist < cur_dist - 0.1),
        }

        if is_extraction:
            extraction_risks.append(record)
        else:
            other_risks.append(record)

        if risk_level == "High Risk":
            high_risk_zones.append(zone_id)
            kind = "extraction zone" if is_extraction else ("command base" if zone_id == "BASE" else "settlement")
            approach_note = " and moving closer" if record["approaching"] else ""
            safety_alerts.append(
                f"HIGH RISK: Sandworm within {min_dist:.1f} cells of {kind} {zone_id} ({zname}){approach_note}. "
                "Halt field operations and reroute convoys immediately."
            )
        elif risk_level == "Medium Risk" and is_extraction and record["approaching"]:
            safety_alerts.append(
                f"CAUTION: Sandworm approaching extraction zone {zone_id} ({zname}), "
                f"predicted distance {pred_dist:.1f} cells. Prepare evacuation."
            )

    extraction_risks.sort(key=lambda r: r["min_distance"])
    other_risks.sort(key=lambda r: r["min_distance"])

    current_cells = _compute_affected_cells(wx, wy, impact_radius, grid_min, grid_max)
    predicted_cells = (
        _compute_affected_cells(pred_xy[0], pred_xy[1], predicted_impact_radius, grid_min, grid_max)
        if pred_xy is not None
        else set()
    )
    all_cells = sorted(current_cells | predicted_cells, key=lambda c: (c[1], c[0]))

    affected_grid_cells: list[dict[str, Any]] = []
    affected_cell_pairs: list[list[int]] = []
    for cx, cy in all_cells:
        in_cur = (cx, cy) in current_cells
        in_pred = (cx, cy) in predicted_cells
        reason = "both" if (in_cur and in_pred) else ("current" if in_cur else "predicted")
        affected_grid_cells.append({"row": cy, "col": cx, "x": cx, "y": cy, "reason": reason})
        affected_cell_pairs.append([cx, cy])

    return {
        "extraction_zone_risks": extraction_risks,
        "facility_and_settlement_risks": other_risks,
        "high_risk_zones": high_risk_zones,
        "safety_alerts": safety_alerts,
        "affected_grid_cells": affected_grid_cells,
        "affected_cell_pairs": affected_cell_pairs,
        "radii": {
            "high_risk_radius": float(high_risk_radius),
            "medium_risk_radius": float(medium_risk_radius),
            "low_risk_radius": float(low_risk_radius),
            "impact_radius": float(impact_radius),
            "predicted_impact_radius": float(predicted_impact_radius),
        },
    }


def _run_self_test() -> None:
    """Quick inline self-test using synthetic noisy trajectories."""
    rng = np.random.default_rng(42)
    sensors = load_sensors()
    cfg = dict(DEFAULT_PHYSICS_CONFIG)

    # True worm trajectory moving NE at (v_x=1.5, v_y=1.0) cells/sec
    true_positions = [(18.0 + 1.5 * t, 20.0 + 1.0 * t, float(t)) for t in range(6)]
    tracker = SandwormTracker()
    errors: list[float] = []

    for true_x, true_y, t_s in true_positions:
        readings = []
        for s in sensors:
            d_true = math.hypot(true_x - s["x"], true_y - s["y"])
            d_noisy = max(0.0, d_true + float(rng.normal(0.0, 0.35)))
            readings.append(
                {
                    "sensor_id": s["sensor_id"],
                    "x": s["x"],
                    "y": s["y"],
                    "row": s["row"],
                    "col": s["col"],
                    "distance": d_noisy,
                }
            )
        est = multilaterate_position(readings, cfg)
        err = math.hypot(est["x"] - true_x, est["y"] - true_y)
        errors.append(err)
        state = tracker.update_from_multilateration(est, time_s=t_s)

    # Also test arrival_time_s and signal_strength modes on the last frame
    last_x, last_y, _ = true_positions[-1]
    at_readings = []
    sig_readings = []
    for s in sensors:
        d_true = math.hypot(last_x - s["x"], last_y - s["y"])
        at_readings.append(
            {
                "sensor_id": s["sensor_id"],
                "x": s["x"],
                "y": s["y"],
                "arrival_time_s": max(0.01, (d_true / cfg["wave_speed"]) + float(rng.normal(0.0, 0.08))),
            }
        )
        sig_readings.append(
            {
                "sensor_id": s["sensor_id"],
                "x": s["x"],
                "y": s["y"],
                "signal_strength": max(
                    0.5,
                    cfg["reference_amplitude"] * math.exp(-cfg["attenuation_coeff"] * d_true)
                    + float(rng.normal(0.0, 0.8)),
                ),
            }
        )

    est_at = multilaterate_position(at_readings, cfg, mode="arrival_time")
    est_sig = multilaterate_position(sig_readings, cfg, mode="signal_strength")
    err_at = math.hypot(est_at["x"] - last_x, est_at["y"] - last_y)
    err_sig = math.hypot(est_sig["x"] - last_x, est_sig["y"] - last_y)

    # Test linear prediction
    latest_pos = tracker.trail[-1]
    pred = predict_next_position(
        latest_pos["x"],
        latest_pos["y"],
        state["velocity_x"],
        state["velocity_y"],
        delta_t=2.0,
    )

    # Test zone risk
    risk = assess_extraction_zone_risk(latest_pos, pred)

    summary = {
        "mean_dist_error_cells": round(float(np.mean(errors)), 4),
        "max_dist_error_cells": round(float(np.max(errors)), 4),
        "arrival_time_error_cells": round(err_at, 4),
        "signal_strength_error_cells": round(err_sig, 4),
        "final_speed_cells_per_s": state["speed"],
        "final_direction": f"{state['direction_deg']} deg ({state['direction_label']})",
        "predicted_next_2s": pred,
        "high_risk_zones": risk["high_risk_zones"],
        "affected_cells_count": len(risk["affected_grid_cells"]),
        "alerts_count": len(risk["safety_alerts"]),
        "sample_alert": risk["safety_alerts"][0] if risk["safety_alerts"] else None,
        "method": est_at["method"],
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    _run_self_test()
