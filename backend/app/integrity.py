"""Integrity and provenance checks for the saved ML outputs (backend/data/ml).

The API never trains or re-scores anything; it serves what ``python -m ml run`` saved. This module
checks that what it is about to serve is one coherent run and still matches its inputs:

* hard errors (the results would be wrong or mixed): duplicate or non-finite cells, priority scores
  that are not the saved AHP weights x the saved criterion scores, a cell count that disagrees with
  the run summary. The decision engine refuses to serve and every page shows "unavailable".
* hard errors also: an output whose SHA-256 differs from the run's manifest (run_manifest.json), i.e. a file
  edited by hand or copied in from another run.
* warnings (results are coherent but may be stale): an input file (CSV export or the AHP config)
  whose SHA-256 differs from the hash recorded at run time, missing optional outputs, inconsistent
  planting plans. Results are served with the warning attached.

Results are cached by the modification times of the files involved, so hashing happens once per change.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml.provenance import PART_A_MANIFEST, code_fingerprint, file_sha256, read_manifest, verify_hashes

from . import config

CRITERION_KEYS = ["heat", "vegetation_deficit", "confirmed_decline", "built_up"]
REQUIRED_OUTPUTS = ["run_metadata.json", "decision_summary.json", "cell_priority.csv"]
OPTIONAL_OUTPUTS = [
    "audit.json", "trend_summary.json", "cell_trends.csv", "cluster_summary.json", "cell_clusters.csv",
    "anomaly_summary.json", "cell_anomalies.csv", "forecast_summary.json", "heat_summary.json", "cells_heat.csv",
    "landcover_summary.json", "monthly_trend_summary.json", "cell_monthly_trends.csv",
    "planting_budget_curve.csv", "planting_plans_by_budget.csv",
]
SCORE_TOLERANCE = 0.01  # priority points (0-100 scale); saved CSVs are rounded to 5 decimals
# The editable AHP / planting settings (read here as a file only; the API never imports the pipeline's SciPy code).
DECISION_CONFIG_PATH = config.BASE_DIR / "ml" / "decision_config.json"

_cache: dict[str, Any] = {"key": None, "report": None}


def _sha256(path: Path) -> str:
    return file_sha256(path)  # text files hashed with LF line endings (ml/provenance.py)


def _input_path(name: str, raw_dir: Path, config_path: Path) -> Path | None:
    """Where an input recorded in run_metadata.dataset_sha256 lives today."""
    from ml import config as ml_config  # noqa: PLC0415 - file names only, no heavy imports

    if name == "decision_config":
        return config_path
    if name in ml_config.FILES:
        return raw_dir / ml_config.FILES[name]
    if name.startswith("gee/"):
        return raw_dir / "gee" / name.split("/", 1)[1]
    return None


def _mtime_key(paths: list[Path]) -> tuple:
    return tuple((str(p), p.stat().st_mtime_ns if p.exists() else None) for p in paths)


def _check(checks: list[dict[str, Any]], check_id: str, label: str, status: str, detail: str) -> None:
    checks.append({"id": check_id, "label": label, "status": status, "detail": detail})


def _read_json(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    if not path.exists():
        return None, "missing"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"unreadable ({exc.__class__.__name__})"
    return (value, None) if isinstance(value, dict) else (None, "not a JSON object")


def _read_csv(path: Path) -> tuple[pd.DataFrame | None, str | None]:
    if not path.exists():
        return None, "missing"
    try:
        frame = pd.read_csv(path)
    except Exception as exc:  # parser, encoding and I/O errors
        return None, f"unreadable ({exc.__class__.__name__})"
    if "cell_id" in frame.columns:
        frame["cell_id"] = frame["cell_id"].astype(str).str.strip()
    return frame, None


def _provenance(meta: dict[str, Any], raw_dir: Path, config_path: Path) -> list[dict[str, Any]]:
    recorded = meta.get("dataset_sha256") or {}
    rows = []
    for name, expected in sorted(recorded.items()):
        path = _input_path(name, raw_dir, config_path)
        if path is None:
            rows.append({"name": name, "status": "unknown_input", "recorded_sha256": expected, "current_sha256": None})
            continue
        if not path.exists():
            rows.append({"name": name, "status": "missing", "recorded_sha256": expected, "current_sha256": None, "path": path.name})
            continue
        current = _sha256(path)
        rows.append({"name": name, "status": "match" if current == expected else "changed", "recorded_sha256": expected,
                     "current_sha256": current, "path": path.name})
    # Earth Engine exports this run read but did not fingerprint (runs before 4 Dec 2026).
    gee_dir = raw_dir / "gee"
    if gee_dir.exists() and not any(name.startswith("gee/") for name in recorded):
        for path in sorted(gee_dir.glob("gp_*.csv")):
            rows.append({"name": f"gee/{path.name}", "status": "not_recorded", "recorded_sha256": None,
                         "current_sha256": _sha256(path), "path": path.name})
    return rows


def run_checks(ml_dir: Path, raw_dir: Path, config_path: Path) -> dict[str, Any]:
    """Full report (uncached). See :func:`report` for the cached version used by the API."""
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    for name in REQUIRED_OUTPUTS:
        if not (ml_dir / name).exists():
            _check(checks, f"file:{name}", f"{name} present", "error", "Required output is missing.")
            errors.append(f"{name} is missing")
    if errors:
        return _finish(checks, errors, [], {}, ml_dir)

    meta, meta_error = _read_json(ml_dir / "run_metadata.json")
    decision, decision_error = _read_json(ml_dir / "decision_summary.json")
    priority, priority_error = _read_csv(ml_dir / "cell_priority.csv")
    for name, problem in (("run_metadata.json", meta_error), ("decision_summary.json", decision_error), ("cell_priority.csv", priority_error)):
        if problem:
            _check(checks, f"file:{name}", f"{name} readable", "error", problem)
            errors.append(f"{name} {problem}")
    if errors:
        return _finish(checks, errors, [], meta or {}, ml_dir)

    # A fingerprint mismatch is an error, but the content checks below still run: the report then names what changed
    # (and runs without a manifest, or mixed after their manifest was rewritten, are still caught by them).
    manifest = _manifest_checks(checks, errors, ml_dir, meta)

    for name in OPTIONAL_OUTPUTS:
        path = ml_dir / name
        if not path.exists():
            _check(checks, f"file:{name}", f"{name} present", "warning", "Optional output missing; the related view shows 'not available'.")
        elif name.endswith(".json") and _read_json(path)[1]:
            _check(checks, f"file:{name}", f"{name} readable", "warning", "File could not be parsed as JSON.")

    # ---- cells: identifiers and values
    ids = priority["cell_id"] if "cell_id" in priority else pd.Series(dtype=str)
    duplicates = int(ids.duplicated().sum())
    if duplicates:
        errors.append(f"{duplicates} duplicate cell IDs in cell_priority.csv")
    _check(checks, "cells:unique", "Cell IDs are unique", "error" if duplicates else "ok",
           f"{duplicates} duplicates" if duplicates else f"{len(ids)} scored cells, no duplicates")

    score_cols = [f"{key}_score" for key in CRITERION_KEYS]
    missing_cols = [c for c in ["priority_score", "priority_rank", "cell_area_m2", "zone_id", *score_cols] if c not in priority]
    if missing_cols:
        errors.append(f"cell_priority.csv lacks columns {missing_cols}")
        _check(checks, "cells:columns", "Decision columns present", "error", f"Missing: {', '.join(missing_cols)}")
        return _finish(checks, errors, [], meta, ml_dir, manifest)

    numeric = priority[["priority_score", "cell_area_m2", *score_cols]].apply(pd.to_numeric, errors="coerce")
    non_finite = int((~np.isfinite(numeric.to_numpy(float))).sum())
    out_of_range = int(((numeric[["priority_score", *score_cols]] < -1e-6) | (numeric[["priority_score", *score_cols]] > 100 + 1e-6)).sum().sum())
    bad_area = int((numeric["cell_area_m2"] <= 0).sum())
    value_problems = non_finite + out_of_range + bad_area
    if value_problems:
        errors.append("cell_priority.csv has non-finite, out-of-range (0-100) scores or non-positive areas")
    _check(checks, "cells:values", "Scores finite and within 0-100", "error" if value_problems else "ok",
           f"non-finite {non_finite}, out of range {out_of_range}, non-positive area {bad_area}")
    if "top_k_probability" in priority:
        prob = pd.to_numeric(priority["top_k_probability"], errors="coerce")
        bad_prob = int((~prob.between(0, 1)).sum())
        _check(checks, "cells:probability", "Rank-stability probabilities within 0-1", "error" if bad_prob else "ok", f"{bad_prob} outside 0-1")
        if bad_prob:
            errors.append("top_k_probability outside 0-1")

    scored = int(decision.get("cells_scored") or 0)
    if scored and scored != len(priority):
        errors.append(f"decision_summary says {scored} scored cells, cell_priority.csv has {len(priority)}")
    _check(checks, "cells:count", "Cell count matches the run summary", "error" if scored and scored != len(priority) else "ok",
           f"summary {scored or 'n/a'}, table {len(priority)}")

    # ---- the scores really are these weights x these criterion scores (catches mixed runs)
    weights = (decision.get("ahp") or {}).get("weights") or {}
    if all(isinstance(weights.get(k), (int, float)) and math.isfinite(weights[k]) for k in CRITERION_KEYS):
        total = sum(float(weights[k]) for k in CRITERION_KEYS)
        w = np.array([float(weights[k]) for k in CRITERION_KEYS])
        recomputed = numeric[score_cols].to_numpy(float) @ w
        gap = float(np.nanmax(np.abs(recomputed - numeric["priority_score"].to_numpy(float)))) if len(priority) else 0.0
        mismatch = abs(total - 1) > 1e-4 or gap > SCORE_TOLERANCE
        if mismatch:
            errors.append("cell priorities do not equal the saved AHP weights x criterion scores (mixed or edited outputs)")
        _check(checks, "engine:weights", "Priority = saved AHP weights x criterion scores", "error" if mismatch else "ok",
               f"weights sum {total:.6f}; largest difference {gap:.5f} points")
        cr = (decision.get("ahp") or {}).get("consistency_ratio")
        if isinstance(cr, (int, float)):
            _check(checks, "engine:consistency", "AHP consistency ratio below 0.10", "ok" if cr < 0.10 else "warning", f"CR = {cr:.4f}")
    else:
        errors.append("decision_summary.json has no complete set of AHP weights")
        _check(checks, "engine:weights", "AHP weights present", "error", "Weights missing or not finite.")

    # ---- zone ranking = area-weighted mean of the cells
    saved_zones = decision.get("zones") or []
    if saved_zones and not value_problems:
        frame = priority.assign(_w=numeric["priority_score"] * numeric["cell_area_m2"], _a=numeric["cell_area_m2"])
        means = frame.groupby(frame["zone_id"].astype(str))[["_w", "_a"]].sum()
        means = (means["_w"] / means["_a"]).to_dict()
        worst = max((abs(means.get(str(z.get("zone_id")), np.nan) - float(z.get("mean_cell_priority", np.nan)))
                     for z in saved_zones), default=0.0)
        bad = not math.isfinite(worst) or worst > SCORE_TOLERANCE
        _check(checks, "engine:zones", "Zone ranking = area-weighted mean of its cells", "warning" if bad else "ok",
               f"largest difference {worst:.4f} points" if math.isfinite(worst) else "a saved zone has no cells")

    # ---- cell sets agree across the outputs of the run
    cells_clean, _ = _read_csv(ml_dir / "cells_clean.csv")
    if cells_clean is not None and "included" in cells_clean:
        included = set(cells_clean.loc[cells_clean["included"].astype(str).str.lower() == "true", "cell_id"])
        extra = len(set(ids) - included)
        missing = len(included - set(ids))
        _check(checks, "cells:audit", "Scored cells = cells the audit included", "ok" if not extra and not missing else "warning",
               f"{len(included)} included by M0; {extra} scored but not included; {missing} included but not scored")
    for name in ("cell_trends.csv", "cell_clusters.csv", "cell_anomalies.csv", "cells_heat.csv", "cell_monthly_trends.csv"):
        other, problem = _read_csv(ml_dir / name)
        if other is None or "cell_id" not in other:
            continue
        unknown = len(set(other["cell_id"]) - set(ids))
        dup = int(other["cell_id"].duplicated().sum())
        _check(checks, f"join:{name}", f"{name} joins one row per scored cell", "ok" if not unknown and not dup else "warning",
               f"{len(other)} rows; {unknown} unknown cells; {dup} duplicates")

    # ---- planting plans: conservation, capacity, fairness
    curve, _ = _read_csv(ml_dir / "planting_budget_curve.csv")
    plans, _ = _read_csv(ml_dir / "planting_plans_by_budget.csv")
    if curve is not None and plans is not None and {"tree_budget", "trees"} <= set(curve) and {"tree_budget", "cell_id", "planned_trees"} <= set(plans):
        problems = []
        capacity = dict(zip(priority["cell_id"], pd.to_numeric(priority.get("capacity_trees"), errors="coerce"))) if "capacity_trees" in priority else {}
        zones = dict(zip(priority["cell_id"], priority["zone_id"].astype(str)))
        planting = decision.get("planting") or {}
        assumptions = planting.get("assumptions") or {}
        share_cap = assumptions.get("max_zone_share_of_trees")
        min_site = assumptions.get("min_trees_per_site")
        for row in curve.to_dict(orient="records"):
            budget = int(row["tree_budget"])
            sites = plans[plans["tree_budget"] == budget]
            planted = int(sites["planned_trees"].sum())
            if planted > budget:
                problems.append(f"{budget}: {planted} trees exceed the budget")
            if planted != int(row["trees"]):
                problems.append(f"{budget}: sites sum to {planted}, curve says {int(row['trees'])}")
            if set(sites["cell_id"]) - set(ids):
                problems.append(f"{budget}: plan uses unscored cells")
            if capacity and any(n > capacity.get(c, np.inf) for c, n in zip(sites["cell_id"], sites["planned_trees"])):
                problems.append(f"{budget}: a site exceeds its space limit")
            if isinstance(min_site, (int, float)) and (sites["planned_trees"] < min_site).any():
                problems.append(f"{budget}: a site has fewer than {min_site} trees")
            if isinstance(share_cap, (int, float)) and planted:
                by_zone = sites.groupby(sites["cell_id"].map(zones))["planned_trees"].sum()
                if by_zone.max() / planted > share_cap + 1e-9:
                    problems.append(f"{budget}: one zone gets more than {share_cap:.0%} of trees")
        _check(checks, "plan:constraints", "Plans respect budget, space, minimum site and zone cap",
               "warning" if problems else "ok", "; ".join(problems[:4]) or f"{len(curve)} budgets checked")

    inputs = _provenance(meta, config.RAW_DATA_DIR if raw_dir is None else raw_dir, config_path)
    changed = [row["name"] for row in inputs if row["status"] in ("changed", "missing")]
    not_recorded = [row["name"] for row in inputs if row["status"] == "not_recorded"]
    if changed:
        _check(checks, "provenance:inputs", "Inputs unchanged since the run", "warning",
               f"Changed or missing since the run: {', '.join(changed)}. Re-run `python -m ml run`.")
    elif inputs:
        _check(checks, "provenance:inputs", "Inputs unchanged since the run", "ok",
               f"{sum(1 for r in inputs if r['status'] == 'match')} recorded input hashes match")
    if not_recorded:
        _check(checks, "provenance:gee", "Earth Engine exports fingerprinted", "info",
               f"This run predates GEE input hashing; {len(not_recorded)} export(s) hashed now for reference only.")
    return _finish(checks, errors, inputs, meta, ml_dir, manifest)


def _manifest_checks(checks: list[dict[str, Any]], errors: list[str], ml_dir: Path, meta: dict[str, Any]) -> dict[str, Any] | None:
    """Every output the run fingerprinted is still the file it wrote (no hand edits, nothing mixed in)."""
    manifest = read_manifest(ml_dir, PART_A_MANIFEST)
    if manifest is None:
        _check(checks, "provenance:outputs", "Outputs fingerprinted by the run", "info",
               "This run predates output fingerprints (run_manifest.json); mixed outputs are caught by the score, cell and plan checks.")
        return None
    hashes = manifest.get("output_hashes")
    if manifest.get("_unreadable") or not isinstance(hashes, dict) or not hashes:
        errors.append("run_manifest.json is unreadable or lists no outputs")
        _check(checks, "provenance:outputs", "Outputs match the run manifest", "error", "run_manifest.json unreadable or empty")
        return None
    if manifest.get("run_at_utc") != meta.get("run_at_utc"):
        errors.append("run_metadata.json and run_manifest.json come from different runs")
        _check(checks, "provenance:run", "Metadata and manifest describe one run", "error",
               f"metadata {meta.get('run_at_utc')} vs manifest {manifest.get('run_at_utc')}")
    changed, missing = verify_hashes(ml_dir, hashes)
    if changed or missing:
        errors.append("outputs differ from the run manifest (edited by hand or mixed with another run)")
        _check(checks, "provenance:outputs", "Outputs match the run manifest", "error",
               "; ".join(filter(None, [f"changed: {', '.join(changed[:6])}" if changed else "",
                                       f"missing: {', '.join(missing[:6])}" if missing else ""])))
    else:
        _check(checks, "provenance:outputs", "Outputs match the run manifest", "ok",
               f"{len(hashes)} outputs match run {manifest.get('run_id')}")
    fig_changed, fig_missing = verify_hashes(ml_dir, manifest.get("figure_hashes") or {})
    if manifest.get("figure_hashes"):
        _check(checks, "provenance:figures", "Figures belong to the run", "warning" if fig_changed or fig_missing else "ok",
               f"changed {len(fig_changed)}, missing {len(fig_missing)}" if fig_changed or fig_missing
               else f"{len(manifest['figure_hashes'])} figures match")
    recorded = (manifest.get("code_sha256") or {}).get("files") or {}
    if recorded:
        current = code_fingerprint(config.BASE_DIR / "ml")["files"]
        drift = sorted(n for n in set(recorded) | set(current) if recorded.get(n) != current.get(n))
        _check(checks, "provenance:code", "Pipeline code unchanged since the run", "info" if drift else "ok",
               (f"ml/ code changed since this run ({', '.join(drift[:6])}); results are this run's, re-run to reproduce with today's code"
                if drift else f"{len(recorded)} pipeline source files match the run"))
    return manifest


def _finish(checks: list[dict[str, Any]], errors: list[str], inputs: list[dict[str, Any]], meta: dict[str, Any], ml_dir: Path,
            manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    stale = [row["name"] for row in inputs if row["status"] in ("changed", "missing")]
    warnings = [c for c in checks if c["status"] == "warning"]
    status = "error" if errors else ("stale" if stale else ("warning" if warnings else "ok"))
    return {
        "status": status,
        "servable": not errors,
        "errors": errors,
        "stale_inputs": stale,
        "run_at_utc": meta.get("run_at_utc"),
        "run_id": (manifest or {}).get("run_id"),
        "versions": meta.get("versions") or {},
        "checks": checks,
        "inputs": inputs,
        "ml_dir": ml_dir.name,
    }


def report() -> dict[str, Any]:
    """Cached integrity report for the ML directory the API serves."""
    from . import ml_results

    ml_dir = ml_results.ML_DIR
    CONFIG_PATH = DECISION_CONFIG_PATH
    files = sorted(p for p in ml_dir.iterdir() if p.is_file()) if ml_dir.exists() else []
    raw = sorted(config.RAW_DATA_DIR.glob("*.csv")) + sorted((config.RAW_DATA_DIR / "gee").glob("*.csv"))
    key = (_mtime_key(files), _mtime_key(raw), _mtime_key([CONFIG_PATH]), str(ml_dir), str(config.RAW_DATA_DIR))
    if _cache["key"] != key:
        _cache.update(key=key, report=run_checks(ml_dir, config.RAW_DATA_DIR, CONFIG_PATH))
    return _cache["report"]
