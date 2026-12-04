"""GreenPulse decision engine: the single source of truth for priority, zones and planting plans.

Reads the saved outputs of the offline ML/statistics pipeline (``python -m ml run``, modules
M0-M8) from ``backend/data/ml``. Nothing here trains a model or re-runs the optimiser; results are
cached and reloaded when any output file changes.

Method (M8):
* Four criteria per 50 m cell, each robust-scaled to 0-100: summer heat (Landsat LST), vegetation
  deficit (1 - mean Sentinel-2 NDVI), confirmed NDVI decline (monthly + annual trend tests) and
  built-up index (NDBI).
* Cell priority = sum of AHP weight x criterion score (weights from pairwise judgements, checked by
  the consistency ratio); TOPSIS and 2,000 random weight draws test how robust the ranking is.
* Zone priority = area-weighted mean of its cells' priorities.
* Planting plans: mixed-integer linear programme for each precomputed number of trees.
"""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np
import pandas as pd

from . import config, integrity, ml_results
from .data_loader import load_required_dataset, zone_key

CRITERIA: list[dict[str, Any]] = [
    {"key": "heat", "label": "Summer heat", "short": "Heat", "raw_unit": "°C", "raw_decimals": 1,
     "description": "Mean April-June land surface temperature 2014-2025 (Landsat). Higher = hotter."},
    {"key": "vegetation_deficit", "label": "Vegetation deficit", "short": "Low vegetation", "raw_unit": "", "raw_decimals": 3,
     "description": "1 - mean Sentinel-2 NDVI 2018-2025. Higher = less green."},
    {"key": "confirmed_decline", "label": "Confirmed decline", "short": "Decline", "raw_unit": "NDVI/yr", "raw_decimals": 4,
     "description": "NDVI loss rate, counted only where the monthly seasonal-Kendall test is significant and the annual Sen slope is also negative."},
    {"key": "built_up", "label": "Built-up", "short": "Built-up", "raw_unit": "NDBI", "raw_decimals": 3,
     "description": "Normalised Difference Built-up Index 2025. Higher = more paved or roofed."},
]
CRITERION_KEYS = [criterion["key"] for criterion in CRITERIA]
FORMULA = "Priority = w_heat x Heat + w_veg x VegetationDeficit + w_decline x ConfirmedDecline + w_built x BuiltUp (each criterion 0-100)"
ZONE_RULE = "Zone priority = area-weighted mean of the priorities of its 50 m cells"
DISCLAIMER = ("Decision support from satellite data. Priorities rank where greening helps most; planting plans need "
              "ground review before any work. Cooling is an association measured from satellite data, not a controlled "
              "experiment. Modelled PM2.5/PM10 is regional context only and does not affect priority.")
DEFAULT_TOP_K = 40

# Per-cell columns exposed by the API (cell_priority.csv first, then the other model outputs).
PRIORITY_COLUMNS = [
    "cell_id", "zone_id", "zone_name", "centroid_latitude", "centroid_longitude", "cell_area_m2",
    *[f"{key}_raw" for key in CRITERION_KEYS], *[f"{key}_score" for key in CRITERION_KEYS],
    "confirmed_decline_flag", "priority_score", "priority_rank", "topsis_closeness", "topsis_rank", "equal_weight_rank",
    "top_k_probability", "rank_p05", "rank_p95", "capacity_trees", "planned_trees", "expected_ndvi_gain", "expected_cooling_c",
]
EXTRA_SOURCES = [
    ("cell_trends.csv", ["s2_sen_slope", "s2_mk_p", "s2_trend", "ndvi_mean_2018_2025", "endpoint_change", "landsat_trend"]),
    ("cell_monthly_trends.csv", {"seasonal_sen_slope": "monthly_sen_slope", "trend": "monthly_trend"}),
    ("cell_clusters.csv", ["cluster"]),
    ("cell_anomalies.csv", {"anomaly_score": "anomaly_score", "anomaly_rank": "anomaly_rank", "is_anomaly": "is_anomaly", "drivers": "anomaly_drivers"}),
    ("cells_heat.csv", ["lst_mean", "lst_sen_slope_c_per_year"]),
]

_cache: dict[str, Any] = {"key": None}


class EngineUnavailable(LookupError):
    """The ML outputs needed for this request are missing (run ``python -m ml run``)."""


# ---------------------------------------------------------------- helpers


def _clean(value: Any) -> Any:
    return ml_results._clean(value)  # noqa: SLF001 - shared JSON-safety helper


def _r(value: Any, digits: int = 3) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, digits) if math.isfinite(number) else None


def _fresh() -> dict[str, Any]:
    """Cache keyed by the mtimes of the ML outputs and of the zone CSVs used for descriptive indicators."""
    raw = []
    for name in config.REQUIRED_FILES.values():
        path = config.RAW_DATA_DIR / name
        raw.append((str(path), path.stat().st_mtime_ns if path.exists() else None))
    key = (ml_results._key(), tuple(raw))  # noqa: SLF001 - same file-mtime key as the ML results module
    if _cache.get("key") != key:
        _cache.clear()
        _cache["key"] = key
    return _cache


def available() -> bool:
    """True only when a complete, internally consistent decision-engine run is present.

    A mixed or corrupt run (see app/integrity.py) is reported as unavailable instead of being served.
    """
    if not (ml_results.available() and (ml_results.ML_DIR / "cell_priority.csv").exists()):
        return False
    return bool(integrity.report().get("servable"))


def unavailable_reason() -> str:
    if not (ml_results.available() and (ml_results.ML_DIR / "cell_priority.csv").exists()):
        return "Decision-engine results not found. Run `python -m ml run` in the backend folder."
    errors = integrity.report().get("errors") or []
    return ("The saved ML outputs failed their integrity checks and are not served: " + "; ".join(errors[:3])
            + ". Re-run `python -m ml run` in the backend folder.") if errors else ""


def provenance() -> dict[str, Any]:
    """Compact integrity/provenance status shown next to every result."""
    rep = integrity.report()
    return {"status": rep.get("status"), "run_at_utc": rep.get("run_at_utc"), "run_id": rep.get("run_id"),
            "stale_inputs": rep.get("stale_inputs") or [],
            "errors": rep.get("errors") or [],
            "warnings": [c["detail"] for c in rep.get("checks", []) if c.get("status") == "warning"][:6]}


def _decision() -> dict[str, Any]:
    cache = _fresh()
    if "decision" not in cache:
        cache["decision"] = ml_results._json("decision_summary.json") or {}  # noqa: SLF001
    return cache["decision"]


def _judgements() -> tuple[dict[str, Any], str]:
    """The pairwise judgements behind the served weights, and where they come from.

    Runs from 4 Dec 2026 save them in decision_summary.json. For older runs the current
    decision_config.json is used only if its hash still matches the one recorded for the run;
    otherwise someone has edited the judgements without re-running, and showing them next to
    the old weights would be wrong.
    """
    saved = (_decision().get("ahp") or {}).get("judgements")
    if isinstance(saved, dict) and saved:
        return saved, "saved with the run"
    path = integrity.DECISION_CONFIG_PATH
    recorded = ((ml_results._json("run_metadata.json") or {}).get("dataset_sha256") or {}).get("decision_config")  # noqa: SLF001
    try:
        current = integrity._sha256(path)  # noqa: SLF001
        judgements = (json.loads(path.read_text(encoding="utf-8")).get("ahp") or {}).get("judgements") or {}
    except (OSError, json.JSONDecodeError):
        return {}, "decision_config.json unreadable"
    if recorded and current == recorded:
        return judgements, "decision_config.json (unchanged since the run)"
    return {}, "decision_config.json changed after the run; re-run `python -m ml run` to use the new judgements"


def weights() -> dict[str, float]:
    """Official AHP weights (sum to 1), exactly as saved by the run. Never re-derived."""
    raw = ((_decision().get("ahp") or {}).get("weights") or {})
    values = {key: float(raw[key]) for key in CRITERION_KEYS
              if isinstance(raw.get(key), (int, float)) and not isinstance(raw.get(key), bool) and math.isfinite(raw[key])}
    total = sum(values.values())
    if len(values) != len(CRITERION_KEYS) or total <= 0:
        raise EngineUnavailable("The saved decision summary has no complete set of AHP weights. Run `python -m ml run`.")
    return {key: value / total for key, value in values.items()}


def top_k() -> int:
    return int((_decision().get("robustness") or {}).get("top_k") or DEFAULT_TOP_K)


# ---------------------------------------------------------------- cells


def _frame() -> pd.DataFrame:
    cache = _fresh()
    if "frame" in cache:
        return cache["frame"]
    priority = ml_results._csv("cell_priority.csv")  # noqa: SLF001
    if priority is None or priority.empty:
        raise EngineUnavailable("Decision-engine results not found. Run `python -m ml run` in the backend folder.")
    frame = priority[[c for c in PRIORITY_COLUMNS if c in priority.columns]].copy()
    for name, columns in EXTRA_SOURCES:
        extra = ml_results._csv(name)  # noqa: SLF001
        if extra is None:
            continue
        mapping = columns if isinstance(columns, dict) else {c: c for c in columns}
        present = {src: dst for src, dst in mapping.items() if src in extra.columns}
        if present:
            frame = frame.merge(extra[["cell_id", *present]].rename(columns=present), on="cell_id", how="left")
    trend_codes = {"significant decline": -1, "significant increase": 1}
    if "s2_trend" in frame:
        frame["trend_code"] = frame["s2_trend"].map(trend_codes).fillna(0).astype(int)
    if "monthly_trend" in frame:
        # NaN (no monthly series for the cell) stays NaN so the map shows "no data", not "no trend".
        frame["monthly_trend_code"] = frame["monthly_trend"].map({**trend_codes, "no significant trend": 0})
    frame["zone_id"] = frame["zone_id"].map(zone_key)
    frame = frame.sort_values("priority_rank").reset_index(drop=True)
    cache["frame"] = frame
    return frame


def cells() -> list[dict[str, Any]]:
    cache = _fresh()
    if "cells" not in cache:
        cache["cells"] = [_clean(row) for row in _frame().to_dict(orient="records")]
    return cache["cells"]


def cell(cell_id: str) -> dict[str, Any] | None:
    cache = _fresh()
    if "cell_index" not in cache:
        cache["cell_index"] = {row["cell_id"]: row for row in cells()}
    return cache["cell_index"].get(str(cell_id).strip())


def contributions(row: dict[str, Any], w: dict[str, float] | None = None) -> list[dict[str, Any]]:
    """Weighted points each criterion adds to a cell or zone priority, largest first."""
    w = w or weights()
    items = []
    for criterion in CRITERIA:
        score = _r(row.get(f"{criterion['key']}_score"), 2)
        items.append({"key": criterion["key"], "label": criterion["label"], "weight": round(w[criterion["key"]], 4),
                      "score": score, "points": None if score is None else round(w[criterion["key"]] * score, 2)})
    return sorted(items, key=lambda item: -(item["points"] or 0))


def top_cells(limit: int = 10) -> list[dict[str, Any]]:
    keep = ["cell_id", "zone_id", "zone_name", "priority_score", "priority_rank", "top_k_probability", "rank_p05", "rank_p95",
            "planned_trees", "centroid_latitude", "centroid_longitude", *[f"{k}_score" for k in CRITERION_KEYS]]
    out = []
    for row in cells()[:limit]:
        item = {key: row.get(key) for key in keep}
        item["drivers"] = [c["key"] for c in contributions(row)[:2]]
        out.append(item)
    return out


# ---------------------------------------------------------------- zones


def _zone_indicators() -> dict[str, dict[str, Any]]:
    """Descriptive zone context (not part of the score): green cover, land cover and NDVI change."""
    out: dict[str, dict[str, Any]] = {}

    def frame(key: str) -> pd.DataFrame:
        try:
            return load_required_dataset(key)
        except Exception:  # descriptive context must never break the ranking
            return pd.DataFrame()

    for record in frame("zone_ndvi").to_dict(orient="records"):
        zid = zone_key(record.get("zone_id"))
        if zid:
            out.setdefault(zid, {}).update({"green_cover_percent": _r(record.get("green_cover_percent"), 2),
                                            "mean_ndvi": _r(record.get("mean_ndvi"), 4),
                                            "zone_area_hectares": _r(record.get("zone_area_hectares"), 2)})
    for record in frame("land_cover").to_dict(orient="records"):
        zid = zone_key(record.get("zone_id"))
        if zid:
            out.setdefault(zid, {}).update({key: _r(record.get(key), 2) for key in
                                            ("tree_percent", "grass_percent", "built_up_percent", "bare_land_percent",
                                             "potential_plantable_percent")})
    history = frame("historical_ndvi")
    if not history.empty and {"zone_id", "year", "mean_ndvi"} <= set(history.columns):
        history = history.assign(zone_id=history["zone_id"].map(zone_key),
                                 year=pd.to_numeric(history["year"], errors="coerce"),
                                 mean_ndvi=pd.to_numeric(history["mean_ndvi"], errors="coerce"))
        history = history[np.isfinite(history["year"]) & history["mean_ndvi"].notna()]
        if not history.empty:
            first, last = int(history["year"].min()), int(history["year"].max())
            for zid, group in history.groupby("zone_id"):
                by_year = group.groupby("year")["mean_ndvi"].mean()
                if first in by_year and last in by_year and first != last:
                    out.setdefault(zid, {}).update({"ndvi_change": _r(by_year[last] - by_year[first], 4),
                                                    "ndvi_change_years": [first, last]})
    return out


def zone_table(w: dict[str, float] | None = None, scores: pd.Series | None = None) -> pd.DataFrame:
    """Area-weighted zone means of priority and of each criterion; ``scores`` overrides cell priority."""
    frame = _frame().copy()
    if scores is not None:
        frame["priority_score"] = scores.to_numpy()
    k = top_k()
    frame["in_top_k"] = frame["priority_score"].rank(ascending=False, method="first") <= k
    area = frame["cell_area_m2"].astype(float)
    columns = ["priority_score", *[f"{key}_score" for key in CRITERION_KEYS], "top_k_probability"]
    weighted = frame[columns].mul(area, axis=0).assign(zone_id=frame["zone_id"], area=area)
    sums = weighted.groupby("zone_id").sum(numeric_only=True)
    table = sums[columns].div(sums["area"], axis=0)
    table["area_m2"] = sums["area"]
    table["cells"] = frame.groupby("zone_id").size()
    table["top_k_cells"] = frame.groupby("zone_id")["in_top_k"].sum().astype(int)
    table["planned_trees"] = frame.groupby("zone_id")["planned_trees"].sum().astype(int) if "planned_trees" in frame else 0
    table["zone_name"] = frame.groupby("zone_id")["zone_name"].first()
    table = table.rename(columns={"priority_score": "mean_priority"}).reset_index()
    table = table.sort_values(["mean_priority", "zone_id"], ascending=[False, True]).reset_index(drop=True)
    table["rank"] = np.arange(1, len(table) + 1)
    return table


def zones() -> list[dict[str, Any]]:
    cache = _fresh()
    if "zones" in cache:
        return cache["zones"]
    w = weights()
    frame = _frame()
    indicators = _zone_indicators()
    out = []
    for row in zone_table().to_dict(orient="records"):
        zid = row["zone_id"]
        in_zone = frame[frame["zone_id"] == zid].sort_values("priority_rank")
        parts = contributions(row, w)
        out.append(_clean({
            "zone_id": zid,
            "zone_name": row["zone_name"],
            "rank": int(row["rank"]),
            "mean_priority": _r(row["mean_priority"], 2),
            "criteria": {key: _r(row[f"{key}_score"], 2) for key in CRITERION_KEYS},
            "contributions": parts,
            "drivers": [item["key"] for item in parts[:2]],
            "cells": int(row["cells"]),
            "area_hectares": _r(row["area_m2"] / 10_000, 2),
            "top_k_cells": int(row["top_k_cells"]),
            "mean_top_k_probability": _r(row["top_k_probability"], 3),
            "planned_trees_default_plan": int(row["planned_trees"]),
            "top_cells": in_zone["cell_id"].head(5).tolist(),
            "best_cell_rank": int(in_zone["priority_rank"].iloc[0]) if not in_zone.empty else None,
            "confirmed_decline_cells": int(in_zone["confirmed_decline_flag"].astype(bool).sum()) if "confirmed_decline_flag" in in_zone else None,
            "indicators": indicators.get(zid, {}),
        }))
    cache["zones"] = out
    return out


def zone(zone_id: str) -> dict[str, Any] | None:
    key = zone_key(zone_id)
    return next((row for row in zones() if row["zone_id"] == key), None)


# ---------------------------------------------------------------- method, plans, scenario


def method() -> dict[str, Any]:
    decision = _decision()
    ahp = decision.get("ahp") or {}
    w = weights()
    criteria_text = decision.get("criteria_used") or {}
    meta = ml_results._json("run_metadata.json") or {}  # noqa: SLF001
    judgements, judgements_source = _judgements()
    return _clean({
        "available": True,
        "name": "AHP-weighted cell priority (M8 decision engine)",
        "formula": FORMULA,
        "zone_rule": ZONE_RULE,
        "criteria": [{**criterion, "weight": round(w[criterion["key"]], 4), "data": criteria_text.get(criterion["key"])}
                     for criterion in CRITERIA],
        # Matches backend/ml/decision.py::_robust_scale (quantiles 0.02 and 0.98).
        "scaling": "Each criterion is robust-scaled to 0-100 across the scored cells (2nd-98th percentile, clipped).",
        "ahp": {
            "weights": {key: round(value, 4) for key, value in w.items()},
            "consistency_ratio": _r(ahp.get("consistency_ratio"), 4),
            "lambda_max": _r(ahp.get("lambda_max"), 4),
            "consistent": ahp.get("consistent_cr_below_0_10"),
            "source": ahp.get("source"),
            "status": "team draft" if "draft" in str(ahp.get("source", "")).lower() else "as configured",
            "judgements": judgements,
            "judgements_source": judgements_source,
        },
        "provenance": provenance(),
        "robustness": decision.get("robustness") or {},
        "top_k": top_k(),
        "cells_scored": decision.get("cells_scored") or len(cells()),
        "cells_excluded_note": "Grid fragments under 1,000 m² are not scored.",
        "run_at_utc": meta.get("run_at_utc"),
        "disclaimer": DISCLAIMER,
    })


def plan_budgets() -> list[int]:
    curve = ml_results._csv("planting_budget_curve.csv")  # noqa: SLF001
    return sorted(int(b) for b in curve["tree_budget"]) if curve is not None and "tree_budget" in curve else []


def default_budget() -> int | None:
    budget = (_decision().get("planting") or {}).get("tree_budget")
    budgets = plan_budgets()
    if budget in budgets:
        return int(budget)
    return budgets[len(budgets) // 2] if budgets else None


def plan(trees: int) -> dict[str, Any] | None:
    result = ml_results.ml_plan(int(trees))
    if result is None:
        return None
    planting = _decision().get("planting") or {}
    from . import air, planting_eval  # noqa: PLC0415 - both read saved outputs only

    benefit = air.tree_benefit(int(trees))
    return {**result, "available_budgets": plan_budgets(), "default_budget": default_budget(),
            "requested_trees": int(trees), "allocated_trees": (result.get("metrics") or {}).get("trees"),
            "solver": planting.get("solver"), "solver_status": (result.get("metrics") or {}).get("milp_status"),
            "fair_comparison": planting_eval.for_budget(int(trees)),
            "air_benefit": benefit if isinstance(benefit, dict) else None,
            "assumptions": planting.get("assumptions"), "capacity_rule": planting.get("capacity_rule"),
            "caveat": planting.get("caveat"), "disclaimer": DISCLAIMER}


def plan_summary() -> dict[str, Any]:
    planting = _decision().get("planting") or {}
    optimised = planting.get("optimised_plan") or {}
    from . import planting_eval  # lazy: planting_eval reads the same saved run

    try:
        fair = planting_eval.for_budget(int(default_budget())) if default_budget() else None
    except Exception:  # the summary must load even if the comparison cannot be computed
        fair = None
    return _clean({
        "default_budget": default_budget(),
        "available_budgets": plan_budgets(),
        "trees": optimised.get("trees"),
        "sites": optimised.get("sites"),
        "mean_cooling_in_planted_cells_c": optimised.get("mean_cooling_in_planted_cells_c"),
        "trees_by_zone": planting.get("trees_by_zone") or {},
        # Gains against baselines that obey the same constraints (the fair comparison).
        "gain_over_greedy_pct": (fair or {}).get("milp_gain_over_greedy_priority_constrained_pct"),
        "gain_over_greedy_benefit_pct": (fair or {}).get("milp_gain_over_greedy_benefit_constrained_pct"),
        "gain_over_random_pct": (fair or {}).get("milp_gain_over_random_constrained_pct"),
        "baselines_obey_constraints": fair is not None,
        # The saved run's historical comparison (greedy without the zone cap; its plans are infeasible).
        "gain_over_unconstrained_greedy_reference_pct": planting.get("milp_gain_over_greedy_priority_pct"),
        "assumptions": planting.get("assumptions"),
        "caveat": planting.get("caveat"),
    })


def normalise_weights(raw: dict[str, Any]) -> dict[str, float] | None:
    values = {}
    for key in CRITERION_KEYS:
        value = raw.get(key, 0)
        try:
            number = float(value)
        except (TypeError, ValueError):
            number = 0.0
        values[key] = min(max(number, 0.0), 100.0) if math.isfinite(number) else 0.0
    total = sum(values.values())
    if total <= 0:
        return None
    return {key: value / total for key, value in values.items()}


def scenario(raw_weights: dict[str, Any], limit: int = 10) -> dict[str, Any] | None:
    """Re-rank every cell and zone with hypothetical weights (raw 0-100 values, normalised)."""
    w = normalise_weights(raw_weights)
    if w is None:
        return None
    frame = _frame()
    score_matrix = frame[[f"{key}_score" for key in CRITERION_KEYS]].to_numpy(float)
    scenario_scores = pd.Series(score_matrix @ np.array([w[k] for k in CRITERION_KEYS]), index=frame.index)
    official = frame["priority_score"].astype(float)
    k = top_k()
    official_top = set(frame.loc[official.rank(ascending=False, method="first") <= k, "cell_id"])
    scenario_rank = scenario_scores.rank(ascending=False, method="first").astype(int)
    scenario_top = set(frame.loc[scenario_rank <= k, "cell_id"])
    official_zones = zone_table()
    scenario_zones = zone_table(scores=scenario_scores)
    official_rank = dict(zip(official_zones["zone_id"], official_zones["rank"]))
    zones_out = [{
        "zone_id": row["zone_id"], "zone_name": row["zone_name"],
        "scenario_mean_priority": _r(row["mean_priority"], 2), "scenario_rank": int(row["rank"]),
        "official_mean_priority": _r(official_zones.set_index("zone_id").loc[row["zone_id"], "mean_priority"], 2),
        "official_rank": int(official_rank[row["zone_id"]]),
        "rank_change": int(official_rank[row["zone_id"]] - row["rank"]),
        "scenario_top_k_cells": int(row["top_k_cells"]),
    } for row in scenario_zones.to_dict(orient="records")]
    order = scenario_rank.sort_values().index[:limit]
    top = [{"cell_id": frame.at[i, "cell_id"], "zone_id": frame.at[i, "zone_id"], "scenario_score": _r(scenario_scores[i], 2),
            "scenario_rank": int(scenario_rank[i]), "official_rank": int(frame.at[i, "priority_rank"])} for i in order]
    return _clean({
        "effective_weights": {key: round(value, 4) for key, value in w.items()},
        "official_weights": {key: round(value, 4) for key, value in weights().items()},
        "top_k": k,
        "top_k_overlap": len(official_top & scenario_top),
        "top_k_jaccard": _r(len(official_top & scenario_top) / len(official_top | scenario_top), 3) if official_top else None,
        "spearman_vs_official": _r(scenario_scores.rank().corr(official.rank()), 4),
        "zones": zones_out,
        "top_cells": top,
    })


def dashboard_block() -> dict[str, Any]:
    """What the dashboard needs on first load (the full cell table is served separately)."""
    if not available():
        return {"available": False, "note": unavailable_reason()}
    ml_cells = ml_results.ml_cells() or {}
    return {"available": True, "method": method(), "zones": zones(), "top_cells": top_cells(10), "plan": plan_summary(),
            "cluster_labels": ml_cells.get("cluster_labels") or {}}


def merge_into_features(features: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Add each cell's priority and model outputs to the 50 m GeoJSON properties (None when not scored)."""
    if not available():
        return features
    index = {row["cell_id"]: row for row in cells()}
    fields = [c for c in cells()[0].keys() if c not in {"cell_id", "zone_id", "zone_name", "centroid_latitude",
                                                         "centroid_longitude", "cell_area_m2"}] if index else []
    out = []
    for feature in features:
        properties = dict(feature.get("properties") or {})
        row = index.get(str(properties.get("cell_id")))
        for name in fields:
            properties[name] = row.get(name) if row else None
        properties["scored"] = row is not None
        out.append({**feature, "properties": properties})
    return out
