"""End-to-end runner for ML phase 2 (M0 audit, M1 trends, M2 clusters, M3 anomalies).

Usage (from the backend folder):
    python -m ml run            # writes outputs to data/ml/
    python -m ml run --no-figures
"""

from __future__ import annotations

import json
import platform
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .anomalies import run_anomalies
from .audit import run_audit
from .clustering import run_clustering
from .data import load_cell_data
from .trends import run_trends


def _jsonable(value):
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        # 6 significant digits keeps small p-values (e.g. 3.2e-07) instead of rounding them to 0.
        return None if not np.isfinite(value) else float(f"{float(value):.6g}")
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def _write_json(path: Path, payload) -> None:
    path.write_text(json.dumps(_jsonable(payload), indent=2, ensure_ascii=False), encoding="utf-8")


def run(raw_dir: Path | None = None, output_dir: Path | None = None, figures: bool = True,
        forecast: bool = True, gee: bool = True, decision: bool = True) -> dict:
    output_dir = Path(output_dir or config.ML_OUTPUT_DIR)
    output_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    config.FIGURE_DIR = output_dir / "figures" if figures else None  # used for SHAP plots

    data = load_cell_data(raw_dir)

    audit, master, landsat = run_audit(data)
    _write_json(output_dir / "audit.json", audit)
    master.to_csv(output_dir / "cells_clean.csv", index=False)

    trends, trend_summary = run_trends(master, data.sentinel2, landsat)
    trends.round(6).to_csv(output_dir / "cell_trends.csv", index=False)
    _write_json(output_dir / "trend_summary.json", trend_summary)

    snapshot = master.loc[master["included"], ["cell_id", "mean_ndbi", "mean_ndwi", "centroid_latitude", "centroid_longitude"]]
    features_table = trends.merge(snapshot, on="cell_id", how="left")

    clusters, selection, profiles, cluster_summary = run_clustering(features_table)
    clusters.to_csv(output_dir / "cell_clusters.csv", index=False)
    selection.to_csv(output_dir / "cluster_selection.csv", index=False)
    profiles.to_csv(output_dir / "cluster_profiles.csv", index=False)
    _write_json(output_dir / "cluster_summary.json", cluster_summary)

    anomalies, anomaly_summary = run_anomalies(features_table, cluster_summary["features_used"])
    anomalies.to_csv(output_dir / "cell_anomalies.csv", index=False)
    _write_json(output_dir / "anomaly_summary.json", anomaly_summary)

    forecast_summary = None
    if forecast:
        from .forecast import run_forecast

        forecast_summary, forecast_preds = run_forecast(master, data.sentinel2, landsat)
        forecast_preds.round(6).to_csv(output_dir / "forecast_predictions_2025.csv", index=False)
        _write_json(output_dir / "forecast_summary.json", forecast_summary)

    extra_modules = {}
    if gee:
        from .data import file_sha256
        from .gee_models import GEE_INPUT_PATTERNS, _find, run_gee_models

        gee_dir = Path(raw_dir or config.RAW_DIR) / "gee"
        extra_modules = run_gee_models(output_dir, master, gee_dir=gee_dir)
        # Fingerprint every Earth Engine export the M5/M6/M1b models read, so a later export
        # cannot be silently mixed with these results (the API compares these hashes).
        for pattern in GEE_INPUT_PATTERNS:
            found = _find(gee_dir, pattern)
            if found is not None:
                data.hashes[f"gee/{found.name}"] = file_sha256(found)

    decision_summary = None
    if decision:
        from .decision import run_decision

        try:
            decision_summary = run_decision(output_dir, figures=figures)
        except Exception as exc:  # report, never hide
            decision_summary = {"status": f"failed: {exc}"}
        # the AHP config is part of the result; keep its hash with the run
        from .data import file_sha256
        from .decision import CONFIG_PATH

        data.hashes["decision_config"] = file_sha256(CONFIG_PATH)

    import sklearn
    import scipy

    from .models import optional_versions

    metadata = {
        "pipeline": "greenpulse-ml-phase2",
        "modules": ["M0 audit", "M1 trends", "M2 clustering", "M3 anomalies"]
        + (["M4 forecast"] if forecast_summary else [])
        + [f"{k} ({v.get('status')})" for k, v in extra_modules.items()]
        + ([f"M8 decision + planting optimiser ({decision_summary.get('status')})"] if decision_summary else []),
        "run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seed": config.SEED,
        "dataset_sha256": data.hashes,
        "versions": {
            "python": platform.python_version(),
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "scikit-learn": sklearn.__version__,
            "scipy": scipy.__version__,
            # None = not installed: that optional model family (XGBoost) or explanation (SHAP) was skipped.
            **optional_versions(),
        },
        "platform": platform.platform(terse=True),
        "settings": {
            k: (list(v) if isinstance(v, range) else v)
            for k, v in vars(config).items()
            if k.isupper() and not isinstance(v, Path) and k != "FILES"
        },
    }
    _write_json(output_dir / "run_metadata.json", metadata)

    if figures:
        from .figures import make_figures

        make_figures(output_dir, audit, trends, clusters, selection, anomalies, master, forecast_summary)

    metadata["run_id"] = write_manifest(output_dir, metadata, started)

    return {
        "audit": audit,
        "trends": trend_summary,
        "clusters": cluster_summary,
        "anomalies": anomaly_summary,
        "forecast": forecast_summary,
        "gee_models": extra_modules,
        "decision": decision_summary,
        "metadata": metadata,
    }


def write_manifest(output_dir: Path, metadata: dict, started: float) -> str:
    """Fingerprint everything this run wrote (run_manifest.json); returns the run ID.

    Outputs are the top-level CSV/JSON files and figures written since ``started``, except the Part B
    (air_*) files, which belong to their own run and manifest. Text outputs are rewritten with LF first.
    """
    from .provenance import PART_A_MANIFEST, code_fingerprint, file_sha256, normalise_line_endings, run_id

    def written(paths):
        return sorted(p for p in paths if p.is_file() and p.stat().st_mtime >= started - 1)

    outputs = [p for p in written(output_dir.glob("*")) if p.suffix in (".csv", ".json")
               and not p.name.startswith("air_") and p.name != PART_A_MANIFEST]
    figures = written((output_dir / "figures").glob("*.png")) if (output_dir / "figures").exists() else []
    figures = [p for p in figures if not p.name.startswith(("20_", "21_", "22_", "23_", "24_"))]
    normalise_line_endings(outputs)
    output_hashes = {p.name: file_sha256(p) for p in outputs}
    manifest = {
        "part": "A",
        "run_at_utc": metadata["run_at_utc"],
        "finished_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "seed": metadata.get("seed"),
        "versions": metadata.get("versions"),
        "platform": metadata.get("platform"),
        "dataset_sha256": metadata.get("dataset_sha256"),
        "code_sha256": code_fingerprint(),
        "output_hashes": output_hashes,
        "figure_hashes": {f"figures/{p.name}": file_sha256(p) for p in figures},
        "hashing": "SHA-256; CSV and JSON are hashed with LF line endings",
    }
    manifest["run_id"] = run_id("A", metadata["run_at_utc"], output_hashes)
    _write_json(output_dir / PART_A_MANIFEST, manifest)
    normalise_line_endings([output_dir / PART_A_MANIFEST])
    return manifest["run_id"]
