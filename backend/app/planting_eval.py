"""Fair comparison and feasibility check of the active run's saved planting plans (M8).

The saved run compared the optimiser with baselines that ignored the 40% zone cap, so at 50 and 100 trees
"greedy" scored higher while breaking a constraint the optimiser had to respect. This module re-scores the
saved MILP plans against baselines that obey every constraint (ml/planting_baselines.py) and validates each
plan independently of the solver. It reads only saved outputs and trains nothing; results are cached by
file time. The historical unconstrained comparison stays available as a labelled reference.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from ml.planting_baselines import benefit_per_tree, compare_plan

from . import integrity, ml_results

_cache: dict[str, Any] = {"key": None, "value": None}
FILES = ("decision_summary.json", "cell_priority.csv", "planting_plans_by_budget.csv", "planting_budget_curve.csv")


def _key() -> tuple:
    return tuple((name, (ml_results.ML_DIR / name).stat().st_mtime_ns if (ml_results.ML_DIR / name).exists() else None)
                 for name in FILES) + (str(ml_results.ML_DIR),)


def _build() -> dict[str, Any]:
    try:
        decision = json.loads((ml_results.ML_DIR / "decision_summary.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"available": False, "note": "decision_summary.json missing or unreadable"}
    cells = ml_results._csv("cell_priority.csv")  # noqa: SLF001
    plans = ml_results._csv("planting_plans_by_budget.csv")  # noqa: SLF001
    curve = ml_results._csv("planting_budget_curve.csv")  # noqa: SLF001
    planting = decision.get("planting") or {}
    a = planting.get("assumptions") or {}
    beta = planting.get("cooling_coefficient_c_per_ndvi_unit")
    needed = {"priority_score", "vegetation_deficit_raw", "capacity_trees", "zone_id", "cell_id"}
    if cells is None or plans is None or curve is None or beta is None or not needed <= set(cells) or \
            not {"min_trees_per_site", "max_zone_share_of_trees", "canopy_m2_per_tree", "canopy_ndvi"} <= set(a):
        return {"available": False, "note": "the saved run lacks the planting inputs needed for the comparison"}
    ndvi = 1 - cells["vegetation_deficit_raw"].to_numpy(dtype=float)   # vegetation deficit = 1 - mean NDVI 2018-2025
    benefit = benefit_per_tree(cells["priority_score"].to_numpy(dtype=float), ndvi, float(a["canopy_m2_per_tree"]),
                               float(a["canopy_ndvi"]), float(beta), planting.get("objective", "priority_weighted"))
    capacity = cells["capacity_trees"].fillna(0).to_numpy(dtype=int)
    zones = cells["zone_id"].astype(str).to_numpy()
    rows = []
    for budget in sorted(int(b) for b in curve["tree_budget"]):
        sites = plans[plans["tree_budget"] == budget].set_index("cell_id")["planned_trees"]
        trees = cells["cell_id"].map(sites).fillna(0).to_numpy(dtype=int)
        saved = curve[curve["tree_budget"] == budget].iloc[0]
        result = compare_plan(trees, cells["priority_score"].to_numpy(dtype=float), benefit, capacity, zones, budget,
                              int(a["min_trees_per_site"]), float(a["max_zone_share_of_trees"]), random_runs=200, seed=42)
        result["solver_status"] = saved.get("milp_status")
        result["saved_objective"] = float(saved.get("milp_objective", np.nan))
        result["objective_reproduced"] = bool(abs(result["milp"]["objective"] - result["saved_objective"]) <= 1e-3 * max(1.0, abs(result["saved_objective"])))
        # Runs from 4 Dec 2026 also save the baseline scores; the runtime comparison must reproduce them.
        saved_baselines = {"greedy_priority_constrained": saved.get("greedy_priority_constrained_objective"),
                           "greedy_benefit_constrained": saved.get("greedy_benefit_constrained_objective"),
                           "random_constrained": saved.get("random_constrained_objective_mean")}
        if all(v is not None and np.isfinite(float(v)) for v in saved_baselines.values()):
            runtime = {"greedy_priority_constrained": result["greedy_priority_constrained"]["objective"],
                       "greedy_benefit_constrained": result["greedy_benefit_constrained"]["objective"],
                       "random_constrained": result["random_constrained"]["objective_mean"]}
            result["baselines_match_saved_run"] = all(abs(runtime[k] - float(v)) <= 1e-4 * max(1.0, abs(float(v)))
                                                      for k, v in saved_baselines.items())
        else:
            result["baselines_match_saved_run"] = None
        rows.append(result)
    return {
        "available": True,
        "budgets": rows,
        "objective": "priority-weighted cooling (priority / 100 x modelled cell cooling x cell area), the optimiser's own objective",
        "constraints": {"min_trees_per_site": int(a["min_trees_per_site"]), "max_zone_share_of_trees": float(a["max_zone_share_of_trees"]),
                        "capacity": "per-cell space from the land-cover classifier", "budget": "at most the requested trees"},
        "baselines": {
            "greedy_priority_constrained": "Highest priority first, obeying capacity, minimum site size and the zone cap",
            "greedy_benefit_constrained": "Highest benefit per tree first, obeying the same constraints",
            "random_constrained": "Random site order (200 runs), obeying the same constraints",
            "greedy_priority_unconstrained_reference": "The historical baseline: highest priority first with no zone cap (its plans break the cap)",
        },
        "all_milp_plans_feasible": all(r["milp"]["feasible"] for r in rows),
        "run_id": integrity.report().get("run_id"),
        "run_at_utc": integrity.report().get("run_at_utc"),
        "baselines_match_saved_run": (None if any(r["baselines_match_saved_run"] is None for r in rows)
                                      else all(r["baselines_match_saved_run"] for r in rows)),
        "milp_never_below_a_feasible_heuristic": all(r["milp_not_below_any_feasible_heuristic"] for r in rows),
        "note": ("Computed by the API at request time from the active run's saved cell table and plans (no re-optimisation): "
                 "the optimiser's plans are the run's, and the baselines are re-run with the same constraints and seed. When the run "
                 "also saved its baseline scores, baselines_match_saved_run confirms the two agree. The historical comparison "
                 "(legacy greedy without the zone cap) is kept only as a labelled reference."),
    }


def fair_comparison() -> dict[str, Any]:
    key = _key()
    if _cache["key"] != key:
        _cache.update(key=key, value=ml_results._clean(_build()))  # noqa: SLF001
    return _cache["value"]


def for_budget(budget: int) -> dict[str, Any] | None:
    data = fair_comparison()
    if not data.get("available"):
        return None
    return next((row for row in data["budgets"] if row["requested_trees"] == int(budget)), None)
