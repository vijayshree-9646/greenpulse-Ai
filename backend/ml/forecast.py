"""M4 - next-season NDVI forecasting experiment.

Question: given a cell's history up to year t-1, can a model predict its
Oct-Dec NDVI in year t better than "same as last year" (persistence)?

Two targets:
  * absolute  - NDVI_t
  * relative  - campus-relative NDVI: NDVI_t minus the campus mean of year t.
                Removes campus-wide shifts (e.g. 2024) and asks which cells
                will under- or over-perform the campus. It is NOT a
                year-on-year change.

Protocol (fixed before looking at results):
  * rows = cell x target year; features use only years <= t-1 (no leakage)
  * model selection on target year 2024 (train 2020-2023)
  * final test on 2025 once (refit on 2020-2024)
  * baselines: persistence and historical mean
  * paired bootstrap CI for "model MAE - persistence MAE"
  * spatial-block holdout on 2025 for generalisation to unseen locations; the
    model family and configuration are re-selected inside each fold without the
    held-out blocks, and a block bootstrap gives the interval for its skill
  * these are retrospective predictions of 2025 (hindcasts), not 2026 forecasts
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd
from sklearn.base import clone

from . import config
from .models import explain, metrics, paired_bootstrap_mae, regressor_grid

FIRST_TARGET_YEAR = 2020
VALIDATION_YEAR = 2024
TEST_YEAR = 2025
SPATIAL_BLOCK_M = 150  # 3 x 3 cells
TARGET_DEFINITIONS = {
    "absolute": "Oct-Dec Sentinel-2 NDVI of the cell in the target year",
    "relative": "campus-relative NDVI: the cell's NDVI minus the campus mean of the same year (not a year-on-year change)",
}


def _sen(years, values) -> float:
    pts = [(y, v) for y, v in zip(years, values) if np.isfinite(v)]
    if len(pts) < 3:
        return np.nan
    slopes = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in combinations(pts, 2)]
    return float(np.median(slopes))


def build_rows(s2_pivot: pd.DataFrame, landsat_pivot: pd.DataFrame | None, relative: bool) -> pd.DataFrame:
    s2 = s2_pivot.copy().rename_axis("cell_id")
    ls = landsat_pivot.copy().rename_axis("cell_id") if landsat_pivot is not None else None
    if relative:
        s2 = s2 - s2.mean(axis=0)
        if ls is not None:
            ls = ls - ls.mean(axis=0)
    rows = []
    years = list(s2.columns)
    for t in years:
        if t < FIRST_TARGET_YEAR:
            continue
        hist_years = [y for y in years if y < t]
        hist = s2[hist_years]
        frame = pd.DataFrame(index=s2.index)
        frame["target_year"] = t
        frame["target"] = s2[t]
        frame["s2_lag1"] = s2[t - 1]
        frame["s2_lag2"] = s2[t - 2]
        frame["s2_change_1y"] = s2[t - 1] - s2[t - 2]
        frame["s2_hist_mean"] = hist.mean(axis=1)
        frame["s2_hist_std"] = hist.std(axis=1)
        frame["s2_hist_slope"] = [_sen(hist_years, row) for row in hist.to_numpy()]
        if ls is not None:
            l_hist_years = [y for y in ls.columns if y < t]
            l_hist = ls[l_hist_years]
            frame["landsat_lag1"] = ls[t - 1] if (t - 1) in ls.columns else np.nan
            frame["landsat_hist_mean"] = l_hist.mean(axis=1)
            frame["landsat_hist_slope"] = [_sen(l_hist_years, row) for row in l_hist.to_numpy()]
        frame["persistence"] = frame["s2_lag1"]
        frame["historical_mean"] = frame["s2_hist_mean"]
        rows.append(frame.reset_index())
    return pd.concat(rows, ignore_index=True)


FEATURES_BASE = ["s2_lag1", "s2_lag2", "s2_change_1y", "s2_hist_mean", "s2_hist_std", "s2_hist_slope"]
FEATURES_LANDSAT = ["landsat_lag1", "landsat_hist_mean", "landsat_hist_slope"]


def _fill(train: pd.DataFrame, test: pd.DataFrame, features: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Median-impute using training rows only."""
    med = train[features].median()
    return train[features].fillna(med), test[features].fillna(med)


def _select_and_test(rows: pd.DataFrame, features: list[str], target_name: str = "absolute") -> dict:
    grid = regressor_grid()
    train_sel = rows[rows["target_year"] < VALIDATION_YEAR]
    val = rows[rows["target_year"] == VALIDATION_YEAR]
    train_final = rows[rows["target_year"] < TEST_YEAR]
    test = rows[rows["target_year"] == TEST_YEAR]

    results = {"baselines": {}, "models": {}}
    for name in ("persistence", "historical_mean"):
        results["baselines"][name] = {
            "validation_2024": metrics(val["target"], val[name]),
            "test_2025": metrics(test["target"], test[name]),
        }

    predictions = pd.DataFrame({"cell_id": test["cell_id"].values, "actual": test["target"].values,
                                "persistence": test["persistence"].values,
                                "historical_mean": test["historical_mean"].values})
    fitted = {}
    for name, candidates in grid.items():
        Xs, Xv = _fill(train_sel, val, features)
        scored = []
        for i, est in enumerate(candidates):
            m = clone(est).fit(Xs, train_sel["target"])
            scored.append((metrics(val["target"], m.predict(Xv))["mae"], i))
        best_val_mae, best_i = min(scored)
        Xf, Xt = _fill(train_final, test, features)
        model = clone(candidates[best_i]).fit(Xf, train_final["target"])
        pred = model.predict(Xt)
        predictions[name] = pred
        fitted[name] = (model, Xt)
        results["models"][name] = {
            "chosen_config_index": int(best_i),
            "chosen_params": {k: v for k, v in candidates[best_i].get_params().items()
                              if k in ("max_depth", "min_samples_leaf", "learning_rate", "n_estimators")},
            "validation_2024_mae": float(best_val_mae),
            "test_2025": metrics(test["target"], pred),
            "vs_persistence": paired_bootstrap_mae(test["target"], pred, test["persistence"]),
        }

    best = min(results["models"], key=lambda k: results["models"][k]["validation_2024_mae"])
    results["best_model_by_validation"] = best
    model, Xt = fitted[best]
    results["best_model_explanation"] = explain(
        model, Xt, test["target"],
        plot_name=f"13_forecast_shap_{target_name}.png",
        plot_title=f"SHAP - {best} ({target_name} NDVI, 2025 test)")
    persistence_mae = results["baselines"]["persistence"]["test_2025"]["mae"]
    best_mae = results["models"][best]["test_2025"]["mae"]
    results["best_model_skill_vs_persistence"] = float(1 - best_mae / persistence_mae) if persistence_mae else None
    results["gate_passed"] = bool(results["models"][best]["vs_persistence"]["a_better_with_95pct_confidence"])
    return results, predictions, fitted[best][0]


def _blocks(rows: pd.DataFrame, coords: pd.DataFrame) -> np.ndarray:
    xy = coords.reindex(rows["cell_id"])
    return (np.floor(xy["x_m"].to_numpy() / SPATIAL_BLOCK_M).astype(int) * 100000
            + np.floor(xy["y_m"].to_numpy() / SPATIAL_BLOCK_M).astype(int))


def block_bootstrap_mae_difference(y, pred_a, pred_b, blocks, runs: int = 2000, seed: int = config.SEED) -> dict:
    """MAE(a) - MAE(b) with a 95% interval from resampling whole spatial blocks (neighbouring cells are not independent)."""
    y, a, b = (np.asarray(v, float) for v in (y, pred_a, pred_b))
    blocks = np.asarray(blocks)
    ea, eb = np.abs(a - y), np.abs(b - y)
    ids = np.unique(blocks)
    members = [np.flatnonzero(blocks == g) for g in ids]
    rng = np.random.default_rng(seed)
    diffs = np.empty(runs)
    for i in range(runs):
        idx = np.concatenate([members[j] for j in rng.integers(0, len(ids), len(ids))])
        diffs[i] = ea[idx].mean() - eb[idx].mean()
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {"mae_difference": float(ea.mean() - eb.mean()), "ci95": [float(lo), float(hi)], "blocks": int(len(ids)),
            "a_better_with_95pct_confidence": bool(hi < 0), "b_better_with_95pct_confidence": bool(lo > 0)}


def _select_on_validation(train_sel: pd.DataFrame, val: pd.DataFrame, features: list[str]) -> tuple[str, int, float]:
    """Pick the family and configuration with the lowest 2024 validation MAE (used inside spatial folds)."""
    best = None
    Xs, Xv = _fill(train_sel, val, features)
    for name, candidates in regressor_grid().items():
        for i, est in enumerate(candidates):
            mae = metrics(val["target"], clone(est).fit(Xs, train_sel["target"]).predict(Xv))["mae"]
            if best is None or mae < best[2]:
                best = (name, i, mae)
    return best


def _spatial_holdout_reselected(rows: pd.DataFrame, features: list[str], coords: pd.DataFrame) -> dict:
    """Unseen-location test with no information from the held-out blocks anywhere in training or selection."""
    from sklearn.model_selection import GroupKFold

    rows = rows.assign(block=_blocks(rows, coords))
    test_rows = rows[rows["target_year"] == TEST_YEAR]
    preds = pd.Series(np.nan, index=test_rows.index)
    chosen = []
    for _, test_idx in GroupKFold(n_splits=5).split(test_rows, groups=test_rows["block"]):
        held = set(test_rows.iloc[test_idx]["block"])
        keep = rows[~rows["block"].isin(held)]
        name, i, _ = _select_on_validation(keep[keep["target_year"] < VALIDATION_YEAR],
                                           keep[keep["target_year"] == VALIDATION_YEAR], features)
        train = keep[keep["target_year"] < TEST_YEAR]
        test = test_rows.iloc[test_idx]
        Xtr, Xte = _fill(train, test, features)
        preds.loc[test.index] = clone(regressor_grid()[name][i]).fit(Xtr, train["target"]).predict(Xte)
        chosen.append({"model": name, "config_index": int(i)})
    y, pers, blocks = test_rows["target"], test_rows["persistence"], test_rows["block"]
    return {"selection": "family and configuration re-selected in every fold on 2024 validation rows of the training blocks only",
            "block_size_m": SPATIAL_BLOCK_M, "folds": 5, "chosen_per_fold": chosen,
            "model_mae": metrics(y, preds)["mae"], "persistence_mae": metrics(y, pers)["mae"],
            "vs_persistence_block_bootstrap": block_bootstrap_mae_difference(y, preds, pers, blocks)}


def _spatial_holdout(rows: pd.DataFrame, features: list[str], coords: pd.DataFrame, model_name: str,
                     config_index: int = 0) -> dict:
    """Train on 2020-2024 rows of some blocks, test on 2025 rows of held-out blocks.

    Uses the same configuration that was selected on the 2024 validation year (``config_index``).
    """
    from sklearn.model_selection import GroupKFold

    candidates = regressor_grid()[model_name]
    config_index = min(max(int(config_index), 0), len(candidates) - 1)
    est = candidates[config_index]
    rows = rows.assign(block=_blocks(rows, coords))
    test_rows = rows[rows["target_year"] == TEST_YEAR]
    maes, pers = [], []
    for train_idx, test_idx in GroupKFold(n_splits=5).split(test_rows, groups=test_rows["block"]):
        test_blocks = set(test_rows.iloc[test_idx]["block"])
        train = rows[(rows["target_year"] < TEST_YEAR) & (~rows["block"].isin(test_blocks))]
        test = test_rows.iloc[test_idx]
        Xtr, Xte = _fill(train, test, features)
        pred = clone(est).fit(Xtr, train["target"]).predict(Xte)
        maes.append(metrics(test["target"], pred)["mae"])
        pers.append(metrics(test["target"], test["persistence"])["mae"])
    return {"model": model_name, "config_index": int(config_index), "block_size_m": SPATIAL_BLOCK_M, "folds": 5,
            "model_mae_mean": float(np.mean(maes)), "persistence_mae_mean": float(np.mean(pers)),
            "note": "configuration chosen on 2024 rows of all cells, so held-out blocks informed the choice (reference only)"}


def run_forecast(master: pd.DataFrame, sentinel2: pd.DataFrame, landsat: pd.DataFrame | None) -> tuple[dict, pd.DataFrame]:
    included = master.loc[master["included"], "cell_id"]
    s2_pivot = (sentinel2[sentinel2["cell_id"].isin(included)]
                .pivot(index="cell_id", columns="year", values="mean_ndvi").sort_index(axis=1))
    l_pivot = None
    features = FEATURES_BASE
    if landsat is not None:
        l_pivot = (landsat[landsat["cell_id"].isin(included)]
                   .pivot(index="cell_id", columns="year", values="mean_ndvi_landsat").sort_index(axis=1))
        features = FEATURES_BASE + FEATURES_LANDSAT

    # Approximate metric coordinates for spatial blocks (equirectangular, fine at campus scale).
    m = master.set_index("cell_id")
    lat0 = np.deg2rad(m["centroid_latitude"].mean())
    coords = pd.DataFrame({
        "x_m": m["centroid_longitude"] * 111_320 * np.cos(lat0),
        "y_m": m["centroid_latitude"] * 110_540,
    })

    summary = {
        "protocol": {
            "target_years": list(range(FIRST_TARGET_YEAR, TEST_YEAR + 1)),
            "model_selection_year": VALIDATION_YEAR,
            "final_test_year": TEST_YEAR,
            "features": features,
            "leakage_rule": "features for target year t use only data from years <= t-1",
            "imputation": "median of the training rows only",
            "targets": TARGET_DEFINITIONS,
            "nature": "retrospective prediction of 2025 (hindcast), not a forecast of 2026",
        }
    }
    all_preds = []
    for target in ("absolute", "relative"):
        rows = build_rows(s2_pivot, l_pivot, relative=(target == "relative"))
        result, preds, _ = _select_and_test(rows, features, target)
        result["rows"] = {"train_for_test": int((rows["target_year"] < TEST_YEAR).sum()),
                          "test": int((rows["target_year"] == TEST_YEAR).sum())}
        best = result["best_model_by_validation"]
        result["spatial_holdout"] = _spatial_holdout(rows, features, coords, best,
                                                     result["models"][best]["chosen_config_index"])
        result["spatial_holdout_reselected"] = _spatial_holdout_reselected(rows, features, coords)
        test = rows[rows["target_year"] == TEST_YEAR]
        result["vs_persistence_block_bootstrap"] = block_bootstrap_mae_difference(
            test["target"], preds[best].to_numpy(), test["persistence"], _blocks(test, coords))
        summary[target] = result
        all_preds.append(preds.assign(target=target))
    return summary, pd.concat(all_preds, ignore_index=True)
