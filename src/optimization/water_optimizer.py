"""Water distribution optimizer for Arrakis settlements (S1-S5).

Implements deterministic two-tier iterative capped proportional redistribution
(water-filling) with exact cent rounding and strict conservation guarantees.
"""

from __future__ import annotations

from functools import lru_cache
import json
import math
from pathlib import Path
from typing import Any

DEFAULT_GRID_PATH = Path(__file__).resolve().parents[2] / "data" / "raw" / "hero_grid.json"


@lru_cache(maxsize=4)
def _load_settlement_names(grid_path_str: str) -> dict[str, str]:
    """Load canonical settlement_id -> settlement_name mapping from hero_grid.json."""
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
    names: dict[str, str] = {}
    for zone_id, zone_data in zones.items():
        if isinstance(zone_data, dict):
            name = zone_data.get("name")
            if isinstance(name, str) and name.strip():
                names[str(zone_id)] = name.strip()
    return names


def _validate_finite_number(value: Any, field_name: str) -> float:
    """Validate that value is a non-boolean finite number and return as float."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} must be a finite number, got {value!r}.")
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"{field_name} must be finite, got {value!r}.")
    return num


def _iterative_water_fill(
    caps: list[float],
    weights: list[float],
    pool: float,
) -> list[float]:
    """Distribute `pool` across items up to `caps[i]` weighted by `weights[i]`.

    Uses iterative capped proportional redistribution so any surplus from
    capped items is redistributed proportionally among remaining uncapped items.
    """
    n = len(caps)
    alloc = [0.0] * n
    remaining_pool = max(0.0, float(pool))
    eps = 1e-12

    if remaining_pool <= eps or n == 0:
        return alloc

    while remaining_pool > eps:
        active = [
            i for i in range(n)
            if (caps[i] - alloc[i]) > eps and weights[i] > eps
        ]
        if not active:
            break

        total_room = sum(caps[i] - alloc[i] for i in active)
        if total_room <= remaining_pool + eps:
            for i in active:
                alloc[i] = caps[i]
            remaining_pool = max(0.0, remaining_pool - total_room)
            break

        total_weight = sum(weights[i] for i in active)
        if total_weight <= eps:
            break

        distributed_this_pass = 0.0
        for i in active:
            room = caps[i] - alloc[i]
            share = remaining_pool * (weights[i] / total_weight)
            add = room if share >= room else share
            alloc[i] += add
            distributed_this_pass += add

        remaining_pool = max(0.0, remaining_pool - distributed_this_pass)
        if distributed_this_pass <= eps:
            break

    return alloc


def _round_allocations_to_cents(
    raw: list[float],
    buffer_need: list[float],
    immediate_deficit: list[float],
    settlement_ids: list[str],
    pool_budget: float,
    total_available_reserves: float,
) -> list[float]:
    """Floor raw allocations to 2 decimals and distribute remaining 0.01 increments.

    Distributes cents by largest fractional remainder without exceeding each
    settlement's `buffer_need[i]`, `pool_budget`, or `total_available_reserves`.
    """
    n = len(raw)
    if n == 0:
        return []

    floored_cents = [math.floor(r * 100.0 + 1e-9) for r in raw]
    cap_cents = [math.floor(bn * 100.0 + 1e-9) for bn in buffer_need]
    for i in range(n):
        if floored_cents[i] > cap_cents[i]:
            floored_cents[i] = cap_cents[i]

    max_budget_cents = min(
        math.floor(pool_budget * 100.0 + 1e-9),
        math.floor(total_available_reserves * 100.0 + 1e-9),
    )
    # Also ensure total allocated never exceeds raw continuous sum rounded down to cents
    # plus whatever fractional cents sum up to cleanly within budget.
    target_total_cents = min(
        max_budget_cents,
        math.floor(sum(raw) * 100.0 + 1e-9),
    )

    current_sum_cents = sum(floored_cents)
    if current_sum_cents > max_budget_cents:
        # Defensive clamp in case of accumulated tiny epsilons
        excess = current_sum_cents - max_budget_cents
        order = sorted(range(n), key=lambda i: (-floored_cents[i], settlement_ids[i]))
        for i in order:
            if excess <= 0:
                break
            take = min(excess, floored_cents[i])
            floored_cents[i] -= take
            excess -= take
        current_sum_cents = sum(floored_cents)

    cents_to_add = max(0, target_total_cents - current_sum_cents)
    if cents_to_add > 0:
        remainders = [(raw[i] * 100.0) - floored_cents[i] for i in range(n)]
        candidates = [
            i for i in range(n)
            if floored_cents[i] + 1 <= cap_cents[i] and remainders[i] > 1e-9
        ]
        # Fallback if all remainders were ~0 due to float truncation but budget remains
        if not candidates:
            candidates = [i for i in range(n) if floored_cents[i] + 1 <= cap_cents[i]]
        candidates.sort(
            key=lambda i: (-remainders[i], -immediate_deficit[i], settlement_ids[i])
        )
        idx = 0
        while cents_to_add > 0 and candidates:
            i = candidates[idx % len(candidates)]
            if floored_cents[i] + 1 <= cap_cents[i]:
                floored_cents[i] += 1
                cents_to_add -= 1
            else:
                candidates.remove(i)
                continue
            idx += 1
            if idx >= len(candidates) and all(
                floored_cents[j] + 1 > cap_cents[j] for j in candidates
            ):
                break

    # Final IEEE-754 float-sum safety check so raw Python sum() never exceeds reserves
    allocated = [round(c / 100.0, 2) for c in floored_cents]
    while sum(allocated) > total_available_reserves:
        nonzero = [i for i in range(n) if floored_cents[i] > 0]
        if not nonzero:
            break
        victim = min(nonzero, key=lambda i: (floored_cents[i], settlement_ids[i]))
        floored_cents[victim] -= 1
        allocated = [round(c / 100.0, 2) for c in floored_cents]

    return allocated


def _days_supply(stock: float, demand: float) -> float:
    """Compute days of water supply capped at 999.0 when demand is 0 or tiny."""
    if demand <= 0.0:
        return 999.0
    return min(999.0, round(stock / demand, 2))


def optimize_water_distribution(
    settlement_states: list[dict],
    total_available_reserves: float,
    target_buffer_days: float = 2.0,
    reserve_buffer_pct: float = 0.10,
    allow_emergency_drawdown: bool = True,
) -> dict:
    """Compute optimal water allocation across settlements using two-tier water-filling.

    Tier 1 covers immediate 1-day survival deficits (optionally tapping into the
    protected emergency reserve when `allow_emergency_drawdown=True`).
    Tier 2 tops up safety buffers toward `target_buffer_days * predicted_demand`
    using only the remaining normal distributable pool.
    """
    if not isinstance(settlement_states, (list, tuple)) or len(settlement_states) == 0:
        raise ValueError("settlement_states must be a non-empty list of dicts.")

    reserves = _validate_finite_number(total_available_reserves, "total_available_reserves")
    if reserves < 0.0:
        raise ValueError("total_available_reserves cannot be negative.")

    buffer_days = _validate_finite_number(target_buffer_days, "target_buffer_days")
    if buffer_days < 1.0:
        raise ValueError("target_buffer_days must be >= 1.0.")

    buffer_pct = _validate_finite_number(reserve_buffer_pct, "reserve_buffer_pct")
    if buffer_pct < 0.0 or buffer_pct > 0.9:
        raise ValueError("reserve_buffer_pct must be within [0.0, 0.9].")

    if not isinstance(allow_emergency_drawdown, bool):
        raise ValueError("allow_emergency_drawdown must be a bool.")

    default_names = _load_settlement_names(str(DEFAULT_GRID_PATH))
    seen_ids: set[str] = set()

    settlement_ids: list[str] = []
    settlement_names: list[str] = []
    demands: list[float] = []
    stocks: list[float] = []
    weights: list[float] = []

    for idx, state in enumerate(settlement_states):
        if not isinstance(state, dict):
            raise ValueError(f"settlement_states[{idx}] must be a dict.")

        raw_id = state.get("settlement_id")
        if not isinstance(raw_id, str) or not raw_id.strip():
            raise ValueError(f"settlement_states[{idx}]['settlement_id'] must be a non-empty string.")
        sid = raw_id.strip()
        if sid in seen_ids:
            raise ValueError(f"Duplicate settlement_id found: {sid!r}.")
        seen_ids.add(sid)

        if "predicted_demand" not in state:
            raise ValueError(f"Missing 'predicted_demand' for settlement {sid!r}.")
        demand = _validate_finite_number(state["predicted_demand"], f"{sid}.predicted_demand")
        if demand < 0.0:
            raise ValueError(f"{sid}.predicted_demand cannot be negative.")

        if "water_stock" not in state:
            raise ValueError(f"Missing 'water_stock' for settlement {sid!r}.")
        stock = _validate_finite_number(state["water_stock"], f"{sid}.water_stock")
        if stock < 0.0:
            raise ValueError(f"{sid}.water_stock cannot be negative.")

        raw_weight = state.get("priority_weight", 1.0)
        if raw_weight is None:
            raw_weight = 1.0
        weight = _validate_finite_number(raw_weight, f"{sid}.priority_weight")
        if weight <= 0.0:
            raise ValueError(f"{sid}.priority_weight must be > 0.")

        if "population" in state and state["population"] is not None:
            pop = _validate_finite_number(state["population"], f"{sid}.population")
            if pop < 0.0:
                raise ValueError(f"{sid}.population cannot be negative.")

        raw_name = state.get("settlement_name")
        if isinstance(raw_name, str) and raw_name.strip():
            sname = raw_name.strip()
        else:
            sname = default_names.get(sid, sid)

        settlement_ids.append(sid)
        settlement_names.append(sname)
        demands.append(demand)
        stocks.append(stock)
        weights.append(weight)

    n = len(settlement_ids)
    immediate_deficits = [max(0.0, demands[i] - stocks[i]) for i in range(n)]
    target_stocks = [demands[i] * buffer_days for i in range(n)]
    buffer_needs = [max(0.0, target_stocks[i] - stocks[i]) for i in range(n)]

    protected_reserve = reserves * buffer_pct
    normal_pool = reserves - protected_reserve

    # Tier 1: Immediate Survival Deficit
    total_immediate_deficit = sum(immediate_deficits)
    if any(d > 0.0 for d in immediate_deficits):
        tier1_pool = reserves if allow_emergency_drawdown else normal_pool
        if tier1_pool >= total_immediate_deficit:
            tier1 = list(immediate_deficits)
        else:
            tier1_weights = [immediate_deficits[i] * weights[i] for i in range(n)]
            tier1 = _iterative_water_fill(immediate_deficits, tier1_weights, tier1_pool)
    else:
        tier1 = [0.0] * n

    # Tier 2: Safety Buffer Top-Up (strictly from normal_pool leftover)
    tier1_sum = sum(tier1)
    tier2_pool = max(0.0, normal_pool - tier1_sum)
    rem_needs = [max(0.0, buffer_needs[i] - tier1[i]) for i in range(n)]
    if tier2_pool > 0.0 and any(r > 0.0 for r in rem_needs):
        tier2_weights = [rem_needs[i] * weights[i] for i in range(n)]
        tier2 = _iterative_water_fill(rem_needs, tier2_weights, tier2_pool)
    else:
        tier2 = [0.0] * n

    raw_alloc = [tier1[i] + tier2[i] for i in range(n)]
    emergency_drawdown_used = allow_emergency_drawdown and (tier1_sum > normal_pool + 1e-9)
    pool_budget = min(reserves, max(normal_pool, tier1_sum)) if emergency_drawdown_used else normal_pool
    distributable_pool = reserves if emergency_drawdown_used else normal_pool

    allocated_liters = _round_allocations_to_cents(
        raw=raw_alloc,
        buffer_need=buffer_needs,
        immediate_deficit=immediate_deficits,
        settlement_ids=settlement_ids,
        pool_budget=pool_budget,
        total_available_reserves=reserves,
    )

    records: list[dict[str, Any]] = []
    for i in range(n):
        sid = settlement_ids[i]
        sname = settlement_names[i]
        demand = demands[i]
        stock = stocks[i]
        imm_def = immediate_deficits[i]
        buf_need = buffer_needs[i]
        alloc = allocated_liters[i]
        post_stock = round(stock + alloc, 4)
        days_rem = _days_supply(stock, demand)
        post_days_rem = _days_supply(post_stock, demand)

        unmet_imm = max(0.0, imm_def - alloc)
        unmet_buf = max(0.0, buf_need - alloc)

        if demand > 0.0 and unmet_imm >= 0.01 - 1e-9:
            status = "critical"
            rec_text = (
                f"CRITICAL: {sname} ({sid}) receives {alloc:,.2f} L but still faces a "
                f"{unmet_imm:,.2f} L immediate deficit ({post_days_rem:.2f} days supply). "
                "Trigger emergency water convoy or demand rationing."
            )
        elif demand > 0.0 and unmet_buf >= 0.01 - 1e-9:
            status = "warning"
            rec_text = (
                f"WARNING: {sname} ({sid}) receives {alloc:,.2f} L to cover immediate demand "
                f"({post_days_rem:.2f} days supply), but remains {unmet_buf:,.2f} L short of "
                f"the {buffer_days:.1f}-day safety buffer."
            )
        else:
            status = "stable"
            rec_text = (
                f"STABLE: {sname} ({sid}) receives {alloc:,.2f} L and maintains "
                f"{post_days_rem:.2f} days of water supply."
            )

        records.append(
            {
                "settlement_id": sid,
                "settlement_name": sname,
                "predicted_demand": round(demand, 4),
                "water_stock": round(stock, 4),
                "immediate_deficit": round(imm_def, 4),
                "buffer_need": round(buf_need, 4),
                "allocated_liters": alloc,
                "post_allocation_stock": post_stock,
                "days_remaining": days_rem,
                "post_allocation_days_remaining": post_days_rem,
                "status": status,
                "priority_rank": 0,
                "recommendation_text": rec_text,
            }
        )

    severity_order = {"critical": 0, "warning": 1, "stable": 2}
    records.sort(
        key=lambda r: (
            severity_order[r["status"]],
            -r["immediate_deficit"],
            r["settlement_id"],
        )
    )
    for rank, rec in enumerate(records, start=1):
        rec["priority_rank"] = rank

    total_allocated = round(sum(allocated_liters), 2)
    remaining_reserves = round(max(0.0, reserves - total_allocated), 2)
    total_predicted_demand = round(sum(demands), 2)
    total_imm_def_rounded = round(total_immediate_deficit, 2)
    unmet_imm_total = round(
        sum(max(0.0, immediate_deficits[i] - allocated_liters[i]) for i in range(n)),
        2,
    )

    critical_items = [r for r in records if r["status"] == "critical"]
    warning_items = [r for r in records if r["status"] == "warning"]

    if critical_items:
        overall_status = "critical_shortage"
    elif warning_items or emergency_drawdown_used:
        overall_status = "buffer_constrained"
    else:
        overall_status = "optimal"

    recommendations: list[str] = []
    if overall_status == "critical_shortage":
        crit_names = ", ".join(f"{r['settlement_name']} ({r['settlement_id']})" for r in critical_items)
        recommendations.append(
            f"Critical shortage across network: {total_allocated:,.2f} L dispatched, leaving "
            f"{unmet_imm_total:,.2f} L unmet immediate deficit at {crit_names}."
        )
    elif overall_status == "buffer_constrained":
        recommendations.append(
            f"Immediate 1-day demand met across all settlements ({total_allocated:,.2f} L dispatched), "
            f"but safety buffers ({buffer_days:.1f} days) are partially constrained."
        )
    else:
        recommendations.append(
            f"Optimal distribution achieved: {total_allocated:,.2f} L dispatched; all settlements "
            f"meet or exceed the {buffer_days:.1f}-day safety buffer."
        )

    if emergency_drawdown_used:
        recommendations.append(
            f"Emergency drawdown activated: dipped into the {protected_reserve:,.2f} L protected "
            f"reserve to cover Tier 1 survival deficits ({remaining_reserves:,.2f} L reserves remaining)."
        )
    elif not allow_emergency_drawdown and total_immediate_deficit > normal_pool + 1e-9:
        recommendations.append(
            f"Emergency drawdown is disabled; {protected_reserve:,.2f} L protected reserve was "
            "held back even though immediate deficits exceeded the normal pool."
        )
    else:
        recommendations.append(
            f"Protected reserve preserved at >= {protected_reserve:,.2f} L "
            f"({remaining_reserves:,.2f} L total reserves remaining)."
        )

    if critical_items:
        top = critical_items[0]
        recommendations.append(
            f"Top survival priority: {top['settlement_name']} ({top['settlement_id']}) "
            f"with {top['immediate_deficit']:,.2f} L immediate deficit."
        )
    elif warning_items:
        warn_ids = ", ".join(r["settlement_id"] for r in warning_items)
        recommendations.append(
            f"Monitor buffer recovery for {warn_ids} during the next desalination cycle."
        )

    summary = {
        "total_available_reserves": round(reserves, 2),
        "protected_reserve": round(protected_reserve, 2),
        "distributable_pool": round(distributable_pool, 2),
        "total_allocated_liters": total_allocated,
        "remaining_reserves": remaining_reserves,
        "total_predicted_demand": total_predicted_demand,
        "total_immediate_deficit": total_imm_def_rounded,
        "unmet_immediate_deficit": unmet_imm_total,
        "overall_status": overall_status,
    }

    return {
        "summary": summary,
        "allocations": records,
        "recommendations": recommendations,
    }
