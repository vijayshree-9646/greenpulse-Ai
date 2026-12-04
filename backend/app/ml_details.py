"""Structured, read-only detail of every saved ML module for the Models & Validation page.

Everything is read from backend/data/ml (the saved run). Nothing is trained, re-fitted or
re-scored here; values are only reshaped for charts and tables, and each section says which
file it comes from. Missing outputs give ``{"available": false}`` for that section only.
"""

from __future__ import annotations

import ast
import json
import math
from typing import Any

import pandas as pd

from . import ml_results

_r = ml_results._r  # noqa: SLF001 - shared rounding helper (None for non-finite)
_json = ml_results._json  # noqa: SLF001
_csv = ml_results._csv  # noqa: SLF001
MODEL_NAMES = ml_results.MODEL_NAMES
CLASS_NAMES_6 = ["tree", "grass", "crop", "built + road", "bare", "water"]
_cache: dict[str, Any] = {"key": None, "payload": None}


def _name(key: str) -> str:
    return MODEL_NAMES.get(key, key.replace("_", " "))


def _top(mapping: dict[str, Any] | None, n: int = 12, digits: int = 4) -> list[dict[str, Any]]:
    """Sorted feature-importance rows. Accepts {f: v} or {f: {"mean": v, "std": s}}."""
    rows = []
    for feature, value in (mapping or {}).items():
        if isinstance(value, dict):
            rows.append({"feature": feature, "value": _r(value.get("mean"), digits), "std": _r(value.get("std"), digits)})
        else:
            rows.append({"feature": feature, "value": _r(value, digits)})
    rows = [row for row in rows if row["value"] is not None]
    return sorted(rows, key=lambda row: -abs(row["value"]))[:n]


def _parse_list(text: Any) -> Any:
    if isinstance(text, list):
        return text
    try:
        return ast.literal_eval(str(text))
    except (ValueError, SyntaxError):
        return None


# ---------------------------------------------------------------- sections


def _audit() -> dict[str, Any]:
    audit = _json("audit.json")
    if not audit:
        return {"available": False}
    cells = audit.get("cells") or {}
    s2, landsat = audit.get("sentinel2") or {}, audit.get("landsat") or {}
    return {
        "available": True, "source": "audit.json (M0)",
        "cells_total": cells.get("total"), "cells_included": cells.get("included"),
        "fragments_excluded": cells.get("fragments_below_min_area"), "min_area_m2": cells.get("min_area_m2"),
        "cells_per_zone_included": cells.get("cells_per_zone_included"),
        "sentinel2": {"years": s2.get("years"), "rows": s2.get("rows"), "missing_cell_years": s2.get("missing_cell_years"),
                      "season": s2.get("season"), "campus_mean_ndvi_by_year": s2.get("campus_mean_ndvi_by_year"),
                      "campus_shifts": s2.get("campus_shifts")},
        "landsat": {"years": landsat.get("years"), "rows": landsat.get("rows"),
                    "masked_low_valid_fraction_rows": landsat.get("masked_low_valid_fraction_rows"),
                    "min_valid_fraction": landsat.get("min_valid_fraction"),
                    "campus_mean_ndvi_by_year": landsat.get("campus_mean_ndvi_by_year"),
                    "campus_shifts": landsat.get("campus_shifts")},
        "degenerate_columns": [name for name, info in (audit.get("dynamic_world_columns") or {}).items() if info.get("degenerate")],
        "redundant_feature_pairs": audit.get("redundant_feature_pairs") or [],
    }


def _trends() -> dict[str, Any]:
    trend, monthly = _json("trend_summary.json"), _json("monthly_trend_summary.json")
    if not trend:
        return {"available": False}
    out = {
        "available": True, "source": "trend_summary.json (M1), monthly_trend_summary.json (M1b)",
        "annual": {
            "years": trend.get("years"), "cells": trend.get("cells"), "alpha": trend.get("alpha"),
            "counts": trend.get("sentinel2"), "fdr_decline": trend.get("sentinel2_fdr_significant_decline"),
            "fdr_increase": trend.get("sentinel2_fdr_significant_increase"),
            "endpoint_decline_cells": trend.get("endpoint_decline_cells"), "endpoint_threshold": trend.get("endpoint_threshold"),
            "endpoint_flags_confirmed_by_mk": trend.get("endpoint_flags_confirmed_by_mk"),
            "field_significance": trend.get("field_significance"), "relative_to_campus": trend.get("relative_to_campus"),
            "sensor_agreement": trend.get("sensor_agreement_2018_2025"), "confirmed_by_landsat": trend.get("confirmed_decline_cells"),
            "median_sen_slope_per_year": trend.get("median_sen_slope_per_year"), "by_zone": trend.get("by_zone"),
        },
        "monthly": None,
    }
    if monthly and monthly.get("status") == "done":
        out["monthly"] = {
            "cells": monthly.get("cells"), "months_per_cell_median": monthly.get("months_per_cell_median"),
            "counts": monthly.get("trend_counts"), "fdr_decline": monthly.get("fdr_significant_decline"),
            "fdr_increase": monthly.get("fdr_significant_increase"), "robustness": monthly.get("robustness"),
            "climatology": monthly.get("campus_monthly_climatology"), "anomaly_2024": monthly.get("anomaly_2024_by_month"),
        }
    return out


def _forecast() -> dict[str, Any]:
    forecast = _json("forecast_summary.json")
    if not forecast:
        return {"available": False}
    targets = {}
    for target in ("absolute", "relative"):
        res = forecast.get(target) or {}
        if not res:
            continue
        models = []
        for key, model in (res.get("models") or {}).items():
            test, vs = model.get("test_2025") or {}, model.get("vs_persistence") or {}
            models.append({"key": key, "name": _name(key), "validation_2024_mae": _r(model.get("validation_2024_mae"), 4),
                           "test_mae": _r(test.get("mae"), 4), "test_rmse": _r(test.get("rmse"), 4), "test_r2": _r(test.get("r2"), 3),
                           "test_bias": _r(test.get("bias"), 4), "mae_difference_vs_persistence": _r(vs.get("mae_difference"), 4),
                           "ci95": [_r(x, 4) for x in vs.get("ci95", [])], "beats_persistence_95": vs.get("a_better_with_95pct_confidence"),
                           "worse_than_persistence_95": vs.get("b_better_with_95pct_confidence"), "params": model.get("chosen_params")})
        baselines = [{"key": key, "name": {"persistence": "Persistence (same as last year)", "historical_mean": "Historical mean"}.get(key, key),
                      "validation_2024_mae": _r((b.get("validation_2024") or {}).get("mae"), 4),
                      "test_mae": _r((b.get("test_2025") or {}).get("mae"), 4),
                      "test_rmse": _r((b.get("test_2025") or {}).get("rmse"), 4),
                      "test_r2": _r((b.get("test_2025") or {}).get("r2"), 3)}
                     for key, b in (res.get("baselines") or {}).items()]
        explanation = res.get("best_model_explanation") or {}
        spatial = res.get("spatial_holdout") or {}
        resel = res.get("spatial_holdout_reselected") or {}
        resel_ci = resel.get("vs_persistence_block_bootstrap") or {}
        targets[target] = {
            "best_model": res.get("best_model_by_validation"), "best_model_name": _name(res.get("best_model_by_validation") or ""),
            "skill_vs_persistence": _r(res.get("best_model_skill_vs_persistence"), 4), "gate_passed": res.get("gate_passed"),
            "rows": res.get("rows"), "models": models, "baselines": baselines,
            "spatial_holdout": {"model": spatial.get("model"), "block_size_m": spatial.get("block_size_m"), "folds": spatial.get("folds"),
                                "model_mae": _r(spatial.get("model_mae_mean"), 4), "persistence_mae": _r(spatial.get("persistence_mae_mean"), 4)},
            "spatial_holdout_reselected": ({
                "selection": resel.get("selection"), "block_size_m": resel.get("block_size_m"), "folds": resel.get("folds"),
                "chosen_per_fold": [_name(c.get("model") or "") for c in resel.get("chosen_per_fold") or []],
                "model_mae": _r(resel.get("model_mae"), 4), "persistence_mae": _r(resel.get("persistence_mae"), 4),
                "mae_difference": _r(resel_ci.get("mae_difference"), 4), "ci95": [_r(x, 4) for x in resel_ci.get("ci95", [])],
                "blocks": resel_ci.get("blocks"), "better_than_persistence_95": resel_ci.get("a_better_with_95pct_confidence"),
                "worse_than_persistence_95": resel_ci.get("b_better_with_95pct_confidence")} if resel else None),
            "permutation_importance": _top(explanation.get("permutation_importance_mae")),
            "shap_mean_abs": _top(explanation.get("shap_mean_abs")),
            "shap_figure": explanation.get("shap_figure"),
        }
    predictions = _csv("forecast_predictions_2025.csv")
    points = []
    best_abs = (forecast.get("absolute") or {}).get("best_model_by_validation")
    if predictions is not None and best_abs in (predictions.columns if predictions is not None else []):
        subset = predictions[predictions.get("target") == "absolute"] if "target" in predictions else predictions
        for row in subset.to_dict(orient="records"):
            actual, predicted, persistence = _r(row.get("actual"), 4), _r(row.get(best_abs), 4), _r(row.get("persistence"), 4)
            if actual is not None and predicted is not None:
                points.append({"cell_id": row.get("cell_id"), "actual": actual, "predicted": predicted, "persistence": persistence})
    protocol = forecast.get("protocol") or {}
    return {"available": True, "source": "forecast_summary.json, forecast_predictions_2025.csv (M4)",
            "protocol": protocol, "targets": targets,
            "predictions_2025": {"model": best_abs, "model_name": _name(best_abs or ""), "target": "absolute", "points": points},
            "note": ("2025 is a held-out test year evaluated once after model selection on 2024. These are hindcasts of an "
                     "observed season, not forecasts of 2026.")}


def _clusters() -> dict[str, Any]:
    summary = _json("cluster_summary.json")
    if not summary:
        return {"available": False}
    selection, profiles, cells = _csv("cluster_selection.csv"), _csv("cluster_profiles.csv"), _csv("cell_clusters.csv")
    return {
        "available": True, "source": "cluster_summary.json, cluster_selection.csv, cluster_profiles.csv, cell_clusters.csv (M2)",
        "selected_k": summary.get("selected_k"), "selection_rule": summary.get("selection_rule"),
        "features_used": summary.get("features_used"), "features_dropped": summary.get("features_dropped"),
        "selected_metrics": summary.get("selected_metrics"), "kmeans_vs_gmm_ari": summary.get("kmeans_vs_gmm_ari"),
        "clusters_vs_admin_zones_ari": summary.get("clusters_vs_admin_zones_ari"),
        "pca_explained_variance": summary.get("pca_explained_variance"), "note": summary.get("note"),
        "selection": [{key: (_r(v, 4) if isinstance(v, float) else v) for key, v in row.items()}
                      for row in (selection.to_dict(orient="records") if selection is not None else [])],
        "profiles": [{key: (_r(v, 4) if isinstance(v, float) else v) for key, v in row.items()}
                     for row in (profiles.to_dict(orient="records") if profiles is not None else [])],
        "pca_points": ([{"cell_id": r["cell_id"], "cluster": int(r["cluster"]), "pc1": _r(r["pc1"], 3), "pc2": _r(r["pc2"], 3)}
                        for r in cells.to_dict(orient="records")] if cells is not None and {"pc1", "pc2", "cluster"} <= set(cells.columns) else []),
    }


def _anomalies() -> dict[str, Any]:
    summary, cells = _json("anomaly_summary.json"), _csv("cell_anomalies.csv")
    if not summary:
        return {"available": False}
    shortlist = []
    if cells is not None:
        size = int(summary.get("shortlist_size") or 20)
        for row in cells.sort_values("anomaly_rank").head(size).to_dict(orient="records"):
            shortlist.append({"cell_id": row["cell_id"], "zone_id": row.get("zone_id"), "rank": int(row["anomaly_rank"]),
                              "score": _r(row.get("anomaly_score"), 4), "flagged": bool(row.get("is_anomaly")), "drivers": row.get("drivers")})
    return {"available": True, "source": "anomaly_summary.json, cell_anomalies.csv (M3)", **summary, "shortlist": shortlist}


def _landcover() -> dict[str, Any]:
    lc = _json("landcover_summary.json")
    if not lc or lc.get("status") != "done":
        return {"available": False, "status": (lc or {}).get("status", "not run")}
    class_order = lc.get("class_order") or []
    local = []
    for key, model in (lc.get("models") or {}).items():
        local.append({"key": key, "name": "Logistic regression (baseline)" if key == "logistic_regression_baseline" else _name(key),
                      "family": "baseline" if key == "logistic_regression_baseline" else "model", "where": "Python (scikit-learn)",
                      "accuracy_7": _r(model.get("test_overall_accuracy"), 4), "accuracy_6": _r(model.get("test_overall_accuracy_merged6"), 4),
                      "kappa_7": _r(model.get("test_kappa"), 4), "kappa_6": _r(model.get("test_kappa_merged6"), 4),
                      "macro_f1_7": _r(model.get("test_macro_f1"), 4),
                      "cv_accuracy_mean": _r(model.get("spatial_block_cv_accuracy_mean"), 4),
                      "cv_accuracy_std": _r(model.get("spatial_block_cv_accuracy_std"), 4),
                      "f1_per_class": {k: _r(v, 4) for k, v in (model.get("test_f1_per_class") or {}).items()},
                      "confusion_matrix": model.get("confusion_matrix"), "selected": key == lc.get("best_model")})
    external = []
    for row in lc.get("earth_engine_metrics") or []:
        name = str(row.get("model") or "")
        merged = name.endswith("merged6")
        matrix = _parse_list(row.get("confusion_matrix"))
        family = "external product" if name.startswith(("DynamicWorld", "ESA_WorldCover")) else "Earth Engine model"
        pretty = (name.replace("_merged6", "").replace("_7class", "").replace("GradientTreeBoost", "Gradient tree boost")
                  .replace("RandomForest", "Random forest").replace("DynamicWorld", "Dynamic World").replace("ESA_WorldCover", "ESA WorldCover"))
        f1 = _parse_list(row.get("f1_per_class")) or []
        labels = CLASS_NAMES_6 if merged else class_order
        external.append({"key": name, "name": pretty, "family": family, "where": "Google Earth Engine", "classes": 6 if merged else 7,
                         "accuracy": _r(row.get("overall_accuracy"), 4), "kappa": _r(row.get("kappa"), 4),
                         # The export labels every matrix with the 7-class order; merged6 matrices are tree, grass, crop, built+road, bare, water.
                         "class_order": labels, "confusion_matrix": matrix,
                         "f1_per_class": dict(zip(labels, (_r(v, 4) for v in f1))) if len(f1) == len(labels) else {}})
    best = lc.get("best_model")
    return {
        "available": True, "source": "landcover_summary.json (M5) incl. Earth Engine metrics on the same test split",
        "samples": lc.get("samples"), "train": lc.get("train"), "test": lc.get("test"),
        "samples_per_class": lc.get("samples_per_class"), "class_order": class_order, "feature_count": len(lc.get("features") or []),
        "best_model": best, "best_model_name": _name(best or ""),
        # Written from the run's own model_selection record, so the caveat always matches the run being served.
        "selection_note": ml_results.landcover_selection_note(lc),
        "selection_on_test": ml_results.landcover_selected_on_test(lc),
        "merge_note": "6-class scores merge road into built, the scheme Dynamic World and ESA WorldCover can be compared on.",
        "local_models": local, "earth_engine": external,
        "permutation_importance": _top(lc.get("best_model_permutation_importance"), 12),
        "shap_mean_abs": _top(lc.get("shap_mean_abs"), 12),
        "campus_cells": lc.get("campus_cells"),
    }


def _heat() -> dict[str, Any]:
    heat = _json("heat_summary.json")
    if not heat or heat.get("status") != "done":
        return {"available": False}
    city, campus = heat.get("city") or {}, heat.get("campus_cells") or {}
    cv = city.get("cv_spatial_block_5fold") or {}
    names = {"mean_baseline": "Mean temperature (baseline)", "ndvi_only_linear": "NDVI-only linear (baseline)"}
    explanation = city.get("best_model_explanation") or {}
    panel = campus.get("panel_fixed_effects") or {}
    return {
        "available": True, "source": "heat_summary.json, cells_heat.csv (M6)",
        "city": {
            "points": city.get("points"), "spatial_blocks": city.get("spatial_blocks"), "features": city.get("features"),
            "best_model": city.get("best_model"), "best_model_name": _name(city.get("best_model") or ""),
            "cv": [{"key": key, "name": names.get(key, _name(key)), "family": "baseline" if key in names else "model",
                    "mae": _r(m.get("mae"), 3), "rmse": _r(m.get("rmse"), 3), "r2": _r(m.get("r2"), 3)} for key, m in cv.items()],
            "ndvi_lst_r": _r(city.get("ndvi_lst_pearson_r"), 3),
            "regression": city.get("regression"), "simple_regression": city.get("simple_regression_ndvi_only"),
            "model_based_change_c_per_0_1_ndvi": _r(city.get("model_based_cooling_c_per_0_1_ndvi"), 3),
            "ndvi_ndbi_r": _r(city.get("ndvi_ndbi_correlation"), 3),
            "shap_mean_abs": _top(explanation.get("shap_mean_abs")), "permutation_importance": _top(explanation.get("permutation_importance_mae")),
            "caveat": city.get("caveat"),
        },
        "campus": {
            "cells": campus.get("cells"), "years": campus.get("years"),
            "mean_lst_by_year": campus.get("campus_mean_lst_by_year"),
            "lst_sen_slope_c_per_year": _r(campus.get("campus_lst_sen_slope_c_per_year"), 3),
            "cross_section_r": _r(campus.get("cross_section_ndvi_lst_r"), 3),
            "panel_change_c_per_0_1_ndvi": _r(panel.get("lst_change_c_per_0_1_ndvi"), 3),
            "panel_ci95": [_r(x, 3) for x in panel.get("ci95_cell_bootstrap", [])], "panel_note": panel.get("note"),
            "zone_mean_lst": campus.get("zone_mean_lst"), "caveat": campus.get("caveat"),
        },
        "interpretation": ("All heat figures are Landsat land surface temperature (LST), not air temperature. Negative values "
                           "mean greener cells are associated with cooler surfaces; this is an association from observational "
                           "data, not proof that planting causes cooling."),
    }


def _decision() -> dict[str, Any]:
    decision = _json("decision_summary.json")
    if not decision or decision.get("status") != "done":
        return {"available": False}
    planting = decision.get("planting") or {}
    curve = _csv("planting_budget_curve.csv")
    return {
        "available": True, "source": "decision_summary.json, planting_budget_curve.csv (M8)",
        "cells_scored": decision.get("cells_scored"), "criteria": decision.get("criteria_used"),
        "ahp": decision.get("ahp"), "robustness": decision.get("robustness"), "zones": decision.get("zones"),
        "planting": {key: planting.get(key) for key in (
            "tree_budget", "assumptions", "capacity_rule", "cells_with_capacity_for_a_site", "cooling_coefficient_c_per_ndvi_unit",
            "cooling_coefficient_ci95", "cooling_coefficient_source", "solver", "solver_status", "optimised_plan",
            "optimised_without_zone_cap", "price_of_zone_fairness_pct", "greedy_highest_priority_first",
            "greedy_best_benefit_per_tree_first", "random_sites_mean", "milp_gain_over_greedy_priority_pct",
            "milp_gain_over_random_pct", "trees_by_zone", "caveat")},
        "curve": [{k: (_r(v, 5) if isinstance(v, float) else v) for k, v in row.items()}
                  for row in (curve.to_dict(orient="records") if curve is not None else [])],
    }


def ml_details() -> dict[str, Any]:
    key = ml_results._key()  # noqa: SLF001 - same file-mtime cache key as the summary
    if _cache["key"] == key and _cache["payload"] is not None:
        return _cache["payload"]
    if not ml_results.available():
        payload = {"available": False, "note": "ML results not found. Run `python -m ml run` in the backend folder."}
    else:
        meta = _json("run_metadata.json") or {}
        payload = ml_results._clean({  # noqa: SLF001
            "available": True,
            "run": {"run_at_utc": meta.get("run_at_utc"), "seed": meta.get("seed"), "versions": meta.get("versions"),
                    "modules": meta.get("modules"), "settings": meta.get("settings")},
            "audit": _audit(), "trends": _trends(), "clusters": _clusters(), "anomalies": _anomalies(),
            "forecast": _forecast(), "landcover": _landcover(), "heat": _heat(), "decision": _decision(),
        })
        json.dumps(payload, allow_nan=False)  # fail loudly here rather than send invalid JSON
    _cache.update(key=key, payload=payload)
    return payload


def finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


__all__ = ["ml_details", "finite", "pd"]
