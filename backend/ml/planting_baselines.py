"""Fair baselines and an independent feasibility check for the planting optimiser (M8).

The MILP in ``decision.solve_plan`` maximises  sum_i benefit_i * n_i  subject to
  * sum_i n_i <= requested budget            (allocated trees can be fewer than requested)
  * n_i integer, 0 <= n_i <= capacity_i
  * n_i == 0 or n_i >= min_trees_per_site    (a site is worth setting up only above a minimum)
  * trees in any zone <= max_zone_share * allocated trees   (zone fairness)

The historical baselines ("greedy: highest priority first", "random sites") ignored the zone
share, so at small budgets they could score above the optimiser while breaking a constraint the
optimiser had to respect. The baselines here obey every constraint, so the comparison is fair:
a proven-optimal MILP plan can never score below them (beyond solver tolerance).

Pure numpy / pandas, no solver: the API also uses it to check the saved plans of the active run.
"""

from __future__ import annotations

from typing import Iterable

import numpy as np

TOLERANCE = 1e-6


def benefit_per_tree(priority: np.ndarray, ndvi_mean: np.ndarray, canopy_m2_per_tree: float, canopy_ndvi: float,
                     cooling_c_per_ndvi_unit: float, objective: str = "priority_weighted") -> np.ndarray:
    """Objective weight of one tree in each cell, identical to ``decision.run_decision``.

    cooling_area = canopy * max(canopy_ndvi - ndvi, 0) * (-beta)   (deg C * m2, the cell area cancels)
    benefit      = priority / 100 * cooling_area                 (or cooling_area for "cooling_only")
    """
    gain = canopy_m2_per_tree * np.clip(canopy_ndvi - np.asarray(ndvi_mean, float), 0, None)
    cooling_area = gain * -float(cooling_c_per_ndvi_unit)
    if objective == "cooling_only":
        return cooling_area
    return np.asarray(priority, float) / 100.0 * cooling_area


def validate_plan(trees: Iterable, capacity: Iterable, zones: Iterable, budget: int, min_trees_per_site: int,
                  max_zone_share: float, tol: float = TOLERANCE) -> dict:
    """Check a plan against every optimiser constraint, independently of the solver."""
    n = np.asarray(list(trees) if not isinstance(trees, np.ndarray) else trees, float)
    cap = np.asarray(list(capacity) if not isinstance(capacity, np.ndarray) else capacity, float)
    z = np.asarray(list(zones) if not isinstance(zones, np.ndarray) else zones)
    violations: list[str] = []
    if n.shape != cap.shape or n.shape != z.shape:
        return {"feasible": False, "violations": ["plan, capacity and zones have different lengths"], "allocated_trees": None}
    if not np.all(np.isfinite(n)):
        violations.append("non-finite tree counts")
        n = np.nan_to_num(n)
    if np.any(np.abs(n - np.round(n)) > tol):
        violations.append("tree counts are not integers")
    if np.any(n < -tol):
        violations.append("negative tree counts")
    over = n > cap + tol
    if over.any():
        violations.append(f"{int(over.sum())} cell(s) above their capacity")
    small = (n > tol) & (n < min_trees_per_site - tol)
    if small.any():
        violations.append(f"{int(small.sum())} site(s) below the minimum of {min_trees_per_site} trees")
    total = float(n.sum())
    if total > budget + tol:
        violations.append(f"{total:.0f} trees allocated for a budget of {budget}")
    zone_share = {}
    if total > 0:
        for zone in np.unique(z):
            share = float(n[z == zone].sum() / total)
            zone_share[str(zone)] = share
            if share > max_zone_share + tol:
                violations.append(f"zone {zone} holds {share:.1%} of the trees (cap {max_zone_share:.0%})")
    return {"feasible": not violations, "violations": violations, "allocated_trees": int(round(total)),
            "requested_trees": int(budget), "sites": int((n > tol).sum()),
            "max_zone_share": max(zone_share.values()) if zone_share else 0.0}


def _repair_zone_share(trees: np.ndarray, value: np.ndarray, zones: np.ndarray, min_site: int, share: float) -> np.ndarray:
    """If fewer trees than requested were placed, zone shares are measured against the smaller total; remove the
    least valuable trees from any zone that is now above its share until the plan is feasible."""
    trees = trees.copy()
    for _ in range(10_000):
        total = trees.sum()
        if total == 0:
            return trees
        worst, worst_excess = None, 0.0
        for zone in np.unique(zones):
            excess = trees[zones == zone].sum() - share * total
            if excess > worst_excess + TOLERANCE:
                worst, worst_excess = zone, excess
        if worst is None:
            return trees
        members = np.flatnonzero((zones == worst) & (trees > 0))
        i = members[np.argmin(value[members])]  # least valuable site in the over-full zone
        # Take one tree; a site that would fall below the minimum is closed entirely.
        trees[i] = trees[i] - 1 if trees[i] - 1 >= min_site else 0
    return trees


def constrained_greedy(order: np.ndarray, capacity: np.ndarray, zones: np.ndarray, value: np.ndarray, budget: int,
                       min_trees_per_site: int, max_zone_share: float) -> np.ndarray:
    """Fill cells in ``order`` with as many trees as fit, obeying capacity, minimum site size and the zone cap.

    The zone cap is applied against the requested budget while filling (floor(share * budget) per zone); if
    the budget cannot be fully placed, a repair step removes the least valuable trees so every zone also stays
    within its share of the trees actually allocated.
    """
    cap = np.asarray(capacity, int)
    zones = np.asarray(zones)
    trees = np.zeros(len(cap), dtype=int)
    room = {zone: int(np.floor(max_zone_share * budget + TOLERANCE)) for zone in np.unique(zones)}
    left = int(budget)
    for i in order:
        if left < min_trees_per_site:
            break
        k = min(int(cap[i]), left, room[zones[i]])
        if k < min_trees_per_site:
            continue
        trees[i] = k
        left -= k
        room[zones[i]] -= k
    if trees.sum() < budget:
        trees = _repair_zone_share(trees, np.asarray(value, float), zones, min_trees_per_site, max_zone_share)
    return trees


def unconstrained_greedy(order: np.ndarray, capacity: np.ndarray, budget: int, min_trees_per_site: int) -> np.ndarray:
    """The historical baseline: no zone cap (kept only as a reference)."""
    trees = np.zeros(len(capacity), dtype=int)
    left = int(budget)
    for i in order:
        k = min(int(capacity[i]), left)
        if k < min_trees_per_site:
            continue
        trees[i] = k
        left -= k
    return trees


def compare_plan(milp_trees: np.ndarray, priority: np.ndarray, benefit: np.ndarray, capacity: np.ndarray,
                 zones: np.ndarray, budget: int, min_trees_per_site: int, max_zone_share: float,
                 random_runs: int = 200, seed: int = 42) -> dict:
    """Score a saved optimiser plan against constraint-matched baselines and the historical unconstrained one."""
    priority, benefit = np.asarray(priority, float), np.asarray(benefit, float)
    capacity, zones = np.asarray(capacity, int), np.asarray(zones)
    milp_trees = np.asarray(milp_trees, int)
    by_priority = np.argsort(-priority, kind="stable")
    by_value = np.argsort(-benefit, kind="stable")
    args = (capacity, zones, benefit, budget, min_trees_per_site, max_zone_share)

    def score(trees):
        return float(benefit @ trees)

    def checked(trees):
        v = validate_plan(trees, capacity, zones, budget, min_trees_per_site, max_zone_share)
        return {"objective": score(trees), "allocated_trees": v["allocated_trees"], "sites": v["sites"],
                "max_zone_share": v["max_zone_share"], "feasible": v["feasible"], "violations": v["violations"]}

    rng = np.random.default_rng(seed)
    random_scores = np.array([score(constrained_greedy(rng.permutation(len(capacity)), *args)) for _ in range(random_runs)])
    milp = checked(milp_trees)
    greedy_p = checked(constrained_greedy(by_priority, *args))
    greedy_v = checked(constrained_greedy(by_value, *args))
    legacy = checked(unconstrained_greedy(by_priority, capacity, budget, min_trees_per_site))
    best_heuristic = max(greedy_p["objective"], greedy_v["objective"], float(random_scores.max()) if len(random_scores) else 0.0)

    def gain(a, b):
        return float((a / b - 1) * 100) if b else None

    return {
        "requested_trees": int(budget),
        "milp": milp,
        "greedy_priority_constrained": greedy_p,
        "greedy_benefit_constrained": greedy_v,
        "random_constrained": {"runs": int(random_runs), "objective_mean": float(random_scores.mean()),
                               "objective_p95": float(np.percentile(random_scores, 95)),
                               "objective_max": float(random_scores.max())},
        "greedy_priority_unconstrained_reference": legacy,
        "milp_gain_over_greedy_priority_constrained_pct": gain(milp["objective"], greedy_p["objective"]),
        "milp_gain_over_greedy_benefit_constrained_pct": gain(milp["objective"], greedy_v["objective"]),
        "milp_gain_over_random_constrained_pct": gain(milp["objective"], float(random_scores.mean())),
        # Relative tolerance matches the solver's default MIP gap (1e-4) with margin.
        "milp_not_below_any_feasible_heuristic": bool(milp["objective"] >= best_heuristic * (1 - 1e-4) - TOLERANCE),
    }
