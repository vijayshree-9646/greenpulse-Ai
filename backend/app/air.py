"""Read-only access to the Part B air-quality results (backend/ml/air_models.py).

`python -m ml.air_models` writes air_summary.json, the Oct-Nov 2026 holdout series, the historical next-day
warning probabilities and the burning-season table to backend/data/ml. This module only reads those files
and the assembled dataset (cached by file time), checks them (app/air_integrity.py) and shapes them for the
API, the Air Quality page, the Planting Optimizer, the Copilot and the MCP server. It never trains a model.
PM2.5 is regional context: it is not a priority criterion.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from ml import air_benefit

from . import config, ml_results

SUMMARY = "air_summary.json"
SEASON = "air_pm25_holdout_2026.csv"
WARNING = "air_warning_holdout_2026.csv"
BURN = "air_burn_season_by_year.csv"
AIR_RAW = config.RAW_DATA_DIR / "air"
DATASET_SUMMARY = AIR_RAW / "air_dataset_summary.json"
UNHEALTHY_DEFAULT = 60.0
HOLDOUT_START = "2026-10-01"
EXCLUDED_MONITORS = ("Lahore",)
BURN_MONTHS = (10, 11)

NOT_RUN = {"status": "not_run", "note": "Air-quality results not found. Run `python -m ml.air_models` in the backend folder."}
DISCLAIMER = ("Daily PM2.5 at reference monitors in Punjab, explained with models trained offline. Fire shares are model "
              "sensitivities, not measured source apportionment. PM2.5 is regional context and does not change the campus priority.")

LIMITS = [
    "The fire share is a model sensitivity (the same days predicted with the fire features removed), not measured source "
    "apportionment. Fire features add little day-to-day accuracy over weather and season, and 'no fires at all' lies outside "
    "the conditions seen on most burning-season days.",
    "Monitors measure regional air. The data cannot show PM2.5 differences inside the campus, and no 50 m PM2.5 map exists.",
    "The next-day warning is a historical evaluation: it was tested with observed next-day weather (reanalysis), which a live "
    "warning would not have. Live forecast skill has not been tested.",
    "Leave-one-year-out trains on later years as well as earlier ones, so it checks the relationship, not real-time forecasting.",
    "Only nine burning seasons (2018-2026), so trend tests have little statistical power; a non-significant trend is not "
    "evidence of no effect. The year-by-year table is the main evidence.",
    "MODIS sees fires only at overpass times and misses small or cloud-covered fires, so fire counts are an index of burning "
    "activity; a day with no detection may be a missed overpass.",
    "CAMS (global model) is available only from August 2022, so CAMS comparisons use fewer days.",
    "Tree removal (B3) is a conditional estimate from assumed deposition rates; it is not a measured or guaranteed change in "
    "ambient PM2.5 or health risk.",
]

_cache: dict[str, Any] = {"key": None, "data": {}}


B3_WITHHELD = {"status": "unavailable", "reason": "b3_from_another_decision_run",
               "note": ("The saved air-quality run was built against a different decision run, so its tree estimate is withheld "
                        "until Part B is re-run on the active planting plans. The other air-quality results are unaffected.")}


def _path(name: str) -> Path:
    return ml_results.ML_DIR / name


def _key() -> tuple:
    out = []
    for path in [_path(n) for n in (SUMMARY, SEASON, WARNING, BURN, "decision_summary.json", "planting_budget_curve.csv")] + \
            [AIR_RAW / "air_dataset.csv", AIR_RAW / "stations.csv"]:
        out.append((str(path), path.stat().st_mtime_ns if path.exists() else None))
    return tuple(out)


def _cached(name: str, build):
    key = _key()
    if _cache["key"] != key:
        _cache.update(key=key, data={})
    if name not in _cache["data"]:
        _cache["data"][name] = build()
    return _cache["data"][name]


def _clean(value: Any) -> Any:
    return ml_results._clean(value)  # noqa: SLF001



def _units(text: Any) -> Any:
    """Run artifacts write "ug/m3" (ASCII); pages, Copilot and MCP all show µg/m³. The saved file is not changed."""
    return text.replace("ug/m3", "µg/m³") if isinstance(text, str) else text


def _r(value: Any, digits: int = 1) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, digits) if math.isfinite(number) else None


def _summary_json() -> dict[str, Any] | None:
    path = _path(SUMMARY)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) and data.get("status") == "done" else None


def _csv(name: str) -> pd.DataFrame | None:
    path = _path(name)
    if not path.exists():
        return None
    try:
        return pd.read_csv(path)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError):
        return None


def _raw_csv(path: Path) -> pd.DataFrame | None:
    if not path.exists():
        return None
    try:
        return pd.read_csv(path)
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError):
        return None


def integrity() -> dict[str, Any]:
    from . import air_integrity

    return air_integrity.report()


def available() -> bool:
    """Saved results exist and pass the Part B integrity checks (Part A is unaffected either way)."""
    return _summary_json() is not None and integrity().get("servable", False)


def _unavailable() -> dict[str, Any]:
    if _summary_json() is None:
        return dict(NOT_RUN)
    report = integrity()
    return {"status": "integrity_error", "note": "The saved air-quality results failed their integrity checks and are not shown.",
            "errors": report.get("errors", [])}


def short_station(name: str) -> str:
    """'Model Town, Patiala - PPCB' -> 'Patiala'."""
    head = str(name).split(" - ")[0]
    return head.split(",")[-1].strip() or str(name)


def _dataset_meta() -> dict[str, Any]:
    try:
        return json.loads(DATASET_SUMMARY.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _generated() -> str | None:
    s = _summary_json() or {}
    run = s.get("run") or {}
    if run.get("run_at_utc"):
        return run["run_at_utc"]
    path = _path(SUMMARY)
    if not path.exists():
        return None
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()


def _metric(block: dict[str, Any] | None, *keys: str) -> Any:
    value: Any = block or {}
    for key in keys:
        value = (value or {}).get(key) if isinstance(value, dict) else None
    return value


def _label_date(value: Any) -> str:
    try:
        d = date.fromisoformat(str(value)[:10])
    except ValueError:
        return str(value)
    return f"{d.day} {d.strftime('%b %Y')}"


def _next_day(value: Any) -> str:
    return (date.fromisoformat(str(value)[:10]) + timedelta(days=1)).isoformat()


# ------------------------------------------------------------------ dataset and network (descriptive, no modelling)
def _modelling_rows() -> tuple[pd.DataFrame | None, dict[str, Any]]:
    """The assembled dataset and the rows the models use, with the same rules as ml/air_models.prepare."""
    def build():
        raw = _raw_csv(AIR_RAW / "air_dataset.csv")
        if raw is None or "pm25" not in raw:
            return None, {}
        excluded = raw["station"].astype(str).str.contains("|".join(EXCLUDED_MONITORS))
        invalid = raw["pm25"].isna() | (raw["pm25"] <= 0) | (raw["pm25"] >= 1000)
        no_weather = raw["temp_c"].isna() if "temp_c" in raw else pd.Series(False, index=raw.index)
        used = raw[~excluded & ~invalid & ~no_weather].copy()
        audit = {
            "assembled": {"station_days": int(len(raw)), "monitors": int(raw["location_id"].nunique()),
                          "dates": [str(raw["date"].min()), str(raw["date"].max())],
                          "by_source": {k: int(v) for k, v in raw["pm_source"].value_counts().items()} if "pm_source" in raw else {}},
            "modelling": {"station_days": int(len(used)), "monitors": int(used["location_id"].nunique()),
                          "dates": [str(used["date"].min()), str(used["date"].max())],
                          "by_source": {k: int(v) for k, v in used["pm_source"].value_counts().items()} if "pm_source" in used else {}},
            "dropped": {"excluded_monitors": {str(k): int(v) for k, v in raw.loc[excluded, "station"].value_counts().items()},
                        "invalid_pm25": int((invalid & ~excluded).sum()),
                        "without_weather": int((no_weather & ~excluded & ~invalid).sum()),
                        "without_weather_dates": sorted(raw.loc[no_weather & ~excluded, "date"].astype(str).unique().tolist())},
            "rules": ["Lahore excluded (outside the Indian Punjab / Haryana context)",
                      "days without ERA5 weather dropped (the archive trails real time by about five days)",
                      "PM2.5 must be above 0 and below 1,000 µg/m³; a day needs at least 18 valid hours"],
        }
        return used, audit
    return _cached("modelling_rows", build)


def network() -> dict[str, Any]:
    """Verified monitors (station metadata) with their coverage in the modelling data."""
    def build():
        used, audit = _modelling_rows()
        meta = _raw_csv(AIR_RAW / "stations.csv")
        if used is None or meta is None:
            return {"status": "not_available", "monitors": []}
        meta = meta.drop_duplicates("location_id").set_index("location_id")
        holdout = used[used["date"] >= HOLDOUT_START]
        rows = []
        for loc, g in used.groupby("location_id"):
            m = meta.loc[loc] if loc in meta.index else None
            rows.append({
                "location_id": int(loc), "name": str(g["station"].iloc[0]), "short_name": short_station(g["station"].iloc[0]),
                "lat": _r(m["lat"], 5) if m is not None else None, "lon": _r(m["lon"], 5) if m is not None else None,
                "owner": str(m["owner"]) if m is not None and pd.notna(m.get("owner")) else None,
                "source": str(g["pm_source"].mode().iloc[0]) if "pm_source" in g else None,
                "station_days": int(len(g)), "first_date": str(g["date"].min()), "last_date": str(g["date"].max()),
                "oct_nov_days": int(g["month"].isin(BURN_MONTHS).sum()) if "month" in g else None,
                "in_2026_holdout": bool(loc in set(holdout["location_id"])),
            })
        rows.sort(key=lambda r: (-r["station_days"], r["name"]))
        return {"status": "done", "monitors": rows, "audit": audit,
                "note": ("Reference monitors (CPCB CAAQMS files for four Punjab monitors; OpenAQ for the others). They measure "
                         "regional air: none is on campus, and their values are not campus measurements.")}
    return _clean(_cached("network", build))


# ------------------------------------------------------------------ section builders
MODEL_LABELS = {
    "gradient_boosting": "Gradient boosting (fires, weather, season)",
    "gradient_boosting_without_fires": "Gradient boosting without fire features",
    "linear_ridge": "Linear model (ridge)",
    "station_month_climatology": "Station-month average",
    "cams_global_model": "CAMS global model",
}


def _train_period(s: dict[str, Any]) -> list[str] | None:
    data = (s.get("b1_drivers") or {}).get("data") or {}
    if data.get("train_period_for_holdout"):
        return data["train_period_for_holdout"]
    used, _ = _modelling_rows()
    if used is None:
        return None
    train = used[used["date"] < HOLDOUT_START]
    return [str(train["date"].min()), str(train["date"].max())] if len(train) else None


def _drivers(s: dict[str, Any]) -> dict[str, Any]:
    b1 = s.get("b1_drivers") or {}
    loyo, hold = b1.get("leave_one_year_out") or {}, b1.get("holdout_2026") or {}
    same = b1.get("leave_one_year_out_vs_cams_same_days") or {}
    fire = b1.get("fire_contribution_oct_nov") or {}
    baselines = [{
        "key": key, "label": label,
        "mae_all": _r(_metric(loyo, key, "all", "mae")), "r2_all": _r(_metric(loyo, key, "all", "r2"), 2),
        "days_all": _metric(loyo, key, "all", "n"),
        "mae_oct_nov": _r(_metric(loyo, key, "burn_season", "mae")), "r2_oct_nov": _r(_metric(loyo, key, "burn_season", "r2"), 2),
        "days_oct_nov": _metric(loyo, key, "burn_season", "n"),
        "mae_oct_nov_same_days_as_cams": _r(_metric(same, key, "mae")), "days_same_as_cams": _metric(same, key, "n"),
        "mae_2026_holdout": _r(_metric(hold, key, "all", "mae")), "r2_2026_holdout": _r(_metric(hold, key, "all", "r2"), 2),
        "days_2026_holdout": _metric(hold, key, "all", "n"),
        # kept for older clients; same value as mae_2026_holdout
        "mae_2026_unseen": _r(_metric(hold, key, "all", "mae")), "r2_2026_unseen": _r(_metric(hold, key, "all", "r2"), 2),
    } for key, label in MODEL_LABELS.items()]
    shap_raw = b1.get("shap_groups_burn_season") or {}
    shap = {k: _r(v, 3) for k, v in shap_raw.items() if not str(k).startswith("_") and k != "note"}
    loso = b1.get("leave_stations_out_5fold") or {}
    loso_rows = {k: v for k, v in loso.items() if isinstance(v, dict)}
    loso_issue = None if "monthly_climatology_note" in loso else (
        "In this run the leave-stations-out climatology baseline was computed from every monitor, including the held-out "
        "ones, so it is slightly optimistic. Runs from 4 Dec 2026 onward fit it on the training monitors only.")
    holdout_contrib = _csv(SEASON)
    negative_share = None
    if holdout_contrib is not None and "fire_contribution" in holdout_contrib:
        negative_share = _r(float((holdout_contrib["fire_contribution"] < 0).mean()), 3)
    used, _ = _modelling_rows()
    support = None
    if used is not None:
        fire_cols = [c for c in ("fires_50km", "fires_100km", "fires_200km", "fires_upwind_200km", "fires_upwind_weighted",
                                 "fires_50km_prev", "fires_100km_prev", "fires_200km_prev", "fires_upwind_prev") if c in used]
        burn = used[used["month"].isin(BURN_MONTHS)]
        if len(burn) and fire_cols:
            support = _r(float((burn[fire_cols].fillna(0).sum(axis=1) == 0).mean()), 3)
    return {
        "data": b1.get("data") or {},
        "train_period_for_holdout": _train_period(s),
        "baselines": baselines,
        "years_model_beats_average": b1.get("years_where_model_beats_climatology"),
        "by_year": b1.get("leave_one_year_out_burn_season_by_year") or [],
        "leave_stations_out": loso_rows,
        "leave_stations_out_issue": loso_issue,
        "forward_chaining": b1.get("forward_chaining"),
        "fire_contribution": {
            "share_of_oct_nov_pm25": _r(fire.get("share_of_predicted_pm25"), 3),
            "ugm3_all_stations": _r(fire.get("mean_ugm3_all_stations")),
            "ugm3_patiala": _r(fire.get("mean_ugm3_patiala")),
            "ugm3_smoky_days": _r(fire.get("mean_ugm3_on_smoky_days")),
            "smoky_day_definition": fire.get("smoky_day_definition"),
            "method": fire.get("method"),
            "burn_days": fire.get("burn_days"),
            "support_days_with_all_fire_features_zero": support,
            "negative_contribution_day_share_2026_holdout": negative_share,
            "diagnostics": fire.get("diagnostics"),
            "interpretation": ("A model sensitivity: how much lower the model's PM2.5 is on the same days when its fire inputs are "
                               "set to zero. It is not measured source apportionment; fires correlate with season and weather, and "
                               "a day with no fires at all is rare in October-November, so the zero-fire scenario extrapolates."),
        },
        "fire_contribution_2026": b1.get("fire_contribution_oct_nov_2026_holdout") or {},
        "by_month_2026": b1.get("by_month_2026_holdout") or [],
        "shap_groups_oct_nov": shap,
        "shap_definition": shap_raw.get("_definition") or (
            "Share of mean |SHAP| (log PM2.5 units) per feature group on Oct-Nov days, model fitted on all years: what the "
            "model relies on, not how much PM2.5 each source emits."),
        "validation": ("Leave one whole year out (each year predicted by a model trained on all other years, including later "
                       "ones); holdout Oct-Nov 2026 at the four CPCB monitors (model trained on every day before 1 Oct 2026); "
                       "leave stations out (5 folds by monitor)."),
        "leave_one_year_out_note": b1.get("leave_one_year_out_note") or (
            "Each year is predicted by a model trained on all other years, including later ones: a cross-validation of the "
            "relationship, not a historical forecasting simulation."),
    }


def _trend(s: dict[str, Any]) -> dict[str, Any]:
    b4 = s.get("b4_fire_trend") or {}
    trends = b4.get("trends_2018_2026") or {}
    change = b4.get("change_2018_19_to_2025_26_pct") or {}
    return {
        "stations": [short_station(x) for x in b4.get("stations", [])],
        "yearly": b4.get("yearly") or [],
        "trends": trends,
        "change_pct": {k: _r(v) for k, v in change.items()},
        "spearman_fires_vs_fire_contribution": b4.get("spearman_fires_vs_fire_contribution"),
        "spearman_fires_vs_observed_pm25": b4.get("spearman_fires_vs_observed_pm25"),
        "fixed_window": b4.get("fixed_window"),
        "labels": b4.get("labels") or {
            "fires_200km": "mean per station-day of detections within 200 km of that monitor (monitors share fires; not a regional total)",
            "non_fire_pm25": "observed PM2.5 minus the modelled fire contribution (other sources, weather and model error)",
        },
        "finding": "Fewer crop fires have not meant cleaner October-November air.",
        "finding_detail": ("Fire detections near the monitors fell, and so did the modelled fire contribution, but observed "
                           "Oct-Nov PM2.5 shows no trend. That does not prove fires stopped mattering: nine seasons give little "
                           "statistical power, and weather and other sources vary from year to year."),
        "note": b4.get("note"),
    }


def _skill_row(block: dict[str, Any], key: str, label: str) -> dict[str, Any]:
    m = block.get(key) or {}
    far = m.get("false_alarm_ratio")
    precision = m.get("precision", (1 - far) if isinstance(far, (int, float)) else None)
    return {"key": key, "label": label, "precision": _r(precision, 3), "recall": _r(m.get("hit_rate"), 3),
            "hit_rate": _r(m.get("hit_rate"), 3), "false_alarm_ratio": _r(far, 3), "f1": _r(m.get("f1"), 3),
            "auc": _r(m.get("auc"), 3), "brier": _r(m.get("brier"), 4), "accuracy": _r(m.get("accuracy"), 3),
            "prevalence": _r(m.get("prevalence"), 3), "days": m.get("n"), "probabilistic": "auc" in m or "brier" in m,
            "calibration": m.get("calibration")}


WARNING_METHODS = [("gradient_boosting", "Gradient boosting"), ("logistic_regression", "Logistic regression"),
                   ("persistence_today_over_60", "Same as today"), ("monthly_climatology", "Monthly climatology"),
                   ("cams_next_day_over_60", "CAMS next day")]


def _warning_skill(s: dict[str, Any]) -> dict[str, Any]:
    b2 = s.get("b2_warning") or {}
    loyo, hold = b2.get("leave_one_year_out") or {}, b2.get("holdout_2026") or {}
    rows_hold = [_skill_row(hold, k, label) for k, label in WARNING_METHODS if k in hold]
    best_f1 = max((r for r in rows_hold if r["f1"] is not None), key=lambda r: r["f1"], default=None)
    selection = b2.get("model_selection")
    return {
        "threshold_ugm3": b2.get("threshold_ugm3", UNHEALTHY_DEFAULT),
        "event_definition": _units(b2.get("event_definition")) or (
            f"Daily mean PM2.5 above {b2.get('threshold_ugm3', UNHEALTHY_DEFAULT):.0f} µg/m³ on the target day (India's 24-hour "
            "standard; a threshold exceedance, not a full AQI category)."),
        "prevalence_all": _r(b2.get("unhealthy_share_all"), 3), "prevalence_holdout": _r(b2.get("unhealthy_share_holdout"), 3),
        "pairs_total": b2.get("pairs_total"), "pairs_holdout": b2.get("pairs_holdout"),
        "all_years": [_skill_row(loyo, k, label) for k, label in WARNING_METHODS if k in loyo],
        "oct_nov_2026": rows_hold,
        "highest_f1_holdout": best_f1["label"] if best_f1 else None,
        "selection": selection or {"note": ("This run reports both models without a documented training-only choice. On the "
                                            "holdout, logistic regression has the highest F1, persistence comes next and "
                                            "gradient boosting has the lowest Brier score: no model is clearly superior.")},
        "split_rule": b2.get("split_rule") or ("by issue date (in this run a training pair issued on 30 Sep 2026 predicts "
                                                "1 Oct 2026, inside the holdout period; runs from 4 Dec 2026 onward split by target date)"),
        "note": ("Historical evaluation with observed next-day weather (reanalysis); a live warning would use weather forecasts. "
                 "Live forecast skill has not been tested."),
    }


def _trees(s: dict[str, Any]) -> dict[str, Any]:
    b3 = s.get("b3_trees") or {}
    campus = b3.get("removal_kg_per_year_campus_trees") or {}
    plan = b3.get("removal_kg_per_year_planting_plan") or {}
    return {
        "campus_canopy_ha": _r(b3.get("campus_tree_canopy_ha")),
        "campus_canopy_m2": _r(b3.get("campus_tree_canopy_m2"), 0),
        "patiala_mean_pm25": _r(b3.get("patiala_annual_mean_pm25_ugm3")),
        "patiala_years": b3.get("patiala_years"),
        "campus_kg_per_year": {k: _r(v) for k, v in campus.items()},
        "plan_new_canopy_m2": _r(b3.get("plan_new_canopy_m2"), 0),
        "plan_kg_per_year": {k: _r(v) for k, v in plan.items()},
        "assumptions": b3.get("assumptions") or {},
        "interpretation": ("Conditional estimates of PM2.5 deposited on leaves under the stated assumptions, not measurements. "
                           "They do not translate into a stated change in ambient PM2.5 or health risk; greening is mainly a "
                           "cooling measure with a small air-quality co-benefit."),
    }


def _sources(s: dict[str, Any]) -> list[dict[str, Any]]:
    _, audit = _modelling_rows()
    by_source = (audit.get("modelling") or {}).get("by_source") or ((s.get("b1_drivers") or {}).get("data") or {}).get("rows_by_source") or {}
    dates = (audit.get("modelling") or {}).get("dates") or []
    meta = _dataset_meta()
    span = f"{dates[0]} to {dates[1]}" if len(dates) == 2 else None
    return [
        {"name": "CPCB CAAQMS", "kind": "reference monitor (measured)",
         "detail": "Continuous monitors at Patiala, Ludhiana, Khanna and Mandi Gobindgarh, quality-checked hourly data",
         "station_days": by_source.get("cpcb"), "period": span},
        {"name": "OpenAQ", "kind": "reference monitor (measured)",
         "detail": "Other reference monitors in Punjab, Haryana, Chandigarh and Himachal", "station_days": by_source.get("openaq"),
         "period": span},
        {"name": "NASA FIRMS (MODIS)", "kind": "satellite fire detections",
         "detail": "Active-fire detections, counted within 50/100/200 km and upwind of each monitor",
         "detections": meta.get("fires_total_in_region"), "period": span},
        {"name": "ERA5 reanalysis", "kind": "modelled weather (reanalysis)",
         "detail": "Daily weather incl. boundary-layer height (Open-Meteo archive)", "period": span},
        {"name": "CAMS", "kind": "regional atmospheric model (estimate)",
         "detail": "Global atmospheric model PM2.5, used as a baseline and for the live 'Now' panel", "period": "Aug 2022 onwards"},
    ]


def _headline(s: dict[str, Any], drivers: dict[str, Any], trend: dict[str, Any], skill: dict[str, Any], trees: dict[str, Any]) -> list[dict[str, Any]]:
    fire = drivers["fire_contribution"]
    shap = drivers["shap_groups_oct_nov"]
    rows = {row["key"]: row for row in drivers["baselines"]}
    model, average = rows.get("gradient_boosting") or {}, rows.get("station_month_climatology") or {}
    change = trend["change_pct"]
    auc = next((row["auc"] for row in skill["all_years"] if row["key"] == "gradient_boosting"), None)
    out = []
    if fire.get("share_of_oct_nov_pm25") is not None:
        out.append({"id": "fire-share", "label": "Fire-feature sensitivity, Oct-Nov PM2.5", "value": round(fire["share_of_oct_nov_pm25"] * 100),
                    "unit": "%", "detail": f"About {fire.get('ugm3_all_stations')} µg/m³ of modelled PM2.5; a model sensitivity, not measured apportionment",
                    "source": "B1"})
    if shap.get("weather") is not None:
        out.append({"id": "weather-share", "label": "Weather share of model attribution (SHAP, Oct-Nov)", "value": round(shap["weather"] * 100), "unit": "%",
                    "detail": f"Fires {round((shap.get('fires') or 0) * 100)}%, season {round((shap.get('season and calendar') or 0) * 100)}%",
                    "source": "B1"})
    if model.get("mae_2026_holdout") is not None:
        train = drivers.get("train_period_for_holdout") or [None, None]
        out.append({"id": "holdout-season", "label": "Error, Oct-Nov 2026 holdout", "value": model["mae_2026_holdout"], "unit": "µg/m³",
                    "detail": f"vs {average.get('mae_2026_holdout')} for the station-month average; trained on days to {_label_date(train[1]) if train[1] else 'Sep 2026'}",
                    "source": "B1"})
    if change.get("fires_200km") is not None:
        out.append({"id": "fires-vs-pm", "label": "Fires vs PM2.5, 2018-19 to 2025-26", "value": f"{change['fires_200km']:+.0f}% / {change.get('observed_pm25'):+.0f}%",
                    "unit": "", "detail": "Fires within 200 km of each monitor vs observed Oct-Nov PM2.5", "source": "B4"})
    if auc is not None:
        out.append({"id": "warning-auc", "label": "Historical next-day warning (ROC-AUC)", "value": auc, "unit": "",
                    "detail": f"Daily mean above {skill['threshold_ugm3']:.0f} µg/m³ on the next day; leave-one-year-out, retrospective", "source": "B2"})
    central = (trees.get("campus_kg_per_year") or {}).get("central")
    if central is not None:
        out.append({"id": "trees", "label": "PM2.5 deposited on campus trees (estimate)", "value": round(central / 1000, 1), "unit": "t/yr",
                    "detail": f"Range {round(trees['campus_kg_per_year'].get('low', 0) / 1000, 1)}-{round(trees['campus_kg_per_year'].get('high', 0) / 1000, 1)} t; conditional on assumptions",
                    "source": "B3"})
    return out


def summary() -> dict[str, Any]:
    def build() -> dict[str, Any]:
        s = _summary_json()
        if s is None:
            return dict(NOT_RUN)
        if not available():
            return _unavailable()
        drivers, trend, skill = _drivers(s), _trend(s), _warning_skill(s)
        trees = _trees(s) if integrity().get("b3_compatible", True) else dict(B3_WITHHELD)
        _, audit = _modelling_rows()
        report = integrity()
        return _clean({
            "status": "done",
            "generated_at": _generated(),
            "run": {"generated_at": _generated(), "integrity_status": report.get("status"), "run_id": report.get("run_id"),
                    "decision_run_id": report.get("decision_run_id"),
                    "known_issues": [c for c in report.get("checks", []) if c.get("status") in ("warning", "info")],
                    "versions": ((s.get("run") or {}).get("versions")) or None},
            "data_audit": audit,
            "headline": _headline(s, drivers, trend, skill, trees),
            "drivers": drivers,
            "fire_trend": trend,
            "warning_skill": skill,
            "trees": trees,
            "limits": LIMITS,
            "sources": _sources(s),
            "priority_effect": "None: PM2.5 is regional context, not a priority criterion.",
            "disclaimer": DISCLAIMER,
        })
    return _cached("summary", build)


def stations() -> list[str]:
    frame = _csv(SEASON)
    if frame is None or "station" not in frame:
        return []
    return sorted({short_station(x) for x in frame["station"].dropna().unique()})


def _station_match(frame: pd.DataFrame, station: str) -> str | None:
    needle = (station or "").strip().lower()
    names = sorted(frame["station"].dropna().unique())
    exact = [n for n in names if short_station(n).lower() == needle]
    if len(exact) == 1:
        return exact[0]
    matches = [n for n in names if needle and needle in n.lower()]
    return matches[0] if len(matches) == 1 else None


def season(station: str) -> dict[str, Any] | None:
    """Daily Oct-Nov 2026 (holdout) series for one monitor; None if no single station matches."""
    if not available():
        return _unavailable()
    frame = _cached("season_frame", lambda: _csv(SEASON))
    if frame is None:
        return dict(NOT_RUN)
    name = _station_match(frame, station)
    if name is None:
        return None
    rows = frame[frame["station"] == name].sort_values("date")
    series = [{
        "date": str(r["date"]), "observed": _r(r.get("pm25")), "model": _r(r.get("pred_gradient_boosting")),
        "model_without_fires": _r(r.get("pred_fires_zero")), "cams": _r(r.get("pm25_cams")),
        "upwind_fires": _r(r.get("fires_upwind_200km"), 0), "fire_contribution": _r(r.get("fire_contribution")),
    } for r in rows.to_dict(orient="records")]
    first, last = (series[0]["date"], series[-1]["date"]) if series else (None, None)
    missing = []
    if first:
        expected = pd.date_range(HOLDOUT_START, last).strftime("%Y-%m-%d")
        missing = sorted(set(expected) - set(rows["date"].astype(str)))

    def mae(col):
        ok = rows["pm25"].notna() & rows[col].notna() if col in rows else pd.Series(False, index=rows.index)
        return {"mae": _r((rows.loc[ok, col] - rows.loc[ok, "pm25"]).abs().mean()) if ok.any() else None, "days": int(ok.sum())}

    s = _summary_json() or {}
    return _clean({
        "status": "done", "station": name, "station_short": short_station(name),
        "period": [first, last] if series else None,
        "train_period": _train_period(s),
        "coverage": {"window_start": HOLDOUT_START, "last_observed": last, "observed_days": len(series),
                     "missing_dates": missing},
        "errors": {"model": mae("pred_gradient_boosting"), "station_month_average": mae("pred_climatology"), "cams": mae("pm25_cams")},
        "threshold_ugm3": UNHEALTHY_DEFAULT,
        "series": series,
        "note": ("Oct-Nov 2026 holdout: the model was trained on every day before 1 Oct 2026 (including Jan-Sep 2026) and has "
                 "not seen these days. 'Model without fires' = the same days predicted with every fire feature set to zero."),
    })


def _coverage_by_station_year() -> dict[str, dict[str, int]]:
    used, _ = _modelling_rows()
    if used is None:
        return {}
    panel = used[(used.get("pm_source") == "cpcb") & used["month"].isin(BURN_MONTHS)] if "pm_source" in used else used.iloc[0:0]
    pivot = panel.groupby(["year", "station"]).size().unstack(fill_value=0)
    return {str(int(y)): {short_station(k): int(v) for k, v in row.items()} for y, row in pivot.iterrows()}


def _fixed_window_observed() -> dict[str, Any]:
    """Observed Oct-Nov PM2.5 per year in the same calendar window, each CPCB monitor weighted equally (data only)."""
    used, _ = _modelling_rows()
    if used is None or "pm_source" not in used:
        return {}
    panel = used[(used["pm_source"] == "cpcb") & used["month"].isin(BURN_MONTHS)].copy()
    if panel.empty:
        return {}
    last = pd.to_datetime(panel.loc[panel["year"] == panel["year"].max(), "date"]).max()
    dt = pd.to_datetime(panel["date"])
    win = panel[(dt.dt.month < last.month) | ((dt.dt.month == last.month) & (dt.dt.day <= last.day))]
    by = win.groupby(["year", "station"])["pm25"].mean().groupby("year").mean()
    return {"window": f"1 Oct to {last.day} {last.strftime('%b')}", "station_balanced_observed_pm25": {str(int(y)): _r(v) for y, v in by.items()}}


def burn_seasons() -> dict[str, Any]:
    if not available():
        return _unavailable()
    frame = _csv(BURN)
    trend = summary()["fire_trend"]
    rows = frame.to_dict(orient="records") if frame is not None else trend["yearly"]
    return _clean({"status": "done", "stations": trend["stations"], "rows": rows, "trends": trend["trends"],
                   "change_pct": trend["change_pct"], "finding": trend["finding"], "finding_detail": trend["finding_detail"],
                   "note": trend["note"], "labels": trend["labels"], "fixed_window": trend.get("fixed_window"),
                   "coverage_days_by_station_year": _coverage_by_station_year(),
                   "fixed_window_observed": _fixed_window_observed(),
                   "spearman_fires_vs_fire_contribution": trend["spearman_fires_vs_fire_contribution"],
                   "spearman_fires_vs_observed_pm25": trend["spearman_fires_vs_observed_pm25"]})


def _outcome(predicted: bool, observed: bool) -> str:
    if predicted and observed:
        return "hit"
    if predicted and not observed:
        return "false alarm"
    if observed:
        return "miss"
    return "correct no"


def warning() -> dict[str, Any]:
    """Historical next-day warning evaluation: issue date, target date, probability and the observed outcome."""
    if not available():
        return _unavailable()
    frame = _csv(WARNING)
    skill = summary()["warning_skill"]
    threshold = skill["threshold_ugm3"]
    latest_rows, evaluation = [], []
    if frame is not None and not frame.empty:
        frame = frame.copy()
        frame["issue_date"] = frame["issue_date"] if "issue_date" in frame else frame["date"]
        frame["target_date"] = frame["target_date"] if "target_date" in frame else frame["issue_date"].map(_next_day)
        for station_name, g in frame.sort_values("issue_date").groupby("station"):
            days = []
            for r in g.to_dict(orient="records"):
                prob = _r(r.get("prob_gradient_boosting"), 3)
                known = r.get("pm25_next") is not None and not pd.isna(r.get("pm25_next"))
                observed = bool(r.get("unhealthy_next")) if known else None
                days.append({"issue_date": str(r["issue_date"]), "target_date": str(r["target_date"]), "pm25_issue_day": _r(r.get("pm25")),
                             "probability": prob, "predicted_exceedance": prob is not None and prob >= 0.5,
                             "observed_target_pm25": _r(r.get("pm25_next")) if known else None, "observed_exceedance": observed,
                             "outcome": _outcome(prob is not None and prob >= 0.5, bool(observed)) if known and prob is not None else None})
            counts = {k: sum(1 for d in days if d["outcome"] == k) for k in ("hit", "miss", "false alarm", "correct no")}
            evaluation.append({"station": station_name, "station_short": short_station(station_name), "days": days, "counts": counts})
            last = days[-1]
            latest_rows.append({
                "station": station_name, "station_short": short_station(station_name),
                "date": last["issue_date"], "issue_date": last["issue_date"], "target_date": last["target_date"],
                "date_label": f"issued {_label_date(last['issue_date'])} for {_label_date(last['target_date'])} (historical)",
                "pm25_today": last["pm25_issue_day"], "probability_unhealthy_next_day": last["probability"],
                "likely_unhealthy": last["predicted_exceedance"],
                "observed_next_day": last["observed_target_pm25"], "observed_unhealthy_next_day": last["observed_exceedance"],
                "outcome": last["outcome"],
            })
    issue = [r["issue_date"] for r in latest_rows]
    return _clean({"status": "done", "kind": "historical_evaluation", "threshold_ugm3": threshold,
                   "event_definition": skill["event_definition"],
                   "issue_dates": [min(d["issue_date"] for e in evaluation for d in e["days"]), max(issue)] if issue else None,
                   "stations": latest_rows, "evaluation": evaluation, "skill": skill, "probability_model": "gradient boosting",
                   "note": ("Not a live forecast: a historical evaluation of next-day exceedance probabilities whose outcomes are "
                            "already known. " + skill["note"])})


def tree_benefit(trees: int | None = None) -> dict[str, Any] | None:
    """Conditional PM2.5 removal (B3) for a supported planting budget, from the trees the active plan actually allocates."""
    from . import engine

    s = _summary_json()
    if s is None:
        return dict(NOT_RUN)
    if not available():
        return _unavailable()
    if not integrity().get("b3_compatible", True):
        return dict(B3_WITHHELD)
    b3 = s.get("b3_trees") or {}
    budgets = engine.plan_budgets() if engine.available() else []
    if not budgets:
        return {"status": "unavailable", "note": "No planting plan is available from the decision engine, so the planting estimate cannot be made."}
    requested = int(trees) if trees is not None else engine.default_budget()
    if requested not in budgets:
        return None
    curve = ml_results._csv("planting_budget_curve.csv")  # noqa: SLF001
    row = curve[curve["tree_budget"] == requested].iloc[0].to_dict()
    allocated = int(row.get("allocated_trees", row.get("trees", 0)) or 0)
    planting = (engine._decision().get("planting") or {})  # noqa: SLF001
    per_tree = (planting.get("assumptions") or {}).get("canopy_m2_per_tree")
    concentration = b3.get("patiala_annual_mean_pm25_ugm3")
    assumptions = {k: (b3.get("assumptions") or {}).get(k) for k in ("deposition_velocity_cm_s", "leaf_area_index", "resuspension_share")}
    try:
        estimate = air_benefit.plan_benefit(allocated, per_tree, concentration, assumptions)
        existing = air_benefit.scenarios(b3.get("campus_tree_canopy_m2"), concentration, assumptions)
    except air_benefit.AirBenefitError as exc:
        return {"status": "unavailable", "note": f"The estimate cannot be made: {exc}."}
    return _clean({
        "status": "done", "requested_trees": requested, "allocated_trees": allocated,
        "sites": int(row.get("sites", 0) or 0), "solver_status": row.get("milp_status"),
        "new_canopy_m2": _r(estimate["new_canopy_m2"], 0), "canopy_m2_per_tree": per_tree,
        "removal_kg_per_year": {k: _r(v, 3) for k, v in estimate["removal_kg_per_year"].items()},  # 3 dp: displays round the same way everywhere
        "existing_canopy_m2": _r(b3.get("campus_tree_canopy_m2"), 0),
        "existing_removal_kg_per_year": {k: _r(v, 1) for k, v in existing.items()},
        "share_of_existing_central_pct": _r(estimate["removal_kg_per_year"]["central"] / existing["central"] * 100, 2) if existing["central"] else None,
        "concentration_ugm3": _r(concentration, 1), "concentration_source": f"Patiala CPCB monitor, mean of monthly means {b3.get('patiala_years')}",
        "assumptions": {**assumptions, "canopy_m2_per_tree": per_tree, "scenarios": "low / central / high pair the low, central and high deposition velocity with the matching leaf area index"},
        "zero_trees_note": "This budget allocates no trees, so no removal is estimated." if allocated == 0 else None,
        "available_budgets": budgets,
        "interpretation": ("Conditional estimate of PM2.5 deposited on the new canopy once trees are mature, under the stated "
                           "assumptions. Not a measurement, and not a guaranteed reduction in ambient PM2.5 or health risk."),
        "decision_run_at_utc": (engine.provenance() or {}).get("run_at_utc"),
        "decision_run_id": (engine.provenance() or {}).get("run_id"),
        "air_run_generated_at": _generated(),
        "air_run_id": integrity().get("run_id"),
    })
