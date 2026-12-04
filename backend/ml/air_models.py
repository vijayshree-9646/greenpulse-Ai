"""Part B (air quality) - models.

Data: daily PM2.5 at reference monitors around Punjab, 2018-2026 (CPCB CAAQMS files for Patiala,
Ludhiana, Khanna, Mandi Gobindgarh; OpenAQ for the other monitors), NASA FIRMS fire detections,
ERA5 weather (reanalysis), CAMS global-model PM2.5 (from Aug 2022).

  B1  What drives daily PM2.5: gradient boosting on fires + weather + calendar, against a
      station-month climatology, a linear model and CAMS.
        * leave one whole year out: each year is predicted by a model trained on all OTHER years,
          including later ones, so it is a cross-validation of the relationship, not a
          historical forecasting simulation
        * forward chaining: each year from 2020 is predicted by a model trained only on earlier
          years (the strict historical test)
        * holdout: Oct-Nov 2026 at the four CPCB monitors, predicted by a model trained on every
          day before 1 Oct 2026 (which includes Jan-Sep 2026)
        * leave stations out (5 folds by monitor); every baseline uses the training stations only
      Fire-feature counterfactual: the same days predicted with every fire feature set to zero.
      This is a model sensitivity, not measured source apportionment; its support, sign and
      year-to-year spread are reported with it.
  B2  Historical next-day threshold-exceedance warning (daily mean PM2.5 > 60 ug/m3, India's
      24-hour standard; not a full AQI category) against persistence, climatology and CAMS.
      Each pair has an issue date t and a target date t+1; splits and groups use the TARGET date.
      Two feature sets: "retrospective" (uses observed next-day reanalysis weather, which a real
      warning would not have) and "issue-time" (only what is known on day t). The model is chosen
      on training years only (forward chaining, Brier score) and then scored once on the holdout.
  B3  PM2.5 removed by campus trees and by the planting plans (dry deposition, low-central-high;
      shared calculation in ml/air_benefit.py). Conditional estimates, not measurements.
  B4  Burning-season trend 2018-2026 at the four CPCB monitors: did fewer crop fires mean less
      smoke PM2.5? Same calendar window every year, station-balanced means, coverage reported.

Run (from backend/):
    python -m ml.air_models --output-dir <new folder>      # candidate run, never touches the active run
    python -m ml.air_models --overwrite                    # rewrite the active run in data/ml (explicit)
Outputs: air_summary.json, air_pm25_holdout_2026.csv, air_warning_holdout_2026.csv,
air_burn_season_by_year.csv, air_run_manifest.json, figures 20-24.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression, RidgeCV
from sklearn.metrics import brier_score_loss, f1_score, mean_absolute_error, r2_score, roc_auc_score
from sklearn.model_selection import GroupKFold, LeaveOneGroupOut
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import air_benefit, config
from .air_data import AIR_DIR
from .provenance import PART_A_MANIFEST, PART_B_MANIFEST, code_fingerprint, normalise_line_endings, read_manifest, run_id
from .trends import mann_kendall, sen_slope

OUT = config.ML_OUTPUT_DIR
FIG = OUT / "figures"
HOLDOUT_START, HOLDOUT_END = "2026-10-01", "2026-12-31"
HOLDOUT_YEAR = 2026
FORWARD_FIRST_YEAR = 2020          # forward chaining needs at least two earlier years
BURN_MONTHS = (10, 11)
UNHEALTHY = 60.0   # India NAAQS 24-hour PM2.5 standard, ug/m3 (daily mean exceedance, not an AQI category)
PATIALA = "Patiala"
LOW_FIRE_QUANTILE = 0.10           # in-distribution "low-fire day" counterfactual
BOOTSTRAP_RUNS = 1000

WEATHER = ["temp_c", "temp_range_c", "rh_pct", "wind_kmh", "wind_vector_kmh", "precip_mm",
           "blh_mean_m", "blh_night_m", "blh_missing"]
FIRE = ["fires_50km", "fires_100km", "fires_200km", "fires_upwind_200km", "fires_upwind_weighted",
        "fires_50km_prev", "fires_100km_prev", "fires_200km_prev", "fires_upwind_prev"]
CALENDAR = ["doy_sin", "doy_cos", "weekend", "diwali_window", "covid_lockdown"]
SITE = ["lat", "lon"]
DRIVERS = WEATHER + FIRE + CALENDAR + SITE
GROUPS = {"fires": FIRE, "weather": WEATHER, "season and calendar": CALENDAR, "location": SITE}

# B3 assumptions (low, central, high): see ml/air_benefit.py.
DEPOSITION_CM_S = air_benefit.DEFAULT_ASSUMPTIONS["deposition_velocity_cm_s"]
LEAF_AREA_INDEX = air_benefit.DEFAULT_ASSUMPTIONS["leaf_area_index"]
RESUSPENSION = air_benefit.DEFAULT_ASSUMPTIONS["resuspension_share"]

EXCLUDE_STATIONS = ("Lahore",)   # different country/city context


# ======================================================================= models and metrics
def _hgb():
    return HistGradientBoostingRegressor(max_iter=500, learning_rate=0.05, max_leaf_nodes=31,
                                         min_samples_leaf=20, l2_regularization=1.0, random_state=config.SEED)


def _xgb():
    try:
        from xgboost import XGBRegressor
    except Exception:
        return None
    return XGBRegressor(n_estimators=600, max_depth=5, learning_rate=0.04, subsample=0.8, colsample_bytree=0.8,
                        random_state=config.SEED, n_jobs=1)


def _ridge():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), RidgeCV(alphas=np.logspace(-2, 3, 11)))


def _m(y, p) -> dict:
    y, p = np.asarray(y, float), np.asarray(p, float)
    ok = ~np.isnan(p) & ~np.isnan(y)
    if ok.sum() < 2:
        return {"mae": None, "r2": None, "n": int(ok.sum())}
    return {"mae": float(mean_absolute_error(y[ok], p[ok])), "r2": float(r2_score(y[ok], p[ok])), "n": int(ok.sum())}


def _fit_predict(model, train, test, cols):
    m = clone(model).fit(train[cols], np.log1p(train["pm25"]))
    return m, np.expm1(m.predict(test[cols]))


def _sha256(path: Path) -> str | None:
    """Provenance hash (text files with LF line endings, so hashes survive a git checkout on any platform)."""
    from .provenance import file_sha256

    return file_sha256(path) if path.exists() else None


# ======================================================================= data
def prepare(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Modelling table from the assembled dataset, with an audit of every row that is dropped."""
    if raw.duplicated(["location_id", "date"]).any():
        raise ValueError("duplicate station-days in the air dataset; rebuild it with `python -m ml.air_data features`")
    excluded = raw["station"].astype(str).str.contains("|".join(EXCLUDE_STATIONS))
    invalid = raw["pm25"].isna() | (raw["pm25"] <= 0) | (raw["pm25"] >= 1000)
    no_weather = raw["temp_c"].isna()   # last days before the ERA5 archive catches up
    keep = ~excluded & ~invalid & ~no_weather
    d = raw[keep].reset_index(drop=True).copy()
    d["date_dt"] = pd.to_datetime(d["date"])
    if "covid_lockdown" not in d:
        d["covid_lockdown"] = 0
    audit = {
        "assembled_station_days": int(len(raw)), "assembled_monitors": int(raw["location_id"].nunique()),
        "assembled_date_range": [str(raw["date"].min()), str(raw["date"].max())],
        "assembled_rows_by_source": {k: int(v) for k, v in raw["pm_source"].value_counts().items()} if "pm_source" in raw else None,
        "excluded_monitors": {str(k): int(v) for k, v in raw.loc[excluded, "station"].value_counts().items()},
        "excluded_reason": "outside the Indian Punjab / Haryana context (Lahore)",
        "dropped_invalid_pm25": int((invalid & ~excluded).sum()),
        "dropped_without_weather": int((no_weather & ~excluded & ~invalid).sum()),
        "dropped_without_weather_dates": sorted(raw.loc[no_weather & ~excluded, "date"].astype(str).unique().tolist()),
        "duplicate_station_days": 0,
        "modelling_station_days": int(len(d)), "modelling_monitors": int(d["location_id"].nunique()),
        "modelling_date_range": [str(d["date"].min()), str(d["date"].max())],
        "modelling_rows_by_source": {k: int(v) for k, v in d["pm_source"].value_counts().items()} if "pm_source" in d else None,
        "missing_wind_direction_rows": int(d["wind_from_deg"].isna().sum()) if "wind_from_deg" in d else None,
        "missing_upwind_fire_rows": int(d["fires_upwind_200km"].isna().sum()) if "fires_upwind_200km" in d else None,
        "missing_boundary_layer_rows": int(d["blh_mean_m"].isna().sum()) if "blh_mean_m" in d else None,
        "cams_rows": int(d["pm25_cams"].notna().sum()) if "pm25_cams" in d else 0,
        "cams_first_date": str(d.loc[d["pm25_cams"].notna(), "date"].min()) if "pm25_cams" in d and d["pm25_cams"].notna().any() else None,
        "units": "PM2.5 daily mean in ug/m3 (days with >= 18 valid hours); dates are local (Asia/Kolkata)",
    }
    return d, audit


def load(air_dir: Path | None = None) -> pd.DataFrame:
    d, _ = prepare(pd.read_csv(Path(air_dir or AIR_DIR) / "air_dataset.csv"))
    return d


def load_fires(air_dir: Path | None = None) -> pd.DataFrame | None:
    air_dir = Path(air_dir or AIR_DIR)
    files = sorted(list(air_dir.glob("gp_firms_fires_*.csv")) + list(air_dir.glob("gp_firms_fires_*.csv.gz")))
    if not files:
        return None
    fires = pd.read_csv(files[-1])
    fires = fires[fires["confidence"] >= 30].copy()
    fires["date"] = fires["date"].astype(str).str[:10]
    fires.attrs["file"] = files[-1].name
    return fires


def fire_coverage(fires: pd.DataFrame | None, d: pd.DataFrame) -> dict:
    """Days inside the export with no detection anywhere in the region cannot be told apart from missed overpasses."""
    if fires is None:
        return {"available": False}
    days = pd.date_range(fires["date"].min(), fires["date"].max()).strftime("%Y-%m-%d")
    seen = set(fires["date"].unique())
    zero = sorted(day for day in days if day not in seen)
    burn_zero = [day for day in zero if int(day[5:7]) in BURN_MONTHS]
    outside = int(((d["date"] < fires["date"].min()) | (d["date"] > fires["date"].max())).sum())
    return {"available": True, "file": fires.attrs.get("file"), "export_range": [fires["date"].min(), fires["date"].max()],
            "detections": int(len(fires)), "days_without_any_detection": len(zero),
            "oct_nov_days_without_any_detection": len(burn_zero), "oct_nov_days_without_any_detection_list": burn_zero,
            "station_days_outside_export": outside,
            "note": ("FIRMS has no explicit 'no data' flag: a day with no detection anywhere in the region may be a genuine "
                     "zero or a missed overpass (clouds). Those Oct-Nov days are excluded in a sensitivity check.")}


# ======================================================================= B1
def _station_month_clim(train: pd.DataFrame, test: pd.DataFrame) -> np.ndarray:
    sm = train.groupby(["location_id", "month"])["pm25"].mean()
    mm = train.groupby("month")["pm25"].mean()
    return np.array([sm.get((a, b), mm.get(b, np.nan)) for a, b in zip(test["location_id"], test["month"])])


def _low_fire_values(train: pd.DataFrame) -> dict:
    burn = train[train["month"].isin(BURN_MONTHS)]
    return {c: float(burn[c].quantile(LOW_FIRE_QUANTILE)) for c in FIRE if c in burn}


def _year_oof(d: pd.DataFrame, model, cols, fires_zero: bool = False):
    """Leave-one-year-out predictions: each calendar year is predicted by a model trained on all other years
    (earlier and later). Optionally also with fire features at zero and at a low in-season level."""
    pred = np.full(len(d), np.nan)
    pred0 = np.full(len(d), np.nan) if fires_zero else None
    pred_low = np.full(len(d), np.nan) if fires_zero else None
    for tr, te in LeaveOneGroupOut().split(d, groups=d["year"]):
        m = clone(model).fit(d.iloc[tr][cols], np.log1p(d.iloc[tr]["pm25"]))
        pred[te] = np.expm1(m.predict(d.iloc[te][cols]))
        if fires_zero:
            fire_cols = [c for c in FIRE if c in cols]
            z = d.iloc[te][cols].copy()
            z[fire_cols] = 0
            pred0[te] = np.expm1(m.predict(z))
            low = _low_fire_values(d.iloc[tr])
            lo = d.iloc[te][cols].copy()
            for c in fire_cols:
                lo[c] = np.minimum(lo[c], low.get(c, 0.0))   # only lowers fires; never raises a quiet day
            pred_low[te] = np.expm1(m.predict(lo))
    return pred, pred0, pred_low


def _forward_chain(d: pd.DataFrame, years: list[int]) -> dict:
    """Strict historical test: year Y is predicted by models trained on years < Y only."""
    burn = d["month"].isin(BURN_MONTHS).to_numpy()
    preds = {k: np.full(len(d), np.nan) for k in ("gradient_boosting", "linear_ridge", "station_month_climatology")}
    per_year = []
    for year in years:
        tr = d[d["year"] < year]
        te_idx = np.flatnonzero(d["year"].to_numpy() == year)
        if len(tr) == 0 or len(te_idx) == 0:
            continue
        te = d.iloc[te_idx]
        _, preds["gradient_boosting"][te_idx] = _fit_predict(_hgb(), tr, te, DRIVERS)
        _, preds["linear_ridge"][te_idx] = _fit_predict(_ridge(), tr, te, DRIVERS)
        preds["station_month_climatology"][te_idx] = _station_month_clim(tr, te)
        yb = burn[te_idx]
        per_year.append({
            "year": int(year), "train_period": [str(tr["date"].min()), str(tr["date"].max())], "test_days": int(len(te_idx)),
            "test_oct_nov_days": int(yb.sum()),
            "mae_gradient_boosting": _m(te["pm25"], preds["gradient_boosting"][te_idx])["mae"],
            "mae_climatology": _m(te["pm25"], preds["station_month_climatology"][te_idx])["mae"],
            "mae_gradient_boosting_oct_nov": _m(te["pm25"][yb], preds["gradient_boosting"][te_idx][yb])["mae"] if yb.any() else None,
            "mae_climatology_oct_nov": _m(te["pm25"][yb], preds["station_month_climatology"][te_idx][yb])["mae"] if yb.any() else None,
        })
    mask = d["year"].isin(years).to_numpy()
    y = d["pm25"].to_numpy()
    out = {k: {"all": _m(y[mask], p[mask]), "burn_season": _m(y[mask & burn], p[mask & burn])} for k, p in preds.items()}
    cams = mask & burn & d["pm25_cams"].notna().to_numpy()
    out_same = {k: _m(y[cams], p[cams]) for k, p in preds.items()}
    out_same["cams_global_model"] = _m(y[cams], d["pm25_cams"].to_numpy()[cams])
    wins = sum(1 for r in per_year if r["mae_gradient_boosting_oct_nov"] is not None and r["mae_climatology_oct_nov"] is not None
               and r["mae_gradient_boosting_oct_nov"] < r["mae_climatology_oct_nov"])
    return {"years": [r["year"] for r in per_year], "per_year": per_year, "pooled": out,
            "oct_nov_same_days_as_cams": out_same,
            "oct_nov_years_model_beats_climatology": f"{wins} of {sum(1 for r in per_year if r['test_oct_nov_days'])}",
            "note": "Each year is predicted only from earlier years, the closest test to using the model in real time."}


def _counterfactual(bd: pd.DataFrame, pred: np.ndarray, pred0: np.ndarray, pred_low: np.ndarray | None,
                    region_zero_days: set[str]) -> dict:
    contrib = pred - pred0
    share = float(contrib.sum() / pred.sum()) if pred.sum() else None
    years = bd["year"].to_numpy()
    uniq = np.unique(years)
    rng = np.random.default_rng(config.SEED)
    shares = []
    for _ in range(BOOTSTRAP_RUNS):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        idx = np.concatenate([np.flatnonzero(years == y) for y in pick])
        shares.append(contrib[idx].sum() / pred[idx].sum())
    all_zero = bd[[c for c in FIRE if c in bd]].fillna(0).sum(axis=1) == 0
    keep = ~bd["date"].astype(str).isin(region_zero_days).to_numpy()
    out = {
        "share_of_predicted_pm25": share,
        "share_year_bootstrap_ci95": [float(np.percentile(shares, 2.5)), float(np.percentile(shares, 97.5))],
        "mean_ugm3": float(contrib.mean()),
        "negative_contribution_day_share": float((contrib < 0).mean()),
        "support_days_with_all_fire_features_zero": float(all_zero.mean()),
        "share_excluding_days_without_any_regional_detection": float(contrib[keep].sum() / pred[keep].sum()) if keep.any() else None,
        "days_without_any_regional_detection": int((~keep).sum()),
    }
    if pred_low is not None:
        low = pred - pred_low
        out["low_fire_counterfactual_share"] = float(low.sum() / pred.sum()) if pred.sum() else None
        out["low_fire_counterfactual_mean_ugm3"] = float(low.mean())
        out["low_fire_definition"] = (f"each fire feature capped at its Oct-Nov {int(LOW_FIRE_QUANTILE * 100)}th percentile in the "
                                      "training years (an in-season low-fire day rather than no fires at all)")
    out["interpretation"] = (
        "Model sensitivity: how much lower the model's PM2.5 is when its fire inputs are removed. It is not measured source "
        "apportionment. Fires correlate with season, weather and stubble-burning practice, and 'no fires at all' lies outside "
        "the conditions seen on most burning-season days, so the zero-fire scenario extrapolates.")
    return out


def run_b1(d: pd.DataFrame, region_zero_days: set[str] | None = None) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    d = d.copy()
    region_zero_days = region_zero_days or set()
    burn_all = d["month"].isin(BURN_MONTHS)

    # ---- leave one year out (other years include later ones: a cross-validation, not a forecast simulation)
    d["oof_gb"], d["oof_gb_fires_zero"], d["oof_gb_fires_low"] = _year_oof(d, _hgb(), DRIVERS, fires_zero=True)
    d["oof_ridge"], _, _ = _year_oof(d, _ridge(), DRIVERS)
    d["oof_gb_no_fire_features"], _, _ = _year_oof(d, _hgb(), WEATHER + CALENDAR + SITE)
    clim = np.full(len(d), np.nan)
    for tr, te in LeaveOneGroupOut().split(d, groups=d["year"]):
        clim[te] = _station_month_clim(d.iloc[tr], d.iloc[te])
    d["oof_climatology"] = clim
    cols = [("station_month_climatology", "oof_climatology"), ("cams_global_model", "pm25_cams"),
            ("linear_ridge", "oof_ridge"), ("gradient_boosting_without_fires", "oof_gb_no_fire_features"),
            ("gradient_boosting", "oof_gb")]
    year_cv = {}
    for name, col in cols:
        ok = d[col].notna()
        year_cv[name] = {"all": _m(d.pm25[ok], d[col][ok]), "burn_season": _m(d.pm25[ok & burn_all], d[col][ok & burn_all])}
    cams_any = d["pm25_cams"].notna()
    cams_rows = cams_any & burn_all
    head_to_head = {name: _m(d.pm25[cams_rows], d[col][cams_rows]) for name, col in cols}
    head_to_head_all = {name: _m(d.pm25[cams_any], d[col][cams_any]) for name, col in cols}
    per_year = []
    for y, g in d[burn_all].groupby("year"):
        gb, cl = _m(g.pm25, g.oof_gb), _m(g.pm25, g.oof_climatology)
        per_year.append({"year": int(y), "days": int(len(g)), "mae_gradient_boosting": gb["mae"],
                         "mae_climatology": cl["mae"], "r2_gradient_boosting": gb["r2"]})
    wins = sum(1 for r in per_year if r["mae_gradient_boosting"] < r["mae_climatology"])

    bd = d[burn_all]
    contrib = bd["oof_gb"] - bd["oof_gb_fires_zero"]
    pat_b = bd[bd["station"].str.contains(PATIALA)]
    q75 = bd["fires_upwind_200km"].quantile(0.75)
    attribution = {
        "burn_days": int(len(bd)), "years": sorted(int(y) for y in bd["year"].unique()),
        "share_of_predicted_pm25": float(contrib.sum() / bd["oof_gb"].sum()),
        "mean_ugm3_all_stations": float(contrib.mean()),
        "mean_ugm3_patiala": float((pat_b["oof_gb"] - pat_b["oof_gb_fires_zero"]).mean()) if len(pat_b) else None,
        "mean_ugm3_on_smoky_days": float(contrib[bd["fires_upwind_200km"] >= q75].mean()),
        "smoky_day_definition": f"upwind fires within 200 km >= {q75:.0f} detections (top quarter of Oct-Nov days)",
        "method": "leave-one-year-out gradient-boosting predictions with observed fires minus the same with all fire features set to zero",
        "diagnostics": _counterfactual(bd, bd["oof_gb"].to_numpy(), bd["oof_gb_fires_zero"].to_numpy(),
                                       bd["oof_gb_fires_low"].to_numpy(), region_zero_days),
    }

    # ---- leave stations out (5 folds by monitor); every baseline is fitted on the training stations only
    loso = {}
    folds = list(GroupKFold(n_splits=5).split(d, groups=d["location_id"]))
    for name, model in [("gradient_boosting", _hgb()), ("linear_ridge", _ridge())]:
        preds = np.full(len(d), np.nan)
        for tr, te in folds:
            _, preds[te] = _fit_predict(model, d.iloc[tr], d.iloc[te], DRIVERS)
        loso[name] = _m(d["pm25"], preds)
    clim_loso = np.full(len(d), np.nan)
    for tr, te in folds:
        month_mean = d.iloc[tr].groupby("month")["pm25"].mean()
        clim_loso[te] = d.iloc[te]["month"].map(month_mean).to_numpy()
    loso["monthly_climatology"] = _m(d["pm25"], clim_loso)
    loso["monthly_climatology_note"] = "month means of the training stations only (an unseen monitor has no station-month history)"

    # ---- forward chaining (strict historical test)
    forward = _forward_chain(d, list(range(FORWARD_FIRST_YEAR, int(d["year"].max()) + 1)))

    # ---- holdout: Oct-Dec 2026, model trained on every day before 1 Oct 2026
    train = d[d["date"] < HOLDOUT_START]
    test = d[(d["date"] >= HOLDOUT_START) & (d["date"] <= HOLDOUT_END)].copy()
    burn = test["month"].isin(BURN_MONTHS)
    models = {"gradient_boosting": _hgb(), "linear_ridge": _ridge()}
    if _xgb() is not None:
        models["xgboost"] = _xgb()
    res, fitted = {}, {}
    test["pred_climatology"] = _station_month_clim(train, test)
    res["station_month_climatology"] = {"all": _m(test.pm25, test.pred_climatology),
                                        "burn_season": _m(test.pm25[burn], test.pred_climatology[burn])}
    cams_ok = test["pm25_cams"].notna()
    res["cams_global_model"] = {"all": _m(test.pm25[cams_ok], test.pm25_cams[cams_ok]),
                                "burn_season": _m(test.pm25[cams_ok & burn], test.pm25_cams[cams_ok & burn])}
    for name, model in models.items():
        fitted[name], test[f"pred_{name}"] = _fit_predict(model, train, test, DRIVERS)
        res[name] = {"all": _m(test.pm25, test[f"pred_{name}"]), "burn_season": _m(test.pm25[burn], test[f"pred_{name}"][burn])}
    _, test["pred_no_fire_features"] = _fit_predict(_hgb(), train, test, WEATHER + CALENDAR + SITE)
    res["gradient_boosting_without_fires"] = {"all": _m(test.pm25, test.pred_no_fire_features),
                                              "burn_season": _m(test.pm25[burn], test.pred_no_fire_features[burn])}
    same_days = {name: _m(test.pm25[cams_ok], test[col][cams_ok]) for name, col in
                 [("station_month_climatology", "pred_climatology"), ("cams_global_model", "pm25_cams"),
                  ("gradient_boosting", "pred_gradient_boosting"), ("linear_ridge", "pred_linear_ridge"),
                  ("gradient_boosting_without_fires", "pred_no_fire_features")]}
    zero = test[DRIVERS].copy()
    zero[FIRE] = 0
    test["pred_fires_zero"] = np.expm1(fitted["gradient_boosting"].predict(zero))
    test["fire_contribution"] = test["pred_gradient_boosting"] - test["pred_fires_zero"]
    burn_t = test[burn]
    pat = burn_t[burn_t["station"].str.contains(PATIALA)]
    smoky = burn_t[burn_t["fires_upwind_200km"] >= burn_t["fires_upwind_200km"].quantile(0.75)]
    by_month = test.groupby("month").agg(observed=("pm25", "mean"), predicted=("pred_gradient_boosting", "mean"),
                                         without_fires=("pred_fires_zero", "mean"),
                                         fire_part=("fire_contribution", "mean")).round(1)

    shap_groups = None
    try:
        import shap

        full = _hgb().fit(d[DRIVERS], np.log1p(d["pm25"]))
        sample = d.loc[burn_all, DRIVERS].sample(min(3000, int(burn_all.sum())), random_state=config.SEED)
        sv = shap.TreeExplainer(full).shap_values(sample)
        mean_abs = np.abs(sv).mean(axis=0)
        total = mean_abs.sum()
        shap_groups = {g: float(mean_abs[[DRIVERS.index(c) for c in cols_]].sum() / total) for g, cols_ in GROUPS.items()}
        fire_idx = [DRIVERS.index(c) for c in FIRE]
        shap_groups["_fire_push_log_units_mean"] = float(sv[:, fire_idx].sum(axis=1).mean())
        shap_groups["_definition"] = ("share of mean |SHAP| (log PM2.5 units) per feature group, Oct-Nov days, model fitted on "
                                      "all years: describes what the model relies on, not how much PM2.5 each source emits")
    except Exception as exc:  # optional dependency
        shap_groups = {"note": f"SHAP not available here ({type(exc).__name__}); counterfactual used instead."}

    summary = {
        "data": {"station_days": int(len(d)), "stations": int(d["location_id"].nunique()),
                 "years": [int(d["year"].min()), int(d["year"].max())],
                 "rows_by_source": {k: int(v) for k, v in d["pm_source"].value_counts().items()} if "pm_source" in d else None,
                 "holdout_period": [HOLDOUT_START, HOLDOUT_END],
                 "holdout_observed_dates": [str(test["date"].min()), str(test["date"].max())] if len(test) else None,
                 "holdout_stations": sorted(test["station"].unique().tolist()),
                 "holdout_days": int(len(test)), "holdout_burn_days": int(burn.sum()),
                 "train_days_for_holdout": int(len(train)),
                 "train_period_for_holdout": [str(train["date"].min()), str(train["date"].max())],
                 "train_days_in_holdout_year": int((train["year"] == HOLDOUT_YEAR).sum()),
                 "cams_note": "CAMS archive starts Aug 2022, so CAMS is compared only on days it covers."},
        "leave_one_year_out": year_cv,
        "leave_one_year_out_vs_cams_same_days": head_to_head,
        "leave_one_year_out_vs_cams_same_days_all_months": head_to_head_all,
        "leave_one_year_out_burn_season_by_year": per_year,
        "leave_one_year_out_note": ("Each year is predicted by a model trained on all other years, including later ones; "
                                    "a cross-validation of the relationship, not a historical forecasting simulation."),
        "years_where_model_beats_climatology": f"{wins} of {len(per_year)}",
        "forward_chaining": forward,
        "fire_contribution_oct_nov": attribution,
        "leave_stations_out_5fold": loso,
        "holdout_2026": res,
        "holdout_2026_same_days_as_cams": same_days,
        "fire_contribution_oct_nov_2026_holdout": {
            "share_of_predicted_pm25": float(burn_t["fire_contribution"].sum() / burn_t["pred_gradient_boosting"].sum()) if len(burn_t) else None,
            "mean_ugm3_all_stations": float(burn_t["fire_contribution"].mean()) if len(burn_t) else None,
            "mean_ugm3_patiala": float(pat["fire_contribution"].mean()) if len(pat) else None,
            "mean_ugm3_on_smoky_days": float(smoky["fire_contribution"].mean()) if len(smoky) else None,
            "negative_contribution_day_share": float((burn_t["fire_contribution"] < 0).mean()) if len(burn_t) else None,
        },
        "by_month_2026_holdout": by_month.reset_index().to_dict(orient="records"),
        "shap_groups_burn_season": shap_groups,
    }
    return summary, test, d


# ======================================================================= B4
def _window_mask(frame: pd.DataFrame, end_month_day: tuple[int, int]) -> pd.Series:
    dt = pd.to_datetime(frame["date"])
    return frame["month"].isin(BURN_MONTHS) & ((dt.dt.month < end_month_day[0]) |
                                               ((dt.dt.month == end_month_day[0]) & (dt.dt.day <= end_month_day[1])))


def _trend_block(yearly: pd.DataFrame, cols) -> dict:
    out = {}
    for col in cols:
        if col not in yearly or yearly[col].isna().all():
            continue
        mk = mann_kendall(yearly[col])
        slope, _ = sen_slope(yearly["year"], yearly[col])
        out[col] = {"sen_slope_per_year": slope, "mann_kendall_p": mk["p"], "tau": mk["tau"]}
    return out


def _regional_fires(fires: pd.DataFrame, stations: pd.DataFrame, end_month_day: tuple[int, int]) -> pd.DataFrame:
    """Unique detections within 200 km of ANY panel monitor per season window (each fire counted once)."""
    from .air_data import haversine_km

    f = fires.copy()
    dt = pd.to_datetime(f["date"])
    f = f[dt.dt.month.isin(BURN_MONTHS) & ((dt.dt.month < end_month_day[0]) |
                                           ((dt.dt.month == end_month_day[0]) & (dt.dt.day <= end_month_day[1])))]
    near = np.zeros(len(f), dtype=bool)
    for _, st in stations.iterrows():
        near |= haversine_km(st["lat"], st["lon"], f["lat"].to_numpy(), f["lon"].to_numpy()) <= 200
    f = f[near]
    return (f.assign(year=pd.to_datetime(f["date"]).dt.year).groupby("year").size()
            .rename("unique_regional_fires_200km").reset_index())


def run_b4(oof: pd.DataFrame, fires: pd.DataFrame | None = None) -> tuple[dict, pd.DataFrame]:
    """Burning-season (Oct-Nov) trend at the CPCB monitors, which have every year 2018-2026."""
    panel = oof[(oof.get("pm_source", "cpcb") == "cpcb") & oof["month"].isin(BURN_MONTHS)].copy()
    panel["fire_part"] = panel["oof_gb"] - panel["oof_gb_fires_zero"]
    yearly = (panel.groupby("year").agg(days=("pm25", "size"), observed_pm25=("pm25", "mean"),
                                        predicted_pm25=("oof_gb", "mean"), without_fires=("oof_gb_fires_zero", "mean"),
                                        fire_part=("fire_part", "mean"), fires_200km=("fires_200km", "mean"),
                                        fires_upwind=("fires_upwind_200km", "mean"),
                                        unhealthy_share=("pm25", lambda s: float((s > UNHEALTHY).mean())))
              .reset_index())
    # Observed minus the modelled fire part: other sources, weather AND model error together.
    yearly["non_fire_pm25"] = yearly["observed_pm25"] - yearly["fire_part"]
    trends = _trend_block(yearly, ("fires_200km", "observed_pm25", "fire_part", "non_fire_pm25", "unhealthy_share"))
    rho_fp, p_fp = stats.spearmanr(yearly["fires_200km"], yearly["fire_part"])
    rho_fo, p_fo = stats.spearmanr(yearly["fires_200km"], yearly["observed_pm25"])
    early, late = yearly[yearly.year <= 2019], yearly[yearly.year >= 2025]

    def pct(col, a_frame=early, b_frame=late):
        a, b = a_frame[col].mean(), b_frame[col].mean()
        return float((b - a) / a * 100) if a else None

    summary = {
        "stations": sorted(panel["station"].unique().tolist()),
        "yearly": yearly.round(3).to_dict(orient="records"),
        "trends_2018_2026": trends,
        "spearman_fires_vs_fire_contribution": {"rho": float(rho_fp), "p": float(p_fp)},
        "spearman_fires_vs_observed_pm25": {"rho": float(rho_fo), "p": float(p_fo)},
        "change_2018_19_to_2025_26_pct": {c: pct(c) for c in ("fires_200km", "fire_part", "observed_pm25", "non_fire_pm25")},
        "labels": {"fires_200km": "mean per station-day of detections within 200 km of that monitor (monitors share fires; "
                                  "not a regional total)",
                   "non_fire_pm25": "observed PM2.5 minus the modelled fire contribution (other sources, weather and model error)"},
        "note": "Nine seasons only, so trend p-values have low power; the year-by-year table is the main evidence. "
                "Fire contribution comes from leave-one-year-out models, so each year is estimated without its own data. "
                "A non-significant trend is not evidence of no effect.",
    }

    if "date" in panel:
        last = pd.to_datetime(panel.loc[panel["year"] == panel["year"].max(), "date"]).max()
        end = (int(last.month), int(last.day))
        win = panel[_window_mask(panel, end)]
        station_year = win.groupby(["year", "station"]).agg(
            days=("pm25", "size"), observed_pm25=("pm25", "mean"), fire_part=("fire_part", "mean"),
            fires_200km=("fires_200km", "mean")).reset_index()
        balanced = station_year.groupby("year").agg(observed_pm25=("observed_pm25", "mean"), fire_part=("fire_part", "mean"),
                                                    fires_200km=("fires_200km", "mean"), stations=("station", "nunique"),
                                                    days=("days", "sum")).reset_index()
        balanced["non_fire_pm25"] = balanced["observed_pm25"] - balanced["fire_part"]
        if fires is not None and {"lat", "lon"} <= set(panel.columns):
            regional = _regional_fires(fires, panel.drop_duplicates("station")[["lat", "lon"]], end)
            balanced = balanced.merge(regional, on="year", how="left")
        coverage = station_year.pivot(index="year", columns="station", values="days").fillna(0).astype(int)
        summary["fixed_window"] = {
            "window": f"1 Oct to {end[1]} {pd.Timestamp(2000, end[0], 1).strftime('%b')} every year (the last observed day of the latest season)",
            "station_balanced_yearly": balanced.round(3).to_dict(orient="records"),
            "coverage_days_by_station_year": {str(int(y)): {str(k): int(v) for k, v in row.items()} for y, row in coverage.iterrows()},
            "trends": _trend_block(balanced, ("fires_200km", "unique_regional_fires_200km", "observed_pm25", "fire_part", "non_fire_pm25")),
            "change_2018_19_to_2025_26_pct": {c: pct(c, balanced[balanced.year <= 2019], balanced[balanced.year >= 2025])
                                              for c in ("fires_200km", "unique_regional_fires_200km", "fire_part", "observed_pm25", "non_fire_pm25")
                                              if c in balanced},
            "note": "Same calendar window in every year and each monitor weighted equally, so a partial season or uneven "
                    "monitor coverage cannot drive the comparison.",
        }
    return summary, yearly


# ======================================================================= B2
B2_FEATURES = (["pm25"] + FIRE + [f"{c}_next" for c in WEATHER] +
               ["doy_sin_next", "doy_cos_next", "weekend_next", "diwali_window_next"] + SITE)
# Only what is known at the end of the issue day: today's PM2.5, today's fires, today's weather, tomorrow's calendar.
B2_FEATURES_ISSUE_TIME = (["pm25"] + FIRE + WEATHER + ["doy_sin_next", "doy_cos_next", "weekend_next", "diwali_window_next"] + SITE)
FEATURE_SETS = {
    "retrospective": {"features": B2_FEATURES, "label": "uses observed next-day weather (reanalysis), so it is retrospective only"},
    "issue_time": {"features": B2_FEATURES_ISSUE_TIME, "label": "uses only what is known on the issue day"},
}


def build_pairs(d: pd.DataFrame, weather: pd.DataFrame | None = None, air_dir: Path | None = None) -> pd.DataFrame:
    """One row per (station, issue date t) whose next day t+1 has an observed daily mean.

    A missing next-day observation drops the pair (it never becomes a 'not unhealthy' label), and a gap of more
    than one day never forms a pair. Duplicate station-days are refused.
    """
    if d.duplicated(["location_id", "date"]).any():
        raise ValueError("duplicate station-days; next-day pairs would be ambiguous")
    if weather is None:
        weather = pd.read_csv(Path(air_dir or AIR_DIR) / "weather_daily.csv")
    if weather.duplicated(["location_id", "date"]).any():
        raise ValueError("duplicate station-days in the weather table")
    cols = ["location_id", "date", "pm25", "pm25_cams", "doy_sin", "doy_cos", "weekend", "diwali_window", "month", "year"]
    nxt = d[[c for c in cols if c in d]].copy()
    nxt = nxt[nxt["pm25"].notna()]
    nxt["target_date"] = nxt["date"].astype(str)
    nxt["date"] = (pd.to_datetime(nxt["date"]) - pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")
    nxt = nxt.rename(columns={c: f"{c}_next" for c in nxt.columns if c not in ("location_id", "date", "target_date")})
    w = weather.copy()
    w["date"] = (pd.to_datetime(w["date"]) - pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d")
    w = w.rename(columns={c: f"{c}_next" for c in WEATHER if c in w.columns})[["location_id", "date"] + [f"{c}_next" for c in WEATHER if c in weather.columns]]
    base = d.copy()
    base["date"] = base["date"].astype(str)
    p = base.merge(nxt, on=["location_id", "date"], how="inner").merge(w, on=["location_id", "date"], how="left")
    p["issue_date"] = p["date"]
    gap = (pd.to_datetime(p["target_date"]) - pd.to_datetime(p["issue_date"])).dt.days
    if not (gap == 1).all():
        raise ValueError("a pair's target date is not the day after its issue date")
    p["unhealthy_next"] = (p["pm25_next"] > UNHEALTHY).astype(int)
    p["target_year"] = pd.to_datetime(p["target_date"]).dt.year
    return p.reset_index(drop=True)


def _calibration(y: np.ndarray, prob: np.ndarray, bins: int = 5) -> list[dict]:
    edges = np.linspace(0, 1, bins + 1)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        sel = (prob >= lo) & ((prob < hi) if hi < 1 else (prob <= hi))
        if sel.any():
            out.append({"bin": [float(lo), float(hi)], "n": int(sel.sum()), "mean_probability": float(prob[sel].mean()),
                        "observed_rate": float(y[sel].mean())})
    return out


def _cls_metrics(y, prob, label=None) -> dict:
    y = np.asarray(y)
    if prob is not None:
        prob = np.asarray(prob, float)
        if np.isnan(prob).any() or (prob < 0).any() or (prob > 1).any():
            raise ValueError("probabilities must be finite and within [0, 1]")
    pred = (prob >= 0.5).astype(int) if label is None else np.asarray(label)
    hits = int(((pred == 1) & (y == 1)).sum())
    false_alarms = int(((pred == 1) & (y == 0)).sum())
    out = {"accuracy": float((pred == y).mean()) if len(y) else None, "f1": float(f1_score(y, pred, zero_division=0)),
           "precision": float(hits / max(1, (pred == 1).sum())),
           "hit_rate": float(hits / max(1, (y == 1).sum())),
           "false_alarm_ratio": float(false_alarms / max(1, (pred == 1).sum())), "n": int(len(y)),
           "events": int((y == 1).sum()), "prevalence": float(y.mean()) if len(y) else None}
    if prob is not None and len(np.unique(y)) > 1:
        out["auc"] = float(roc_auc_score(y, prob))
        out["brier"] = float(brier_score_loss(y, np.clip(prob, 0, 1)))
        out["calibration"] = _calibration(y, prob)
    elif prob is not None:
        out["single_class_note"] = "only one outcome class present: ROC-AUC and Brier comparisons are not meaningful"
    return out


def _gb_cls():
    return HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, min_samples_leaf=20, random_state=config.SEED)


def _lr_cls():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000))


B2_CANDIDATES = {"gradient_boosting": _gb_cls, "logistic_regression": _lr_cls}


def select_warning_model(train: pd.DataFrame, features: list[str], first_year: int = 2021) -> dict:
    """Training-only choice: forward chaining over target years (train on earlier target years), pooled Brier score."""
    years = sorted(y for y in train["target_year"].unique() if y >= first_year)
    scores = {}
    for name, make in B2_CANDIDATES.items():
        ys, ps = [], []
        for year in years:
            tr, te = train[train["target_year"] < year], train[train["target_year"] == year]
            if tr["unhealthy_next"].nunique() < 2 or te.empty:
                continue
            ps.append(make().fit(tr[features], tr["unhealthy_next"]).predict_proba(te[features])[:, 1])
            ys.append(te["unhealthy_next"].to_numpy())
        if ys:
            y, pr = np.concatenate(ys), np.concatenate(ps)
            scores[name] = {"brier": float(brier_score_loss(y, pr)), "auc": float(roc_auc_score(y, pr)) if len(np.unique(y)) > 1 else None,
                            "f1": float(f1_score(y, (pr >= 0.5).astype(int), zero_division=0)), "n": int(len(y))}
    selected = min(scores, key=lambda k: scores[k]["brier"]) if scores else "gradient_boosting"
    return {"selected": selected, "rule": "lowest pooled Brier score, forward chaining over training target years only",
            "validation_years": years, "scores": scores}


def run_b2(d: pd.DataFrame, weather: pd.DataFrame | None = None) -> tuple[dict, pd.DataFrame]:
    p = build_pairs(d, weather)
    yy = p["unhealthy_next"]
    persist = (p["pm25"] > UNHEALTHY).astype(int)
    burn_p = p["month_next"].isin(BURN_MONTHS)

    # leave one TARGET year out (a pair belongs to the year of the day it predicts)
    oof = np.full(len(p), np.nan)
    oof_lr = np.full(len(p), np.nan)
    clim = np.full(len(p), np.nan)
    for tr, te in LeaveOneGroupOut().split(p, groups=p["target_year"]):
        oof[te] = _gb_cls().fit(p.iloc[tr][B2_FEATURES], yy.iloc[tr]).predict_proba(p.iloc[te][B2_FEATURES])[:, 1]
        oof_lr[te] = _lr_cls().fit(p.iloc[tr][B2_FEATURES], yy.iloc[tr]).predict_proba(p.iloc[te][B2_FEATURES])[:, 1]
        cm = p.iloc[tr].groupby("month_next")["unhealthy_next"].mean()
        clim[te] = p.iloc[te]["month_next"].map(cm).fillna(yy.iloc[tr].mean()).to_numpy()
    cams_all = p["pm25_cams_next"].notna()
    year_cv = {
        "gradient_boosting": _cls_metrics(yy, oof),
        "logistic_regression": _cls_metrics(yy, oof_lr),
        "monthly_climatology": _cls_metrics(yy, clim),
        "persistence_today_over_60": _cls_metrics(yy, None, persist),
        "cams_next_day_over_60": _cls_metrics(yy[cams_all], None, (p.loc[cams_all, "pm25_cams_next"] > UNHEALTHY).astype(int)),
        "gradient_boosting_same_days_as_cams": _cls_metrics(yy[cams_all], oof[cams_all]),
        "gradient_boosting_burn_season": _cls_metrics(yy[burn_p], oof[burn_p]),
        "persistence_burn_season": _cls_metrics(yy[burn_p], None, persist[burn_p]),
    }

    # holdout: target dates in Oct-Dec 2026; training pairs must have their TARGET before 1 Oct 2026
    train = p[p["target_date"] < HOLDOUT_START]
    test = p[(p["target_date"] >= HOLDOUT_START) & (p["target_date"] <= HOLDOUT_END)].copy()
    y = test["unhealthy_next"]
    res = {"persistence_today_over_60": _cls_metrics(y, None, (test["pm25"] > UNHEALTHY).astype(int))}
    cm = train.groupby("month_next")["unhealthy_next"].mean()
    res["monthly_climatology"] = _cls_metrics(y, test["month_next"].map(cm).fillna(train["unhealthy_next"].mean()).to_numpy())
    cams = test["pm25_cams_next"].notna()
    res["cams_next_day_over_60"] = _cls_metrics(y[cams], None, (test.loc[cams, "pm25_cams_next"] > UNHEALTHY).astype(int))
    selection, by_set = {}, {}
    for set_name, spec in FEATURE_SETS.items():
        feats = spec["features"]
        selection[set_name] = select_warning_model(train, feats)
        block = {}
        for name, make in B2_CANDIDATES.items():
            prob = make().fit(train[feats], train["unhealthy_next"]).predict_proba(test[feats])[:, 1]
            col = f"prob_{name}" if set_name == "retrospective" else f"prob_{name}_issue_time"
            test[col] = prob
            block[name] = _cls_metrics(y, prob)
        by_set[set_name] = {"label": spec["label"], "models": block, "selected": selection[set_name]["selected"]}
        chosen = selection[set_name]["selected"]
        test[f"prob_selected_{set_name}"] = test[f"prob_{chosen}" if set_name == "retrospective" else f"prob_{chosen}_issue_time"]
    res["gradient_boosting"] = by_set["retrospective"]["models"]["gradient_boosting"]
    res["logistic_regression"] = by_set["retrospective"]["models"]["logistic_regression"]
    test["prob_logistic"] = test["prob_logistic_regression"]

    summary = {"pairs_total": int(len(p)), "pairs_holdout": int(len(test)), "threshold_ugm3": UNHEALTHY,
               "event_definition": f"daily mean PM2.5 above {UNHEALTHY:.0f} ug/m3 on the target day (a threshold exceedance, not a full AQI category)",
               "unhealthy_share_all": float(yy.mean()), "unhealthy_share_holdout": float(y.mean()) if len(y) else None,
               "holdout_issue_dates": [str(test["issue_date"].min()), str(test["issue_date"].max())] if len(test) else None,
               "holdout_target_dates": [str(test["target_date"].min()), str(test["target_date"].max())] if len(test) else None,
               "train_target_dates": [str(train["target_date"].min()), str(train["target_date"].max())],
               "split_rule": "by target date: training pairs predict days before 1 Oct 2026; holdout pairs predict days from 1 Oct 2026",
               "leave_one_year_out": year_cv, "leave_one_year_out_grouping": "target year",
               "holdout_2026": res, "holdout_2026_by_feature_set": by_set, "model_selection": selection,
               "note": ("Historical evaluation. The retrospective models use observed next-day weather (reanalysis), which a real "
                        "warning would replace with a weather forecast; the issue-time models show what is possible without it. "
                        "Live forecast skill has not been tested.")}
    return summary, test


# ======================================================================= B3
def run_b3(d: pd.DataFrame, decision_dir: Path | None = None) -> dict:
    decision_dir = Path(decision_dir or OUT)
    cells = pd.read_csv(decision_dir / "cells_landcover_classifier.csv")
    canopy_m2 = float((cells["tree_pct"] / 100 * cells["cell_area_m2"]).sum())
    decision = json.loads((decision_dir / "decision_summary.json").read_text())
    planting = decision.get("planting", {})
    plan = planting.get("optimised_plan", {})
    per_tree = float(planting.get("assumptions", {}).get("canopy_m2_per_tree", 25))
    new_canopy = float(plan.get("new_canopy_m2", 0.0))
    pat = d[d["station"].str.contains(PATIALA)]
    monthly = pat.groupby("month")["pm25"].mean()
    annual_mean = float(monthly.reindex(range(1, 13)).interpolate(limit_direction="both").mean())
    assumptions = {"deposition_velocity_cm_s": DEPOSITION_CM_S, "leaf_area_index": LEAF_AREA_INDEX, "resuspension_share": RESUSPENSION}
    now = air_benefit.scenarios(canopy_m2, annual_mean, assumptions)
    added = air_benefit.scenarios(new_canopy, annual_mean, assumptions)
    curve_path = decision_dir / "planting_budget_curve.csv"
    by_budget = []
    if curve_path.exists():
        curve = pd.read_csv(curve_path)
        for r in curve.to_dict(orient="records"):
            allocated = int(r.get("allocated_trees", r.get("trees", 0)))
            by_budget.append({"requested_trees": int(r["tree_budget"]),
                              **air_benefit.plan_benefit(allocated, per_tree, annual_mean, assumptions)})
    return {
        "campus_tree_canopy_m2": canopy_m2, "campus_tree_canopy_ha": canopy_m2 / 1e4,
        "campus_canopy_source": "Earth Engine land-cover classifier cell shares (cells_landcover_classifier.csv, tree_pct)",
        "patiala_annual_mean_pm25_ugm3": annual_mean,
        "patiala_years": [int(pat["year"].min()), int(pat["year"].max())] if len(pat) else None,
        "removal_kg_per_year_campus_trees": now,
        "plan_tree_budget": int(planting.get("tree_budget", 0)), "plan_allocated_trees": int(plan.get("trees", 0)),
        "plan_new_canopy_m2": new_canopy,
        "removal_kg_per_year_planting_plan": added,
        "plans_by_budget": by_budget,
        "depends_on": {name: _sha256(decision_dir / name) for name in
                       ("decision_summary.json", "planting_budget_curve.csv", "cells_landcover_classifier.csv")},
        "assumptions": {**assumptions, "canopy_m2_per_tree": per_tree,
                        "method": "dry deposition: velocity x concentration x leaf area, minus resuspension (i-Tree style)"},
        "interpretation": ("Conditional estimates of PM2.5 deposited on leaves under the stated assumptions, not measurements. "
                           "They do not translate into a stated change in ambient concentration or health risk: regional smoke and "
                           "winter weather dominate PM2.5, so greening is mainly a cooling measure with a small air-quality co-benefit."),
    }


# ======================================================================= figures
def figures(b1: dict, test: pd.DataFrame, b2: dict, yearly: pd.DataFrame, fig_dir: Path | None = None) -> None:
    from matplotlib.figure import Figure

    fig_dir = Path(fig_dir or FIG)
    fig_dir.mkdir(parents=True, exist_ok=True)
    train_end = b1["data"].get("train_period_for_holdout", [None, None])[1]
    pat = test[test["station"].str.contains(PATIALA)].sort_values("date")
    if len(pat):
        fig = Figure(figsize=(9, 6))
        ax, ax2 = fig.subplots(2, 1, sharex=True, gridspec_kw={"height_ratios": [3, 1.3]})
        x = pd.to_datetime(pat["date"])
        ax.plot(x, pat["pm25"], "k-", lw=1.8, label="Observed PM2.5 (Patiala)")
        ax.plot(x, pat["pred_gradient_boosting"], "-", color="#1f6b4a", lw=1.4, label=f"Model (trained on days to {train_end})")
        ax.plot(x, pat["pred_fires_zero"], "--", color="#1f6b4a", lw=1.1, label="Model, fire features set to zero")
        if pat["pm25_cams"].notna().any():
            ax.plot(x, pat["pm25_cams"], ":", color="#6a51a3", lw=1.4, label="CAMS global model")
        ax.axhline(UNHEALTHY, color="#c0504d", lw=0.8)
        ax.set(ylabel="PM2.5 (ug/m3)", title=f"Patiala, Oct-Nov 2026 (holdout, data to {pat['date'].max()})")
        ax.legend(fontsize=7.5, loc="upper right")
        ax2.bar(x, pat["fires_upwind_200km"], color="#f4a261", width=0.9)
        ax2.set_ylabel("Upwind fires\nwithin 200 km")
        fig.autofmt_xdate()
        fig.tight_layout()
        fig.savefig(fig_dir / "20_patiala_pm25_fires_2026.png", dpi=150)

    res = b1["leave_one_year_out_vs_cams_same_days"]
    names = [k for k in ("station_month_climatology", "cams_global_model", "linear_ridge",
                         "gradient_boosting_without_fires", "gradient_boosting") if res.get(k, {}).get("mae") is not None]
    fig = Figure(figsize=(8, 4))
    ax = fig.subplots()
    ax.barh([n.replace("_", " ") for n in names], [res[n]["mae"] for n in names],
            color=["#9e9e9e"] * 2 + ["#4f81bd"] * (len(names) - 2))
    ax.invert_yaxis()
    ax.set(xlabel="MAE (ug/m3), Oct-Nov days, each year predicted without its own data",
           title="Daily PM2.5: model vs baselines (burning season, days with CAMS)")
    fig.tight_layout()
    fig.savefig(fig_dir / "21_pm25_model_vs_baselines.png", dpi=150)

    if len(yearly):
        lab = yearly["year"].astype(str)
        fig = Figure(figsize=(8, 4.2))
        ax = fig.subplots()
        ax.bar(lab, yearly["without_fires"], color="#9e9e9e", label="Model with fire features at zero")
        ax.bar(lab, yearly["fire_part"], bottom=yearly["without_fires"], color="#f4a261", label="Modelled fire contribution")
        ax.plot(lab, yearly["observed_pm25"], "ko-", label="Observed mean")
        ax.set(ylabel="Oct-Nov mean PM2.5, CPCB monitors (ug/m3)", title="Modelled fire contribution to burning-season PM2.5, 2018-2026")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(fig_dir / "22_fire_contribution_by_season.png", dpi=150)

        fig = Figure(figsize=(8, 6))
        ax, ax2 = fig.subplots(2, 1, sharex=True)
        ax.bar(lab, yearly["fires_200km"], color="#f4a261")
        ax.set(ylabel="Fires within 200 km\n(per station-day)", title="Fewer crop fires, less smoke? Oct-Nov, CPCB monitors")
        ax2.plot(lab, yearly["observed_pm25"], "ko-", lw=1.6, label="Observed PM2.5")
        ax2.plot(lab, yearly["fire_part"], "o-", color="#c0504d", lw=1.4, label="Modelled fire contribution")
        ax2.plot(lab, yearly["non_fire_pm25"], "s--", color="#4f81bd", lw=1.2, label="Observed minus modelled fire part")
        ax2.set(ylabel="ug/m3 (Oct-Nov mean)")
        ax2.legend(fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, frameon=False)
        fig.tight_layout()
        fig.savefig(fig_dir / "24_fires_vs_smoke_trend.png", dpi=150)

    m = b2["holdout_2026"]
    keys = [k for k in ("persistence_today_over_60", "monthly_climatology", "cams_next_day_over_60",
                        "logistic_regression", "gradient_boosting") if k in m]
    fig = Figure(figsize=(8, 4))
    ax = fig.subplots()
    w = 0.38
    xs = np.arange(len(keys))
    ax.bar(xs - w / 2, [m[k]["hit_rate"] for k in keys], w, label="Hit rate (exceedance days caught)", color="#2e7d32")
    ax.bar(xs + w / 2, [m[k]["false_alarm_ratio"] for k in keys], w, label="False alarm ratio", color="#c0504d")
    ax.set_xticks(xs)
    ax.set_xticklabels([k.replace("_", " ") for k in keys], fontsize=7.5, rotation=12)
    ax.set(ylim=(0, 1), title="Historical next-day exceedance warning (PM2.5 > 60), Oct-Nov 2026")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(fig_dir / "23_smoke_warning_skill.png", dpi=150)


# ======================================================================= runner
def _versions() -> dict:
    out = {"python": platform.python_version(), "platform": platform.platform()}
    for mod in ("numpy", "pandas", "sklearn", "scipy", "xgboost", "shap", "matplotlib"):
        try:
            out[mod] = __import__(mod).__version__
        except Exception:
            out[mod] = None
    return out


def run(output_dir: Path | None = None, air_dir: Path | None = None, decision_dir: Path | None = None,
        overwrite: bool = False, make_figures: bool = True) -> dict:
    out = Path(output_dir or OUT)
    air = Path(air_dir or AIR_DIR)
    dec = Path(decision_dir or out)
    if (out / "air_summary.json").exists() and not overwrite:
        raise SystemExit(f"{out} already holds an air-quality run. Use --output-dir for a new folder, or --overwrite to replace it.")
    out.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc).isoformat()
    raw = pd.read_csv(air / "air_dataset.csv")
    d, audit = prepare(raw)
    fires = load_fires(air)
    coverage = fire_coverage(fires, d)
    zero_days = set(coverage.get("oct_nov_days_without_any_detection_list") or [])
    b1, test, oof = run_b1(d, zero_days)
    b4, yearly = run_b4(oof, fires)
    weather = pd.read_csv(air / "weather_daily.csv")
    b2, test2 = run_b2(d, weather)
    b3 = run_b3(d, dec)
    inputs = sorted(p for p in air.glob("*") if p.is_file()) + sorted((air / "cpcb").glob("*"))
    run_meta = {"run_at_utc": started, "seed": config.SEED, "versions": _versions(),
                "threads": {k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS")},
                "input_hashes": {p.relative_to(air).as_posix(): _sha256(p) for p in inputs},
                "decision_dependency_hashes": b3["depends_on"],
                "decision_run_id": (read_manifest(dec, PART_A_MANIFEST) or {}).get("run_id"),
                "code_sha256": code_fingerprint()}
    summary = {"status": "done", "run": run_meta, "data_audit": audit, "fire_coverage": coverage,
               "b1_drivers": b1, "b2_warning": b2, "b3_trees": b3, "b4_fire_trend": b4}
    from .pipeline import _write_json

    _write_json(out / "air_summary.json", summary)
    keep = ["location_id", "station", "date", "month", "pm25", "pm25_cams", "fires_upwind_200km", "fires_200km",
            "pred_climatology", "pred_gradient_boosting", "pred_fires_zero", "fire_contribution"]
    test[[c for c in keep if c in test]].round(3).to_csv(out / "air_pm25_holdout_2026.csv", index=False)
    warn_cols = ["location_id", "station", "date", "issue_date", "target_date", "pm25", "pm25_next", "unhealthy_next",
                 "prob_gradient_boosting", "prob_logistic", "prob_selected_retrospective", "prob_selected_issue_time",
                 "prob_gradient_boosting_issue_time", "prob_logistic_regression_issue_time"]
    test2[[c for c in warn_cols if c in test2]].round(4).to_csv(out / "air_warning_holdout_2026.csv", index=False)
    yearly.round(3).to_csv(out / "air_burn_season_by_year.csv", index=False)
    if make_figures:
        figures(b1, test, b2, yearly, out / "figures")
    outputs = ["air_summary.json", "air_pm25_holdout_2026.csv", "air_warning_holdout_2026.csv", "air_burn_season_by_year.csv"]
    normalise_line_endings([out / name for name in outputs])
    output_hashes = {name: _sha256(out / name) for name in outputs}
    figs = sorted((out / "figures").glob("2[0-4]_*.png")) if make_figures else []
    manifest = {"part": "B", "run_id": run_id("B", started, output_hashes), **run_meta,
                "finished_at_utc": datetime.now(timezone.utc).isoformat(), "output_hashes": output_hashes,
                "figure_hashes": {f"figures/{p.name}": _sha256(p) for p in figs},
                "hashing": "SHA-256; CSV and JSON are hashed with LF line endings"}
    _write_json(out / PART_B_MANIFEST, manifest)
    normalise_line_endings([out / PART_B_MANIFEST])
    summary["run_id"] = manifest["run_id"]
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.air_models")
    parser.add_argument("--output-dir", type=Path, default=None, help="folder for this run (default: data/ml, the active run)")
    parser.add_argument("--air-dir", type=Path, default=None, help="folder with air_dataset.csv and the raw air files")
    parser.add_argument("--decision-dir", type=Path, default=None,
                        help="folder with the Part A decision outputs used by B3 (default: the output folder)")
    parser.add_argument("--overwrite", action="store_true", help="replace an existing run in the output folder")
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args(argv)
    s = run(args.output_dir, args.air_dir, args.decision_dir, overwrite=args.overwrite, make_figures=not args.no_figures)
    b1, b2 = s["b1_drivers"], s["b2_warning"]
    print(json.dumps({"holdout_mae": {k: v["all"]["mae"] for k, v in b1["holdout_2026"].items()},
                      "forward_chaining": {k: v["all"]["mae"] for k, v in b1["forward_chaining"]["pooled"].items()},
                      "loso": {k: v["mae"] for k, v in b1["leave_stations_out_5fold"].items() if isinstance(v, dict)},
                      "fire_share": b1["fire_contribution_oct_nov"]["share_of_predicted_pm25"],
                      "b2_selected": {k: v["selected"] for k, v in b2["model_selection"].items()},
                      "b2_holdout_f1": {k: v["f1"] for k, v in b2["holdout_2026"].items()}}, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
