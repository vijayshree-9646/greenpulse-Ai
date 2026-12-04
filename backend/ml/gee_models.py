"""Models that run on the new Earth Engine exports (gee/*.js -> backend/data/raw/gee/).

  M5  land-cover classifier retrained locally (RF / gradient boosting / XGBoost
      vs logistic baseline), compared with Dynamic World and ESA WorldCover
  M6  heat-island model: predict summer land surface temperature (LST) from
      vegetation / built-up features with spatial-block cross-validation, plus
      a cooling estimate per +0.1 NDVI (city regression and campus panel with
      cell and year fixed effects)
  M1b monthly NDVI: seasonal Kendall trend per cell and a month-by-month
      explanation of the 2024 campus-wide drop

Each module runs only when its export file exists; otherwise it reports
"waiting for export" so the pipeline never fails because of a missing file.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import clone
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import cohen_kappa_score, confusion_matrix, f1_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import config
from .models import HAS_XGBOOST, explain, metrics, regressor_grid
from .trends import sen_slope

GEE_DIR = config.RAW_DIR / "gee"
CLASS_NAMES = ["tree", "grass", "crop", "built", "road", "bare", "water"]
LANDCOVER_FEATURES = [
    "B2", "B3", "B4", "B5", "B6", "B7", "B8", "B8A", "B11", "B12", "NDVI", "NDBI", "MNDWI", "EVI", "SAVI",
    "NDVI_p10", "NDVI_p50", "NDVI_p90", "NDVI_amp", "B8_contrast", "B8_var", "B8_ent", "VV", "VH",
]
HEAT_FEATURES = ["ndvi", "ndbi", "mndwi", "dw_trees", "dw_grass", "dw_crops", "dw_built", "dw_bare", "dw_water", "elevation_m"]
HEAT_BLOCK_DEG = 0.01   # ~1 km spatial blocks for city cross-validation
# Earth Engine exports read by the models in this file (newest match per pattern is used).
GEE_INPUT_PATTERNS = (
    "gp_landcover_samples_*.csv", "gp_landcover_metrics_*.csv", "gp_cells_landcover_rf_*.csv",
    "gp_city_lst_sample_*.csv", "gp_cells_lst_summer_*.csv", "gp_cells_monthly_ndvi_*.csv",
)
MIN_CLEAR_OBS = 2


def _find(gee_dir: Path, pattern: str) -> Path | None:
    files = sorted(gee_dir.glob(pattern))
    return files[-1] if files else None


def _write(path: Path, payload: dict) -> None:
    from .pipeline import _jsonable

    path.write_text(json.dumps(_jsonable(payload), indent=2), encoding="utf-8")


# ======================================================================= M5
def select_landcover_model(train: pd.DataFrame, features: list[str], candidates: dict, label_map: dict,
                           inverse: np.ndarray, n_splits: int = 5) -> dict:
    """Choose the land-cover model using the training samples only.

    Spatial grouped K-fold over the training blocks (``block_id``); every candidate, including logistic regression,
    is refitted inside each fold (scaling is part of the pipeline, so it is fitted on the fold's training rows).
    Rule: highest mean macro-F1 across folds; ties go to the earlier (simpler) candidate. The test split is never
    read here, so changing test labels cannot change the choice.
    """
    groups = train["block_id"]
    folds = min(n_splits, int(groups.nunique()))
    scores: dict[str, dict] = {}
    if folds >= 2:
        splits = list(GroupKFold(n_splits=folds).split(train, groups=groups))
        for name, est in candidates.items():
            f1s, accs = [], []
            for tr, te in splits:
                m = clone(est).fit(train.iloc[tr][features], train.iloc[tr]["class"].map(label_map))
                pred = inverse[m.predict(train.iloc[te][features]).astype(int)]
                truth = train.iloc[te]["class"].to_numpy()
                f1s.append(float(f1_score(truth, pred, average="macro")))
                accs.append(float((pred == truth).mean()))
            scores[name] = {"macro_f1_folds": f1s, "macro_f1_mean": float(np.mean(f1s)), "macro_f1_std": float(np.std(f1s)),
                            "accuracy_folds": accs, "accuracy_mean": float(np.mean(accs))}
        order = list(candidates)
        selected = max(order, key=lambda k: (round(scores[k]["macro_f1_mean"], 6), -order.index(k)))
    else:
        selected = next(iter(candidates))
    return {"selected": selected, "scores": scores, "folds": folds,
            "rule": "highest mean macro-F1 in spatial grouped cross-validation on the training samples only (all candidates, incl. logistic regression)"}


def run_landcover(samples_path: Path, metrics_path: Path | None, cells_path: Path | None,
                  master: pd.DataFrame, output_dir: Path) -> dict:
    df = pd.read_csv(samples_path)
    # Use every feature band the Earth Engine export carries (v1 = 24 bands, v2 adds seasonal,
    # radar and neighbourhood bands); metadata columns are never features.
    meta = {"lon", "lat", "class", "split", "block_id", "system:index", ".geo"}
    features = [f for f in LANDCOVER_FEATURES if f in df.columns] + \
        [c for c in df.columns if c not in meta and c not in LANDCOVER_FEATURES and pd.api.types.is_numeric_dtype(df[c])]
    df = df.dropna(subset=features + ["class"])
    df["class"] = df["class"].astype(int)
    train, test = df[df["split"] == "train"], df[df["split"] == "test"]
    present = sorted(df["class"].unique())

    candidates = {
        "logistic_regression_baseline": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=1.0)),
        "random_forest": RandomForestClassifier(n_estimators=500, min_samples_leaf=1, random_state=config.SEED, n_jobs=-1),
        "hist_gradient_boosting": HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=config.SEED),
    }
    if HAS_XGBOOST:
        from xgboost import XGBClassifier

        candidates["xgboost"] = XGBClassifier(n_estimators=400, max_depth=5, learning_rate=0.05, subsample=0.8,
                                              colsample_bytree=0.8, random_state=config.SEED, n_jobs=-1)

    # XGBoost needs consecutive labels 0..k-1
    label_map = {c: i for i, c in enumerate(present)}
    inverse = np.array(present)

    selection = select_landcover_model(train, features, candidates, label_map, inverse)
    results, fitted = {}, {}
    for name, est in candidates.items():
        model = clone(est).fit(train[features], train["class"].map(label_map))
        pred = inverse[model.predict(test[features]).astype(int)]
        # Spatial block CV over all samples for a stability estimate
        cv_scores = []  # historical stability estimate: folds mix training and test samples (not used for selection)
        groups = df["block_id"]
        n_splits = min(5, groups.nunique())
        if n_splits >= 2:
            for tr, te in GroupKFold(n_splits=n_splits).split(df, groups=groups):
                m = clone(est).fit(df.iloc[tr][features], df.iloc[tr]["class"].map(label_map))
                p = inverse[m.predict(df.iloc[te][features]).astype(int)]
                cv_scores.append(float((p == df.iloc[te]["class"]).mean()))
        merge = {4: 3}  # road -> built, the scheme Dynamic World / WorldCover can be compared on
        truth_m, pred_m = test["class"].replace(merge), pd.Series(pred, index=test.index).replace(merge)
        results[name] = {
            "test_overall_accuracy": float((pred == test["class"]).mean()),
            "test_overall_accuracy_merged6": float((pred_m == truth_m).mean()),
            "test_kappa_merged6": float(cohen_kappa_score(truth_m, pred_m)),
            "test_kappa": float(cohen_kappa_score(test["class"], pred)),
            "test_macro_f1": float(f1_score(test["class"], pred, average="macro")),
            "test_f1_per_class": {CLASS_NAMES[c]: float(f) for c, f in
                                  zip(present, f1_score(test["class"], pred, labels=present, average=None))},
            "confusion_matrix": confusion_matrix(test["class"], pred, labels=present).tolist(),
            "spatial_block_cv_accuracy_mean": float(np.mean(cv_scores)) if cv_scores else None,
            "spatial_block_cv_accuracy_std": float(np.std(cv_scores)) if cv_scores else None,
            "spatial_block_cv_uses_test_samples": True,
            "train_spatial_cv": selection["scores"].get(name),
        }
        fitted[name] = model

    best = selection["selected"]
    legacy = max((k for k in results if k != "logistic_regression_baseline"), key=lambda k: results[k]["test_macro_f1"])
    summary = {
        "status": "done",
        "samples": int(len(df)), "train": int(len(train)), "test": int(len(test)),
        "samples_per_class": {CLASS_NAMES[c]: int(n) for c, n in df["class"].value_counts().sort_index().items()},
        "features": features,
        "class_order": [CLASS_NAMES[c] for c in present],
        "models": results,
        "best_model": best,
        "model_selection": {
            "rule": selection["rule"], "selected": best, "folds": selection["folds"], "groups": "block_id (spatial blocks)",
            "candidates": list(candidates), "fold_scores": selection["scores"],
            "holdout_previously_inspected": True,
            "holdout_note": ("The 243 test points were already used to choose a model in earlier runs, so the test score of "
                             "the selected model is a re-used holdout, not a new untouched test."),
            "legacy_selection_by_test_macro_f1": legacy,
        },
        "cell_predictions_source": ("Earth Engine random forest (gee/01_landcover_classifier.js, export gp_cells_landcover_rf_*.csv); "
                                    "the Python models above are evaluated on sample points only and are not applied to the cells."),
    }
    # Importance (permutation on test, accuracy-based)
    from sklearn.inspection import permutation_importance

    perm = permutation_importance(fitted[best], test[features], test["class"].map(label_map), n_repeats=10,
                                  random_state=config.SEED, scoring="accuracy")
    summary["best_model_permutation_importance"] = {
        f: float(v) for f, v in sorted(zip(features, perm.importances_mean), key=lambda t: -t[1])
    }

    # SHAP for the best tree model (when shap is installed, e.g. on Colab): which features drive each class.
    from .models import HAS_SHAP

    fig_dir = getattr(config, "FIGURE_DIR", None)
    if HAS_SHAP and fig_dir is not None:
        try:
            import shap

            from .models import headless_pyplot

            plt = headless_pyplot()
            sample = test[features]
            values = shap.TreeExplainer(fitted[best]).shap_values(sample)
            if isinstance(values, np.ndarray) and values.ndim == 3:  # (rows, features, classes)
                values = [values[:, :, k] for k in range(values.shape[2])]
            if isinstance(values, list):
                summary["shap_mean_abs"] = {f: float(v) for f, v in sorted(
                    zip(features, np.mean([np.abs(v).mean(axis=0) for v in values], axis=0)), key=lambda t: -t[1])}
                Path(fig_dir).mkdir(parents=True, exist_ok=True)
                shap.summary_plot(values, sample, plot_type="bar", class_names=[CLASS_NAMES[c] for c in present],
                                  max_display=15, show=False)
                fig = plt.gcf()
                fig.suptitle(f"SHAP - land-cover classifier ({best.replace('_', ' ')})", fontsize=11)
                fig.tight_layout()
                fig.savefig(Path(fig_dir) / "19_landcover_shap.png", dpi=150, bbox_inches="tight")
                plt.close(fig)
                summary["shap_figure"] = "19_landcover_shap.png"
        except Exception as exc:  # explanation must never break a run
            summary["shap_error"] = str(exc)

    if metrics_path is not None:
        gee_metrics = pd.read_csv(metrics_path)
        summary["earth_engine_metrics"] = gee_metrics.drop(columns=[c for c in ("system:index", ".geo") if c in gee_metrics]).to_dict(orient="records")

    if cells_path is not None:
        cells = pd.read_csv(cells_path)
        cells["cell_id"] = cells["cell_id"].astype(str).str.strip()
        pct = [f"{n}_pct" for n in CLASS_NAMES if f"{n}_pct" in cells]
        cells["plantable_pct"] = cells.get("grass_pct", 0) + cells.get("bare_pct", 0)
        cells = cells.merge(master[["cell_id", "zone_id", "included", "built_up_percent", "tree_percent"]],
                            on="cell_id", how="left", suffixes=("", "_dynamic_world"))
        cells.to_csv(output_dir / "cells_landcover_classifier.csv", index=False)
        inc = cells[cells["included"] == True]  # noqa: E712
        summary["campus_cells"] = {
            "cells": int(len(cells)),
            "mean_class_pct": {c: float(inc[c].mean()) for c in pct},
            "cells_with_plantable_area_over_10pct": int((inc["plantable_pct"] > 10).sum()),
            "dynamic_world_cells_exactly_100_built": int((inc["built_up_percent"] == 100).sum()),
            "classifier_cells_over_90_built_or_road": int(((inc.get("built_pct", 0) + inc.get("road_pct", 0)) > 90).sum()),
        }
    return summary


# ======================================================================= M6
def _ols(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    A = np.c_[np.ones(len(X)), X]
    return np.linalg.lstsq(A, y, rcond=None)[0]


def _block_bootstrap_coef(df: pd.DataFrame, cols: list[str], target: str, blocks: pd.Series, runs: int = 500) -> list[float]:
    rng = np.random.default_rng(config.SEED)
    unique = blocks.unique()
    coefs = []
    for _ in range(runs):
        pick = rng.choice(unique, size=len(unique), replace=True)
        sample = pd.concat([df[blocks == b] for b in pick])
        coefs.append(_ols(sample[cols].to_numpy(), sample[target].to_numpy())[1])
    return [float(np.percentile(coefs, 2.5)), float(np.percentile(coefs, 97.5))]


def run_heat_city(sample_path: Path) -> dict:
    df = pd.read_csv(sample_path)
    if "clear_obs" in df:
        df = df[df["clear_obs"] >= MIN_CLEAR_OBS]
    features = [f for f in HEAT_FEATURES if f in df.columns]
    df = df.dropna(subset=features + ["lst_c", "lon", "lat"]).reset_index(drop=True)
    blocks = (np.floor(df["lon"] / HEAT_BLOCK_DEG).astype(int) * 100000 + np.floor(df["lat"] / HEAT_BLOCK_DEG).astype(int))
    grid = regressor_grid()
    # One fixed, reasonable configuration per family (no tuning on the CV folds).
    pick = {"ridge": 0, "random_forest": 4, "hist_gradient_boosting": 3, "xgboost": 1}
    models = {name: cands[min(pick.get(name, 0), len(cands) - 1)] for name, cands in grid.items()}

    cv = {name: [] for name in list(models) + ["mean_baseline", "ndvi_only_linear"]}
    oof = {name: np.full(len(df), np.nan) for name in models}
    for tr, te in GroupKFold(n_splits=5).split(df, groups=blocks):
        trd, ted = df.iloc[tr], df.iloc[te]
        cv["mean_baseline"].append(metrics(ted["lst_c"], np.full(len(ted), trd["lst_c"].mean())))
        b = _ols(trd[["ndvi"]].to_numpy(), trd["lst_c"].to_numpy())
        cv["ndvi_only_linear"].append(metrics(ted["lst_c"], b[0] + b[1] * ted["ndvi"]))
        for name, est in models.items():
            pred = clone(est).fit(trd[features], trd["lst_c"]).predict(ted[features])
            oof[name][te] = pred
            cv[name].append(metrics(ted["lst_c"], pred))
    cv_summary = {
        name: {k: float(np.mean([f[k] for f in folds])) for k in ("mae", "rmse", "r2")}
        for name, folds in cv.items()
    }
    best = min(models, key=lambda n: cv_summary[n]["mae"])
    final = clone(models[best]).fit(df[features], df["lst_c"])

    # Model-based cooling: predicted LST change if NDVI rises by 0.1 everywhere, other features fixed.
    bumped = df[features].copy()
    bumped["ndvi"] = bumped["ndvi"] + 0.1
    model_cooling = float((final.predict(bumped) - final.predict(df[features])).mean())

    # Interpretable regression with spatial-block bootstrap CI.
    reg_cols = [c for c in ("ndvi", "ndbi", "mndwi", "elevation_m") if c in df]
    beta = _ols(df[reg_cols].to_numpy(), df["lst_c"].to_numpy())
    ci = _block_bootstrap_coef(df, reg_cols, "lst_c", blocks)
    corr = stats.pearsonr(df["ndvi"], df["lst_c"])
    simple = _ols(df[["ndvi"]].to_numpy(), df["lst_c"].to_numpy())
    simple_ci = _block_bootstrap_coef(df, ["ndvi"], "lst_c", blocks)
    return {
        "status": "done",
        "points": int(len(df)),
        "spatial_blocks": int(blocks.nunique()),
        "features": features,
        "cv_spatial_block_5fold": cv_summary,
        "best_model": best,
        "best_model_explanation": explain(final, df[features].iloc[:2000], df["lst_c"].iloc[:2000],
                                          plot_name="14_heat_shap_city.png",
                                          plot_title=f"SHAP - {best} (summer land surface temperature)"),
        "ndvi_lst_pearson_r": float(corr.statistic), "ndvi_lst_p": float(corr.pvalue),
        "regression": {
            "columns": reg_cols,
            "ndvi_coefficient_c_per_unit": float(beta[1]),
            "cooling_c_per_0_1_ndvi": float(beta[1] * 0.1),
            "cooling_ci95_c_per_0_1_ndvi": [ci[0] * 0.1, ci[1] * 0.1],
        },
        "simple_regression_ndvi_only": {
            "cooling_c_per_0_1_ndvi": float(simple[1] * 0.1),
            "cooling_ci95_c_per_0_1_ndvi": [simple_ci[0] * 0.1, simple_ci[1] * 0.1],
            "note": "Total association: greener places are also less built-up, so this includes the built-up effect.",
        },
        "ndvi_ndbi_correlation": float(np.corrcoef(df["ndvi"], df["ndbi"])[0, 1]),
        "model_based_cooling_c_per_0_1_ndvi": model_cooling,
        "caveat": "Associational, not causal. NDVI and NDBI are correlated, so 'NDVI +0.1 with NDBI fixed' is a model scenario.",
    }


def _two_way_demean(df: pd.DataFrame, cols: list[str], a: str, b: str, iters: int = 50) -> pd.DataFrame:
    out = df[cols].astype(float).copy()
    for _ in range(iters):
        out = out - out.groupby(df[a]).transform("mean")
        out = out - out.groupby(df[b]).transform("mean")
    return out


def run_heat_cells(cells_path: Path, master: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    df = pd.read_csv(cells_path)
    df["cell_id"] = df["cell_id"].astype(str).str.strip()
    df = df.merge(master[["cell_id", "zone_id", "included"]], on="cell_id", how="inner")
    df = df[(df["included"] == True) & (df["clear_obs"] >= 1)].dropna(subset=["lst_c", "ndvi"])  # noqa: E712
    # Panel with cell and year fixed effects: does a cell get hotter in years when it is less green?
    dm = _two_way_demean(df, ["lst_c", "ndvi"], "cell_id", "year")
    slope = _ols(dm[["ndvi"]].to_numpy(), dm["lst_c"].to_numpy())[1]
    rng = np.random.default_rng(config.SEED)
    cells = df["cell_id"].unique()
    groups = {c: g for c, g in df.groupby("cell_id")}
    boots = []
    for _ in range(200):
        pick = rng.choice(cells, size=len(cells), replace=True)
        s = pd.concat([groups[c].assign(cell_id=f"{c}#{i}") for i, c in enumerate(pick)])
        d = _two_way_demean(s, ["lst_c", "ndvi"], "cell_id", "year", iters=20)
        boots.append(_ols(d[["ndvi"]].to_numpy(), d["lst_c"].to_numpy())[1])
    per_cell = df.groupby(["cell_id", "zone_id"]).agg(lst_mean=("lst_c", "mean"), ndvi_mean=("ndvi", "mean")).reset_index()
    trend = pd.Series({c: sen_slope(g["year"], g["lst_c"])[0] for c, g in df.groupby("cell_id")},
                      name="lst_sen_slope_c_per_year")
    per_cell = per_cell.merge(trend.rename_axis("cell_id").reset_index(), on="cell_id")
    cross = stats.pearsonr(per_cell["ndvi_mean"], per_cell["lst_mean"])
    by_year = df.groupby("year")["lst_c"].mean()
    summary = {
        "status": "done",
        "cells": int(df["cell_id"].nunique()),
        "years": [int(y) for y in sorted(df["year"].unique())],
        "campus_mean_lst_by_year": {int(k): float(v) for k, v in by_year.items()},
        "campus_lst_sen_slope_c_per_year": float(sen_slope(by_year.index, by_year.values)[0]),
        "cross_section_ndvi_lst_r": float(cross.statistic), "cross_section_p": float(cross.pvalue),
        "panel_fixed_effects": {
            "lst_change_c_per_0_1_ndvi": float(slope * 0.1),
            "ci95_cell_bootstrap": [float(np.percentile(boots, 2.5) * 0.1), float(np.percentile(boots, 97.5) * 0.1)],
            "note": "Two-way fixed effects (cell and year): uses within-cell changes over time and removes campus-wide weather by year.",
        },
        "zone_mean_lst": per_cell.groupby("zone_id")["lst_mean"].mean().round(3).to_dict(),
        "caveat": "Landsat thermal is 100 m native; 50 m cell values are smoothed.",
    }
    return summary, per_cell


# ======================================================================= M1b
def _mk_s_var(x: np.ndarray) -> tuple[float, float]:
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 2:
        return 0.0, 0.0
    s = float(sum(np.sign(x[j] - x[i]) for i in range(n) for j in range(i + 1, n)))
    _, t = np.unique(x, return_counts=True)
    var = (n * (n - 1) * (2 * n + 5) - sum(c * (c - 1) * (2 * c + 5) for c in t if c > 1)) / 18.0
    return s, var


def seasonal_kendall(frame: pd.DataFrame) -> dict:
    """frame: rows=year, columns=month. Hirsch seasonal Kendall test + seasonal Sen slope."""
    s_tot, v_tot, slopes = 0.0, 0.0, []
    for month in frame.columns:
        series = frame[month]
        s, v = _mk_s_var(series.to_numpy(dtype=float))
        s_tot += s
        v_tot += v
        valid = series.dropna()
        for i in range(len(valid)):
            for j in range(i + 1, len(valid)):
                slopes.append((valid.iloc[j] - valid.iloc[i]) / (valid.index[j] - valid.index[i]))
    if v_tot <= 0:
        return {"z": np.nan, "p": np.nan, "sen_slope_per_year": np.nan}
    z = (s_tot - np.sign(s_tot)) / np.sqrt(v_tot) if s_tot != 0 else 0.0
    return {"z": float(z), "p": float(2 * (1 - stats.norm.cdf(abs(z)))), "sen_slope_per_year": float(np.median(slopes)) if slopes else np.nan}


def run_monthly(monthly_path: Path, master: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    df = pd.read_csv(monthly_path)
    df["cell_id"] = df["cell_id"].astype(str).str.strip()
    df = df.merge(master[["cell_id", "zone_id", "included"]], on="cell_id", how="inner")
    df = df[(df["included"] == True) & (df["valid_fraction"] >= 0.5)].dropna(subset=["ndvi"])  # noqa: E712
    rows = []
    for cell, g in df.groupby("cell_id"):
        table = g.pivot_table(index="year", columns="month", values="ndvi")
        res = seasonal_kendall(table)
        rows.append({"cell_id": cell, "zone_id": g["zone_id"].iloc[0], "months_observed": int(len(g)),
                     "seasonal_kendall_z": res["z"], "seasonal_kendall_p": res["p"],
                     "seasonal_sen_slope": res["sen_slope_per_year"]})
    cells = pd.DataFrame(rows)
    cells["trend"] = np.where(cells["seasonal_kendall_p"] < config.TREND_ALPHA,
                              np.where(cells["seasonal_sen_slope"] < 0, "significant decline", "significant increase"),
                              "no significant trend")
    from .trends import benjamini_hochberg

    cells["seasonal_kendall_q"] = benjamini_hochberg(cells["seasonal_kendall_p"].to_numpy())

    # Robustness 1: relative to the campus mean of the same month (removes shared shocks such as 2024).
    # Robustness 2: 2019-2023 only (before the 2024 campus-wide drop).
    df = df.assign(ndvi_rel=df["ndvi"] - df.groupby(["year", "month"])["ndvi"].transform("mean"))
    robust = []
    for cell, g in df.groupby("cell_id"):
        rel = seasonal_kendall(g.pivot_table(index="year", columns="month", values="ndvi_rel"))
        pre = seasonal_kendall(g[g["year"] <= 2023].pivot_table(index="year", columns="month", values="ndvi"))
        robust.append({"cell_id": cell, "relative_p": rel["p"], "relative_slope": rel["sen_slope_per_year"],
                       "pre2024_p": pre["p"], "pre2024_slope": pre["sen_slope_per_year"]})
    cells = cells.merge(pd.DataFrame(robust), on="cell_id", how="left")

    def _count(p, slope):
        sig = cells[p] < config.TREND_ALPHA
        return {"decline": int((sig & (cells[slope] < 0)).sum()), "increase": int((sig & (cells[slope] > 0)).sum())}
    clim = df.groupby(["year", "month"])["ndvi"].mean().unstack()
    climatology = clim.drop(index=[y for y in (2024,) if y in clim.index]).mean()
    anomaly_2024 = (clim.loc[2024] - climatology) if 2024 in clim.index else pd.Series(dtype=float)
    summary = {
        "status": "done",
        "cells": int(len(cells)),
        "months_per_cell_median": float(cells["months_observed"].median()),
        "trend_counts": cells["trend"].value_counts().to_dict(),
        "fdr_significant_decline": int(((cells["seasonal_kendall_q"] < config.TREND_ALPHA) & (cells["seasonal_sen_slope"] < 0)).sum()),
        "fdr_significant_increase": int(((cells["seasonal_kendall_q"] < config.TREND_ALPHA) & (cells["seasonal_sen_slope"] > 0)).sum()),
        "robustness": {
            "relative_to_campus_month_mean": _count("relative_p", "relative_slope"),
            "pre_2024_only_2019_2023": _count("pre2024_p", "pre2024_slope"),
            "note": ("Seasonal Kendall treats months as independent; serial correlation can overstate significance. "
                     "Compare with the relative and pre-2024 variants before quoting counts."),
        },
        "campus_monthly_climatology": {int(k): float(v) for k, v in climatology.items()},
        "anomaly_2024_by_month": {int(k): float(v) for k, v in anomaly_2024.items()},
    }
    return summary, cells


# ======================================================================= figures
def _gee_figures(output_dir: Path, gee_dir: Path, heat: dict, monthly: dict | None) -> None:
    from matplotlib.figure import Figure

    fig_dir = output_dir / "figures"
    fig_dir.mkdir(exist_ok=True)
    city = _find(gee_dir, "gp_city_lst_sample_*.csv")
    if city and "city" in heat:
        df = pd.read_csv(city)
        df = df[df.get("clear_obs", MIN_CLEAR_OBS) >= MIN_CLEAR_OBS]
        fig = Figure(figsize=(6.5, 4.5))
        ax = fig.subplots()
        sc = ax.scatter(df["ndvi"], df["lst_c"], c=df["ndbi"], cmap="coolwarm", s=6, alpha=0.6)
        b = _ols(df[["ndvi"]].to_numpy(), df["lst_c"].to_numpy())
        xs = np.linspace(df["ndvi"].min(), df["ndvi"].max(), 50)
        ax.plot(xs, b[0] + b[1] * xs, "k-", lw=1.5)
        fig.colorbar(sc, ax=ax, label="NDBI (built-up index)")
        ax.set(xlabel="NDVI", ylabel="Summer land surface temperature (C)",
               title=f"Patiala, Apr-Jun 2023-2025 (r = {heat['city']['ndvi_lst_pearson_r']:.2f})")
        fig.tight_layout()
        fig.savefig(fig_dir / "10_city_ndvi_vs_lst.png", dpi=150)
    if "city" in heat:
        cv = heat["city"]["cv_spatial_block_5fold"]
        fig = Figure(figsize=(6.5, 3.8))
        ax = fig.subplots()
        names = list(cv)
        ax.barh(names, [cv[n]["mae"] for n in names],
                color=["#9e9e9e" if n in ("mean_baseline", "ndvi_only_linear") else "#c0504d" for n in names])
        ax.invert_yaxis()
        ax.set(xlabel="MAE (C), 5-fold spatial-block CV", title="Land surface temperature model vs baselines")
        fig.tight_layout()
        fig.savefig(fig_dir / "11_heat_model_cv.png", dpi=150)
    if monthly and monthly.get("anomaly_2024_by_month"):
        anom = monthly["anomaly_2024_by_month"]
        fig = Figure(figsize=(6.5, 3.5))
        ax = fig.subplots()
        months = [int(m) for m in anom]
        ax.bar(months, list(anom.values()), color=["#c0504d" if v < 0 else "#2e7d32" for v in anom.values()])
        ax.axhline(0, color="black", lw=0.8)
        ax.set_xticks(range(1, 13))
        ax.set(xlabel="Month", ylabel="NDVI anomaly vs 2019-2025 (excl. 2024)",
               title="Campus NDVI in 2024, month by month")
        fig.tight_layout()
        fig.savefig(fig_dir / "12_monthly_2024_anomaly.png", dpi=150)


# ======================================================================= runner
def run_gee_models(output_dir: Path, master: pd.DataFrame, gee_dir: Path | None = None) -> dict:
    gee_dir = Path(gee_dir or GEE_DIR)
    status: dict = {}

    samples = _find(gee_dir, "gp_landcover_samples_*.csv")
    if samples:
        summary = run_landcover(samples, _find(gee_dir, "gp_landcover_metrics_*.csv"),
                                _find(gee_dir, "gp_cells_landcover_rf_*.csv"), master, output_dir)
        _write(output_dir / "landcover_summary.json", summary)
        status["M5 land cover"] = summary
    else:
        status["M5 land cover"] = {"status": "waiting for export gp_landcover_samples_*.csv (gee/01)"}

    city = _find(gee_dir, "gp_city_lst_sample_*.csv")
    cells_lst = _find(gee_dir, "gp_cells_lst_summer_*.csv")
    heat = {}
    if city:
        heat["city"] = run_heat_city(city)
    if cells_lst:
        heat["campus_cells"], per_cell = run_heat_cells(cells_lst, master)
        per_cell.round(5).to_csv(output_dir / "cells_heat.csv", index=False)
    if heat:
        heat["status"] = "done"
        _write(output_dir / "heat_summary.json", heat)
        status["M6 heat island"] = heat
    else:
        status["M6 heat island"] = {"status": "waiting for exports gp_city_lst_sample_*.csv / gp_cells_lst_summer_*.csv (gee/02)"}

    monthly = _find(gee_dir, "gp_cells_monthly_ndvi_*.csv")
    if monthly:
        summary, cells = run_monthly(monthly, master)
        cells.round(6).to_csv(output_dir / "cell_monthly_trends.csv", index=False)
        _write(output_dir / "monthly_trend_summary.json", summary)
        status["M1b monthly trends"] = summary
    else:
        status["M1b monthly trends"] = {"status": "waiting for export gp_cells_monthly_ndvi_*.csv (gee/03)"}
    try:
        _gee_figures(output_dir, gee_dir, heat, status["M1b monthly trends"] if monthly else None)
    except Exception as exc:  # figures must never break a run
        status["figures_error"] = {"status": f"figure error: {exc}"}
    return status
