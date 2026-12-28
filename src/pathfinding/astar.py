"""Risk-aware A* pathfinding for the Arrakis 50x50 grid.

Integrates:
1. Terrain geometry from hero_grid.json (move_cost, elevation, unfavourable_cells).
2. Zone-wise Sandstorm intensity and risk tiers (Low / Medium / High).
3. Live Sandworm tracking (estimated location, predicted next location,
   affected grid cells, radial proximity decay, and forward velocity cone).
"""

from __future__ import annotations

import heapq
import math
from typing import Any

# Movement mode presets
MODE_WEIGHTS: dict[str, dict[str, float]] = {
    "fastest": {"terrain": 0.25, "storm": 0.5, "worm": 1.5},
    "balanced": {"terrain": 0.5, "storm": 2.0, "worm": 5.0},
    "safest": {"terrain": 0.75, "storm": 4.0, "worm": 10.0},
}

# 8-directional offsets: (dx, dy, base_step_cost)
NEIGHBORS_8: list[tuple[int, int, float]] = [
    (1, 0, 1.0),
    (-1, 0, 1.0),
    (0, 1, 1.0),
    (0, -1, 1.0),
    (1, 1, math.sqrt(2)),
    (1, -1, math.sqrt(2)),
    (-1, 1, math.sqrt(2)),
    (-1, -1, math.sqrt(2)),
]

# Sandstorm risk multipliers matching contract thresholds (<0.33, <0.66, >=0.66)
STORM_LOW_MAX = 0.33
STORM_MED_MAX = 0.66

# Sandworm radial thresholds matching sandworm_physics_config.json
WORM_HIGH_RADIUS = 10.0
WORM_MED_RADIUS = 22.0


def _octile_heuristic(x1: int, y1: int, x2: int, y2: int) -> float:
    dx = abs(x1 - x2)
    dy = abs(y1 - y2)
    d1 = 1.0
    d2 = math.sqrt(2)
    return d1 * (dx + dy) + (d2 - 2.0 * d1) * min(dx, dy)


def _resolve_coord(
    target: str | dict[str, int],
    grid_data: dict[str, Any],
) -> tuple[int, int]:
    """Resolve a zone/facility ID (e.g. 'BASE', 'E1', 'S1') or {'x','y'}/{'row','col'}."""
    if isinstance(target, str):
        key = target.strip().upper()
        facilities = grid_data.get("facilities", {})
        if key in facilities:
            ax, ay = facilities[key]["anchor"]
            return int(ax), int(ay)
        zones = grid_data.get("zones", {})
        if key in zones:
            ax, ay = zones[key]["anchor"]
            return int(ax), int(ay)
        raise ValueError(f"Unknown location identifier: {target!r}")

    if isinstance(target, dict):
        if "x" in target and "y" in target:
            return int(target["x"]), int(target["y"])
        if "col" in target and "row" in target:
            return int(target["col"]), int(target["row"])
    raise ValueError(f"Invalid coordinate format: {target!r}")


def _build_cell_map(grid_data: dict[str, Any]) -> tuple[int, int, dict[tuple[int, int], dict[str, Any]]]:
    meta = grid_data.get("metadata", {})
    width = int(meta.get("width", 50))
    height = int(meta.get("height", 50))
    cells: dict[tuple[int, int], dict[str, Any]] = {}
    for cell in grid_data.get("grid", []):
        cx, cy = int(cell["x"]), int(cell["y"])
        cells[(cx, cy)] = cell
    return width, height, cells


def _build_unfavourable_set(grid_data: dict[str, Any]) -> set[tuple[int, int]]:
    unfav: set[tuple[int, int]] = set()
    for z in grid_data.get("zones", {}).values():
        for pair in z.get("unfavourable_cells", []):
            unfav.add((int(pair[0]), int(pair[1])))
    return unfav


def _extract_affected_cells(sandworm_status: dict[str, Any] | None) -> set[tuple[int, int]]:
    affected: set[tuple[int, int]] = set()
    if not sandworm_status:
        return affected
    for item in sandworm_status.get("affected_grid_cells", []):
        if isinstance(item, dict):
            if "x" in item and "y" in item:
                affected.add((int(item["x"]), int(item["y"])))
            elif "col" in item and "row" in item:
                affected.add((int(item["col"]), int(item["row"])))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            affected.add((int(item[0]), int(item[1])))
    return affected


def _sandstorm_penalty(intensity: float) -> float:
    if intensity < STORM_LOW_MAX:
        return 0.2 * (intensity / max(STORM_LOW_MAX, 1e-6))
    if intensity < STORM_MED_MAX:
        return 0.8 + 1.2 * ((intensity - STORM_LOW_MAX) / (STORM_MED_MAX - STORM_LOW_MAX))
    return 3.0 + 4.0 * min(1.0, (intensity - STORM_MED_MAX) / max(1.0 - STORM_MED_MAX, 1e-6))


def _sandworm_cell_risk(
    x: int,
    y: int,
    sandworm_status: dict[str, Any] | None,
    affected_cells: set[tuple[int, int]],
) -> tuple[float, float | None, bool]:
    """Return (worm_penalty, min_distance_to_worm, is_high_risk_cell)."""
    if not sandworm_status or not sandworm_status.get("activity_detected"):
        return 0.0, None, False

    prob = float(sandworm_status.get("activity_probability", 0.0))
    risk_level = str(sandworm_status.get("risk_level", "No Activity"))
    loc = sandworm_status.get("estimated_location")
    nxt = sandworm_status.get("predicted_next_location")
    movement = sandworm_status.get("movement") or {}
    vx = float(movement.get("velocity_x", 0.0))
    vy = float(movement.get("velocity_y", 0.0))

    penalty = 0.0
    min_dist: float | None = None
    is_high = False

    if (x, y) in affected_cells:
        penalty += 2.5 * max(0.3, prob)

    if loc:
        lx, ly = float(loc["x"]), float(loc["y"])
        d_curr = math.hypot(x - lx, y - ly)
        min_dist = d_curr

        if d_curr <= WORM_HIGH_RADIUS:
            is_high = risk_level == "High Risk" or d_curr <= 4.0
            penalty += (6.0 * (1.0 - d_curr / WORM_HIGH_RADIUS) + 2.0) * max(0.4, prob)
        elif d_curr <= WORM_MED_RADIUS:
            penalty += (2.5 * (1.0 - (d_curr - WORM_HIGH_RADIUS) / (WORM_MED_RADIUS - WORM_HIGH_RADIUS))) * max(0.3, prob)

        # Forward-cone penalty along movement vector so paths steer behind the worm
        speed = math.hypot(vx, vy)
        if speed > 1e-4 and d_curr > 1e-4 and d_curr <= WORM_MED_RADIUS:
            cos_theta = ((x - lx) * vx + (y - ly) * vy) / (d_curr * speed)
            if cos_theta > 0.35:  # roughly within +/- 70 deg in front of the worm
                penalty += 1.5 * cos_theta * prob

    if nxt:
        nx, ny = float(nxt["x"]), float(nxt["y"])
        d_next = math.hypot(x - nx, y - ny)
        min_dist = d_next if min_dist is None else min(min_dist, d_next)
        if d_next <= WORM_HIGH_RADIUS * 0.8:
            penalty += (4.0 * (1.0 - d_next / (WORM_HIGH_RADIUS * 0.8))) * max(0.35, prob)

    return penalty, min_dist, is_high


def _run_astar(
    start: tuple[int, int],
    goal: tuple[int, int],
    width: int,
    height: int,
    cells: dict[tuple[int, int], dict[str, Any]],
    unfav_cells: set[tuple[int, int]],
    zone_storm_intensity: dict[str, float],
    sandworm_status: dict[str, Any] | None,
    affected_cells: set[tuple[int, int]],
    weights: dict[str, float],
    avoid_high_sandstorm: bool,
    avoid_high_sandworm: bool,
    unpenalized: bool = False,
) -> tuple[list[dict[str, Any]] | None, set[tuple[int, int]]]:
    open_heap: list[tuple[float, float, int, int]] = []
    heapq.heappush(open_heap, (_octile_heuristic(*start, *goal), 0.0, start[0], start[1]))

    came_from: dict[tuple[int, int], tuple[int, int]] = {}
    g_score: dict[tuple[int, int], float] = {start: 0.0}
    step_meta: dict[tuple[int, int], dict[str, float]] = {
        start: {"step_cost": 0.0, "storm_risk": 0.0, "worm_risk": 0.0, "terrain_cost": 0.0}
    }
    restricted_seen: set[tuple[int, int]] = set()
    closed: set[tuple[int, int]] = set()

    while open_heap:
        _, g_curr, cx, cy = heapq.heappop(open_heap)
        curr = (cx, cy)
        if curr in closed:
            continue
        if curr == goal:
            # Reconstruct path
            path: list[dict[str, Any]] = []
            node = curr
            while True:
                m = step_meta[node]
                path.append(
                    {
                        "x": node[0],
                        "y": node[1],
                        "col": node[0],
                        "row": node[1],
                        "step_cost": round(m["step_cost"], 4),
                        "terrain_cost": round(m["terrain_cost"], 4),
                        "storm_risk": round(m["storm_risk"], 4),
                        "worm_risk": round(m["worm_risk"], 4),
                    }
                )
                if node == start:
                    break
                node = came_from[node]
            path.reverse()
            return path, restricted_seen

        closed.add(curr)

        for dx, dy, base_step in NEIGHBORS_8:
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < width and 0 <= ny < height):
                continue
            nxt = (nx, ny)
            if nxt in closed:
                continue

            cell = cells.get(nxt)
            if cell is None:
                continue

            if unpenalized:
                step_cost = base_step
                t_cost = 0.0
                s_intensity = 0.0
                w_penalty = 0.0
            else:
                # 1. Terrain layer (move_cost + elevation + unfavourability)
                raw_move_cost = float(cell.get("move_cost", 1.0))
                elevation = float(cell.get("elevation", 0.5))
                unfav_bonus = 0.75 if nxt in unfav_cells else 0.0
                t_cost = max(0.0, (raw_move_cost - 1.0)) + 0.5 * elevation + unfav_bonus

                # 2. Sandstorm layer
                zid = cell.get("zone_id")
                s_intensity = float(zone_storm_intensity.get(str(zid), 0.0)) if zid else 0.0
                if avoid_high_sandstorm and s_intensity >= STORM_MED_MAX and nxt != goal:
                    restricted_seen.add(nxt)
                    continue
                s_penalty = _sandstorm_penalty(s_intensity)

                # 3. Sandworm layer
                w_penalty, _, is_high_worm = _sandworm_cell_risk(
                    nx, ny, sandworm_status, affected_cells
                )
                if avoid_high_sandworm and is_high_worm and nxt != goal:
                    restricted_seen.add(nxt)
                    continue

                # Prevent diagonal corner-cutting across restricted cells
                if dx != 0 and dy != 0:
                    if (cx + dx, cy) in restricted_seen and (cx, cy + dy) in restricted_seen:
                        continue

                multiplier = (
                    1.0
                    + weights["terrain"] * t_cost
                    + weights["storm"] * s_penalty
                    + weights["worm"] * w_penalty
                )
                step_cost = base_step * multiplier

            tentative_g = g_curr + step_cost
            if tentative_g < g_score.get(nxt, float("inf")):
                came_from[nxt] = curr
                g_score[nxt] = tentative_g
                step_meta[nxt] = {
                    "step_cost": step_cost,
                    "terrain_cost": t_cost,
                    "storm_risk": s_intensity,
                    "worm_risk": w_penalty,
                }
                f_score = tentative_g + _octile_heuristic(nx, ny, goal[0], goal[1])
                heapq.heappush(open_heap, (f_score, tentative_g, nx, ny))

    return None, restricted_seen


def find_optimal_path(
    grid_data: dict[str, Any],
    start: str | dict[str, int],
    goal: str | dict[str, int],
    zone_storm_intensity: dict[str, float] | None = None,
    sandworm_status: dict[str, Any] | None = None,
    mode: str = "balanced",
    avoid_high_sandstorm: bool = False,
    avoid_high_sandworm: bool = True,
) -> dict[str, Any]:
    """Compute both risk-aware A* path and shortest baseline path."""
    if mode not in MODE_WEIGHTS:
        raise ValueError(f"Unsupported mode {mode!r}; choose from {list(MODE_WEIGHTS)}.")

    start_xy = _resolve_coord(start, grid_data)
    goal_xy = _resolve_coord(goal, grid_data)
    width, height, cells = _build_cell_map(grid_data)
    unfav_cells = _build_unfavourable_set(grid_data)
    storm_map = zone_storm_intensity or {}
    affected_cells = _extract_affected_cells(sandworm_status)
    weights = MODE_WEIGHTS[mode]

    # Shortest unpenalized baseline for comparison in Three.js
    baseline_path, _ = _run_astar(
        start_xy, goal_xy, width, height, cells, unfav_cells,
        storm_map, sandworm_status, affected_cells, weights,
        avoid_high_sandstorm=False, avoid_high_sandworm=False, unpenalized=True,
    )

    fallback_used = False
    warnings: list[str] = []

    path, restricted_cells = _run_astar(
        start_xy, goal_xy, width, height, cells, unfav_cells,
        storm_map, sandworm_status, affected_cells, weights,
        avoid_high_sandstorm=avoid_high_sandstorm,
        avoid_high_sandworm=avoid_high_sandworm,
    )

    if path is None and (avoid_high_sandstorm or avoid_high_sandworm):
        fallback_used = True
        warnings.append(
            "No fully safe path found with hard-blocked hazard cells; retried with soft penalties."
        )
        path, restricted_cells = _run_astar(
            start_xy, goal_xy, width, height, cells, unfav_cells,
            storm_map, sandworm_status, affected_cells, weights,
            avoid_high_sandstorm=False,
            avoid_high_sandworm=False,
        )

    if path is None:
        raise ValueError(f"No valid path found from {start_xy} to {goal_xy}.")

    total_cost = round(sum(p["step_cost"] for p in path), 4)
    path_len = len(path)
    base_len = len(baseline_path) if baseline_path else path_len
    detour_pct = round(((path_len - base_len) / max(base_len, 1)) * 100.0, 2)
    max_storm = round(max((p["storm_risk"] for p in path), default=0.0), 4)

    if max_storm >= STORM_MED_MAX:
        warnings.append(f"Route traverses a high-intensity sandstorm zone (max={max_storm}).")
    elif max_storm >= STORM_LOW_MAX:
        warnings.append(f"Route traverses a medium-intensity sandstorm zone (max={max_storm}).")

    min_worm_dist: float | None = None
    if sandworm_status and sandworm_status.get("activity_detected"):
        for p in path:
            _, d, _ = _sandworm_cell_risk(p["x"], p["y"], sandworm_status, affected_cells)
            if d is not None:
                min_worm_dist = d if min_worm_dist is None else min(min_worm_dist, d)
        if min_worm_dist is not None:
            min_worm_dist = round(min_worm_dist, 2)
            if min_worm_dist <= WORM_HIGH_RADIUS:
                warnings.append(
                    f"Route passes within {min_worm_dist} cells of predicted sandworm activity."
                )

    return {
        "start": {"x": start_xy[0], "y": start_xy[1], "col": start_xy[0], "row": start_xy[1]},
        "goal": {"x": goal_xy[0], "y": goal_xy[1], "col": goal_xy[0], "row": goal_xy[1]},
        "mode": mode,
        "weights": weights,
        "path": path,
        "baseline_path": baseline_path or [],
        "restricted_cells": [
            {"x": x, "y": y, "col": x, "row": y} for x, y in sorted(restricted_cells)
        ],
        "metrics": {
            "total_cost": total_cost,
            "path_length_cells": path_len,
            "baseline_length_cells": base_len,
            "detour_pct": detour_pct,
            "max_storm_intensity_on_path": max_storm,
            "min_distance_to_sandworm": min_worm_dist,
            "fallback_used": fallback_used,
        },
        "warnings": warnings,
    }