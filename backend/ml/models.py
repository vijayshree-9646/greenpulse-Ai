"""Shared model factory and explanation helpers.

XGBoost and SHAP are optional: they are used when installed (Google Colab has
both) and skipped otherwise, so the pipeline always runs with scikit-learn.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import config

try:  # optional
    import xgboost  # noqa: F401
    HAS_XGBOOST = True
except Exception:  # pragma: no cover - depends on environment
    HAS_XGBOOST = False

try:  # optional
    import shap  # noqa: F401
    HAS_SHAP = True
except Exception:  # pragma: no cover
    HAS_SHAP = False


def headless_pyplot():
    """matplotlib.pyplot on a file-only backend (see ml/__init__.py), even if matplotlib was imported first."""
    import matplotlib

    if "agg" not in str(matplotlib.get_backend()).lower():
        matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    return plt


def optional_versions() -> dict[str, str | None]:
    """Versions of the optional model libraries (None = not installed, so that family was skipped)."""
    out: dict[str, str | None] = {}
    for name in ("xgboost", "shap", "matplotlib"):
        try:
            module = __import__(name)
            out[name] = str(getattr(module, "__version__", "unknown"))
        except Exception:  # pragma: no cover - depends on environment
            out[name] = None
    return out


def regressor_grid() -> dict[str, list]:
    """Small, conservative hyper-parameter grids (8 annual points per cell is not much data)."""
    grid = {
        "ridge": [make_pipeline(StandardScaler(), RidgeCV(alphas=np.logspace(-3, 3, 13)))],
        "random_forest": [
            RandomForestRegressor(n_estimators=400, max_depth=d, min_samples_leaf=leaf,
                                  random_state=config.SEED, n_jobs=-1)
            for d in (4, 8, None) for leaf in (5, 20)
        ],
        "hist_gradient_boosting": [
            HistGradientBoostingRegressor(max_depth=d, learning_rate=lr, max_iter=300,
                                          min_samples_leaf=20, random_state=config.SEED)
            for d in (3, 5) for lr in (0.03, 0.1)
        ],
    }
    if HAS_XGBOOST:
        from xgboost import XGBRegressor

        grid["xgboost"] = [
            XGBRegressor(n_estimators=300, max_depth=d, learning_rate=lr, subsample=0.8,
                         colsample_bytree=0.8, random_state=config.SEED, n_jobs=-1)
            for d in (3, 5) for lr in (0.03, 0.1)
        ]
    return grid


def metrics(y_true, y_pred) -> dict:
    y_true = np.asarray(y_true, float)
    y_pred = np.asarray(y_pred, float)
    err = y_pred - y_true
    ss_res = float((err ** 2).sum())
    ss_tot = float(((y_true - y_true.mean()) ** 2).sum())
    return {
        "mae": float(np.abs(err).mean()),
        "rmse": float(np.sqrt((err ** 2).mean())),
        "r2": float(1 - ss_res / ss_tot) if ss_tot > 0 else float("nan"),
        "bias": float(err.mean()),
        "n": int(len(y_true)),
    }


def paired_bootstrap_mae(y_true, pred_a, pred_b, runs: int = 2000, seed: int = config.SEED) -> dict:
    """Bootstrap CI for MAE(a) - MAE(b). Negative = a is better."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y_true, float)
    ea = np.abs(np.asarray(pred_a, float) - y)
    eb = np.abs(np.asarray(pred_b, float) - y)
    n = len(y)
    diffs = np.empty(runs)
    for i in range(runs):
        idx = rng.integers(0, n, n)
        diffs[i] = ea[idx].mean() - eb[idx].mean()
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {
        "mae_difference": float(ea.mean() - eb.mean()),
        "ci95": [float(lo), float(hi)],
        "a_better_with_95pct_confidence": bool(hi < 0),
        "b_better_with_95pct_confidence": bool(lo > 0),
    }


def explain(model, X: pd.DataFrame, y, max_shap_rows: int = 500, plot_name: str | None = None,
            plot_title: str = "") -> dict:
    """Permutation importance always; mean |SHAP| for tree models when shap is installed."""
    perm = permutation_importance(model, X, y, n_repeats=20, random_state=config.SEED,
                                  scoring="neg_mean_absolute_error")
    out = {
        "permutation_importance_mae": {
            name: {"mean": float(m), "std": float(s)}
            for name, m, s in sorted(zip(X.columns, perm.importances_mean, perm.importances_std),
                                     key=lambda t: -t[1])
        },
        "shap_mean_abs": None,
    }
    if HAS_SHAP:
        try:
            import shap

            inner = model.steps[-1][1] if hasattr(model, "steps") else model
            sample = X.iloc[:max_shap_rows]
            if hasattr(model, "steps"):
                # model-agnostic explainer; a 100-row background keeps it fast (and silences the max_samples warning)
                explainer = shap.Explainer(model.predict, shap.sample(sample, 100, random_state=config.SEED))
                values = explainer(sample).values
            else:
                values = shap.TreeExplainer(inner).shap_values(sample)
            mean_abs = np.abs(values).mean(axis=0)
            out["shap_mean_abs"] = {
                name: float(v) for name, v in sorted(zip(X.columns, mean_abs), key=lambda t: -t[1])
            }
            fig_dir = getattr(config, "FIGURE_DIR", None)
            if plot_name and fig_dir is not None:
                plt = headless_pyplot()
                Path(fig_dir).mkdir(parents=True, exist_ok=True)
                shap.summary_plot(values, sample, show=False, max_display=12)
                fig = plt.gcf()
                if plot_title:
                    fig.suptitle(plot_title, fontsize=11)
                fig.tight_layout()
                fig.savefig(Path(fig_dir) / plot_name, dpi=150, bbox_inches="tight")
                plt.close(fig)
                out["shap_figure"] = plot_name
        except Exception as exc:  # pragma: no cover - explanation must never break a run
            out["shap_error"] = str(exc)
    return out
