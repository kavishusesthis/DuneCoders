"""Spice extraction allocation optimizer for Arrakis zones (E1-E5).

Grounded in `data/raw/hero_grid.json` zone geometry and the simulation
assumptions used in the spice extraction pipeline, with deterministic capped
proportional allocation, exact 2-decimal rounding, and a hard ceiling at
`predicted_spice_yield`.
"""

from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Any

from src.analytics.spice_model import EXPECTED_ZONE_IDS

OPTIMIZER_SCHEMA_VERSION = "1.0.0"

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_GRID_PATH = REPO_ROOT / "data" / "raw" / "hero_grid.json"
DEFAULT_OPERATING_HOURS_REF = 12.0
STORM_PENALTY_COEFF = 0.65
STORM_THROTTLE_MULTIPLIER = 0.60


@lru_cache(maxsize=4)
def _load_extraction_zones(grid_path_str: str) -> dict[str, dict[str, Any]]:
    """Load E1-E5 extraction zone geometry directly from hero_grid.json."""
    path = Path(grid_path_str)
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    zones = payload.get("zones", {})
    if not isinstance(zones, dict):
        return {}

    loaded: dict[str, dict[str, Any]] = {}
    for zone_id in EXPECTED_ZONE_IDS:
        raw = zones.get(zone_id)
        if not isinstance(raw, dict):
            continue
        area_cells = float(raw.get("area_cells", 0.0))
        fav_pct = float(raw.get("favourable_terrain_pct", 0.0))
        avg_elev = float(raw.get("avg_elevation", 0.0))
        elev_var = float(raw.get("elevation_variance", 0.0))

        terrain_factor = 0.70 + 0.30 * fav_pct
        roughness_penalty = max(0.85, 1.0 - elev_var * 0.5)
        elevation_factor = 0.90 + 0.20 * max(0.0, min(1.0, avg_elev))
        geometry_factor = terrain_factor * roughness_penalty * elevation_factor

        loaded[zone_id] = {
            "zone_id": zone_id,
            "zone_name": str(raw.get("name", zone_id)),
            "area_cells": area_cells,
            "favourable_terrain_pct": fav_pct,
            "avg_elevation": avg_elev,
            "elevation_variance": elev_var,
            "geometry_factor": geometry_factor,
        }
    return loaded


def _validate_finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number, got {value!r}.")
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"{name} must be finite, got {value!r}.")
    return num


def _allocate_with_caps(
    caps: list[float],
    scores: list[float],
    budget: float,
    zone_ids: list[str],
) -> list[float]:
    """Allocate `budget` across zones up to `caps[i]` proportional to `scores[i]`."""
    n = len(caps)
    alloc_cents = [0] * n
    budget_cents = max(0, math.floor(budget * 100.0 + 1e-9))
    cap_cents = [max(0, math.floor(c * 100.0 + 1e-9)) for c in caps]

    remaining = [0.0] * n
    pool = float(budget_cents)
    eps = 1e-12

    while pool > eps:
        active = [
            i for i in range(n)
            if (cap_cents[i] - (alloc_cents[i] + remaining[i])) > eps and scores[i] > eps
        ]
        if not active:
            break

        total_room = sum(cap_cents[i] - (alloc_cents[i] + remaining[i]) for i in active)
        if total_room <= pool + eps:
            for i in active:
                remaining[i] = float(cap_cents[i] - alloc_cents[i])
            pool = 0.0
            break

        score_sum = sum(scores[i] for i in active)
        moved = 0.0
        for i in active:
            room = cap_cents[i] - (alloc_cents[i] + remaining[i])
            share = pool * (scores[i] / score_sum)
            delta = room if share >= room else share
            remaining[i] += delta
            moved += delta
        pool = max(0.0, pool - moved)
        if moved <= eps:
            break

    base = [math.floor(r + 1e-9) for r in remaining]
    leftover = budget_cents - sum(base)
    if leftover > 0:
        order = sorted(
            range(n),
            key=lambda i: (-(remaining[i] - base[i]), -scores[i], zone_ids[i]),
        )
        for i in order:
            if leftover <= 0:
                break
            if base[i] < cap_cents[i]:
                base[i] += 1
                leftover -= 1

    return [round(c / 100.0, 2) for c in base]


def optimize_spice_extraction(
    zone_states: list[dict[str, Any]],
    total_harvest_budget_tonnes: float,
    storm_throttle_threshold: float = 0.70,
    grid_path: Path | None = None,
) -> dict[str, Any]:
    """Allocate daily harvest quotas (tonnes/day) across E1-E5 capped at predicted yield."""
    if not isinstance(zone_states, (list, tuple)) or not zone_states:
        raise ValueError("zone_states must be a non-empty list of dicts.")

    budget = _validate_finite(total_harvest_budget_tonnes, "total_harvest_budget_tonnes")
    if budget < 0.0:
        raise ValueError("total_harvest_budget_tonnes must be non-negative.")

    threshold = _validate_finite(storm_throttle_threshold, "storm_throttle_threshold")
    if not (0.0 <= threshold <= 1.0):
        raise ValueError("storm_throttle_threshold must be in [0.0, 1.0].")

    resolved_grid = str(Path(grid_path) if grid_path is not None else DEFAULT_GRID_PATH)
    grid_zones = _load_extraction_zones(resolved_grid)

    zone_ids: list[str] = []
    caps: list[float] = []
    scores: list[float] = []
    enriched: list[dict[str, Any]] = []

    for idx, state in enumerate(zone_states):
        if not isinstance(state, dict):
            raise ValueError(f"zone_states[{idx}] must be a dict.")
        zid = str(state.get("zone_id", "")).strip()
        if zid not in EXPECTED_ZONE_IDS:
            raise ValueError(f"Unsupported zone_id {zid!r}; expected one of {EXPECTED_ZONE_IDS}.")

        meta = grid_zones.get(zid, {})
        zone_name = str(state.get("zone_name") or meta.get("zone_name") or zid)
        geom_factor = float(meta.get("geometry_factor", 1.0))

        pred_yield = max(0.0, _validate_finite(state.get("predicted_spice_yield", 0.0), "predicted_spice_yield"))
        storm = min(1.0, max(0.0, _validate_finite(state.get("sandstorm_intensity", 0.0), "sandstorm_intensity")))
        eff = min(1.0, max(0.0, _validate_finite(state.get("equipment_efficiency", 0.85), "equipment_efficiency")))
        hours = max(0.0, _validate_finite(state.get("operating_hours", DEFAULT_OPERATING_HOURS_REF), "operating_hours"))

        storm_factor = max(0.05, 1.0 - STORM_PENALTY_COEFF * storm)
        hours_factor = max(0.25, hours / DEFAULT_OPERATING_HOURS_REF)
        risk_adjusted_score = pred_yield * eff * storm_factor * geom_factor

        storm_throttled = storm >= threshold
        effective_cap = min(pred_yield, pred_yield * hours_factor * (0.85 + 0.15 * eff))
        if storm_throttled:
            effective_cap *= STORM_THROTTLE_MULTIPLIER
        # Defensive guardrail: never allow quota above predicted yield regardless of future edits.
        effective_cap = min(effective_cap, pred_yield)

        zone_ids.append(zid)
        caps.append(effective_cap)
        scores.append(risk_adjusted_score)
        enriched.append(
            {
                "zone_id": zid,
                "zone_name": zone_name,
                "predicted_spice_yield": round(pred_yield, 4),
                "effective_capacity_tonnes": round(effective_cap, 2),
                "risk_adjusted_score": round(risk_adjusted_score, 4),
                "storm_throttled": storm_throttled,
                "sandstorm_intensity": round(storm, 4),
                "equipment_efficiency": round(eff, 4),
            }
        )

    allocated = _allocate_with_caps(caps=caps, scores=scores, budget=budget, zone_ids=zone_ids)

    allocations: list[dict[str, Any]] = []
    for item, quota, cap in zip(enriched, allocated, caps):
        util_pct = round((quota / cap) * 100.0, 2) if cap > 1e-9 else 0.0
        if item["storm_throttled"]:
            status = "throttled_by_storm"
        elif quota >= round(cap, 2) - 0.01 and cap > 0.0:
            status = "capped_at_capacity"
        elif quota == 0.0:
            status = "underutilized"
        else:
            status = "nominal_dispatch"

        allocations.append(
            {
                **item,
                "allocated_quota_tonnes": quota,
                "utilization_pct": util_pct,
                "status": status,
            }
        )

    total_allocated = round(sum(a["allocated_quota_tonnes"] for a in allocations), 2)
    total_predicted = round(sum(a["predicted_spice_yield"] for a in allocations), 4)
    total_cap = round(sum(a["effective_capacity_tonnes"] for a in allocations), 2)

    return {
        "schema_version": OPTIMIZER_SCHEMA_VERSION,
        "allocations": allocations,
        "summary": {
            "total_harvest_budget_tonnes": round(budget, 2),
            "total_allocated_quota_tonnes": total_allocated,
            "unallocated_budget_tonnes": round(max(0.0, budget - total_allocated), 2),
            "total_predicted_spice_yield": total_predicted,
            "total_effective_capacity_tonnes": total_cap,
            "throttled_zones": [a["zone_id"] for a in allocations if a["storm_throttled"]],
        },
    }
