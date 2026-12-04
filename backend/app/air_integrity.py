"""Integrity and provenance checks for the saved Part B (air-quality) results.

Independent of the Part A checks (app/integrity.py): a missing or corrupt air-quality run makes only the
air-quality sections unavailable; the decision engine, the map and every Part A page keep working.

Hard errors (results would be wrong or mixed; the air endpoints refuse to serve):
  * a required file is missing or unreadable, or the summary is not a finished run
  * duplicate station-days, non-finite or impossible values, probabilities outside [0, 1]
  * a holdout row dated before the holdout, or a warning pair whose target is not the day after its issue date
  * observed values in the outputs that disagree with the assembled dataset (outputs from another dataset)
  * the number of rows behind a reported metric differs from the saved table
  * an output whose SHA-256 differs from the run's manifest (air_run_manifest.json): edited or mixed in
Warnings (coherent but limited): a legacy split rule, input files changed since the run, missing figures, and a
B3 built against another Part A decision run. That last one also withholds B3 (``b3_compatible`` is False):
B1, B2 and B4 do not depend on Part A and stay available.
Info: facts about the run worth stating (for example, inputs not fingerprinted by this run).
"""

from __future__ import annotations

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ml.provenance import PART_A_MANIFEST, PART_B_MANIFEST, file_sha256, read_manifest, verify_hashes

from . import config

SUMMARY = "air_summary.json"
SEASON = "air_pm25_holdout_2026.csv"
WARNING = "air_warning_holdout_2026.csv"
BURN = "air_burn_season_by_year.csv"
FIGURES = ["20_patiala_pm25_fires_2026.png", "21_pm25_model_vs_baselines.png", "22_fire_contribution_by_season.png",
           "23_smoke_warning_skill.png", "24_fires_vs_smoke_trend.png"]
HOLDOUT_START = "2026-10-01"
SEASON_COLUMNS = {"location_id", "station", "date", "pm25", "pred_gradient_boosting", "pred_fires_zero", "fire_contribution"}
WARNING_COLUMNS = {"station", "date", "pm25", "pm25_next", "unhealthy_next", "prob_gradient_boosting"}
BURN_COLUMNS = {"year", "days", "observed_pm25", "fire_part", "fires_200km"}
VALUE_TOLERANCE = 0.01  # ug/m3; outputs are rounded to 3 decimals

_cache: dict[str, Any] = {"key": None, "report": None}


def _check(checks: list[dict[str, Any]], check_id: str, label: str, status: str, detail: str) -> None:
    checks.append({"id": check_id, "label": label, "status": status, "detail": detail})


def _sha256(path: Path) -> str:
    return file_sha256(path)  # text files hashed with LF line endings (ml/provenance.py)


def _read_csv(path: Path) -> tuple[pd.DataFrame | None, str | None]:
    if not path.exists():
        return None, "missing"
    try:
        return pd.read_csv(path), None
    except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        return None, f"unreadable ({exc.__class__.__name__})"


def _finite(frame: pd.DataFrame, cols: list[str]) -> int:
    values = frame[cols].apply(pd.to_numeric, errors="coerce")
    return int((~np.isfinite(values.to_numpy(dtype=float))).sum())


def run_checks(ml_dir: Path, air_raw: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def error(check_id, label, detail):
        _check(checks, check_id, label, "error", detail)
        errors.append(f"{label}: {detail}")

    path = ml_dir / SUMMARY
    if not path.exists():
        return {"status": "not_run", "servable": False, "errors": [], "checks": [], "ml_dir": ml_dir.name}
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        error("air:summary", "air_summary.json readable", exc.__class__.__name__)
        return _finish(checks, errors, ml_dir)
    if not isinstance(summary, dict) or summary.get("status") != "done":
        error("air:summary", "air_summary.json is a finished run", "status is not 'done'")
        return _finish(checks, errors, ml_dir)
    missing_blocks = [k for k in ("b1_drivers", "b2_warning", "b3_trees", "b4_fire_trend") if not isinstance(summary.get(k), dict)]
    if missing_blocks:
        error("air:summary", "Summary holds B1-B4", f"missing {', '.join(missing_blocks)}")
    else:
        _check(checks, "air:summary", "Summary holds B1-B4", "ok", "finished run with all four modules")
    manifest = read_manifest(ml_dir, PART_B_MANIFEST)
    if manifest is None:
        _check(checks, "air:outputs", "Outputs fingerprinted by the run", "info",
               "This run predates output fingerprints (air_run_manifest.json); the tables are cross-checked against the dataset instead.")
    elif manifest.get("_unreadable") or not isinstance(manifest.get("output_hashes"), dict):
        error("air:outputs", "Outputs match the run manifest", "air_run_manifest.json unreadable or lists no outputs")
    else:
        if manifest.get("run_at_utc") != (summary.get("run") or {}).get("run_at_utc"):
            error("air:run", "Summary and manifest describe one run",
                  f"summary {(summary.get('run') or {}).get('run_at_utc')} vs manifest {manifest.get('run_at_utc')}")
        changed, missing = verify_hashes(ml_dir, manifest["output_hashes"])
        if changed or missing:
            error("air:outputs", "Outputs match the run manifest",
                  "; ".join(filter(None, [f"changed: {', '.join(changed)}" if changed else "", f"missing: {', '.join(missing)}" if missing else ""])))
        else:
            _check(checks, "air:outputs", "Outputs match the run manifest", "ok",
                   f"{len(manifest['output_hashes'])} outputs match run {manifest.get('run_id')}")

    dataset, problem = _read_csv(air_raw / "air_dataset.csv")
    if dataset is None:
        _check(checks, "air:dataset", "Assembled dataset readable", "warning", f"air_dataset.csv {problem}; observations cannot be cross-checked")
    obs = None
    if dataset is not None and {"location_id", "date", "pm25"} <= set(dataset):
        if dataset.duplicated(["location_id", "date"]).any():
            error("air:dataset", "Dataset has one row per station-day", f"{int(dataset.duplicated(['location_id', 'date']).sum())} duplicates")
        else:
            _check(checks, "air:dataset", "Dataset has one row per station-day", "ok", f"{len(dataset):,} station-days")
        obs = dataset.set_index(["location_id", "date"])["pm25"]

    # ---- B1 holdout series
    season, problem = _read_csv(ml_dir / SEASON)
    if season is None:
        error("air:season", f"{SEASON} present", problem)
    elif not SEASON_COLUMNS <= set(season):
        error("air:season", f"{SEASON} columns", f"missing {', '.join(sorted(SEASON_COLUMNS - set(season)))}")
    else:
        bad = []
        if season.duplicated(["location_id", "date"]).any():
            bad.append("duplicate station-days")
        if _finite(season, ["pm25", "pred_gradient_boosting", "pred_fires_zero"]):
            bad.append("non-finite values")
        if (season["pm25"] <= 0).any() or (season["pred_gradient_boosting"] < 0).any():
            bad.append("negative or zero concentrations")
        if (season["date"].astype(str) < HOLDOUT_START).any():
            bad.append("rows dated before the holdout")
        if bad:
            error("air:season", "Holdout series valid", "; ".join(bad))
        else:
            _check(checks, "air:season", "Holdout series valid", "ok",
                   f"{len(season)} station-days, {season['date'].min()} to {season['date'].max()}, {season['station'].nunique()} monitors")
        n = ((summary.get("b1_drivers") or {}).get("data") or {}).get("holdout_days")
        if isinstance(n, int) and n != len(season):
            error("air:season-n", "Holdout metric denominator", f"summary reports {n} days, the table has {len(season)}")
        elif isinstance(n, int):
            _check(checks, "air:season-n", "Holdout metric denominator", "ok", f"{n} days in both")
        if obs is not None:
            keyed = season.set_index(["location_id", "date"])["pm25"]
            joined = keyed.to_frame("out").join(obs.rename("data"), how="left")
            missing = int(joined["data"].isna().sum())
            off = int(((joined["out"] - joined["data"]).abs() > VALUE_TOLERANCE).sum())
            if missing or off:
                error("air:season-obs", "Holdout observations match the dataset", f"{missing} rows not in the dataset, {off} values differ")
            else:
                _check(checks, "air:season-obs", "Holdout observations match the dataset", "ok", "every observed value matches")

    # ---- B2 historical warning pairs
    warn, problem = _read_csv(ml_dir / WARNING)
    b2 = summary.get("b2_warning") or {}
    threshold = float(b2.get("threshold_ugm3", 60.0))
    if warn is None:
        error("air:warning", f"{WARNING} present", problem)
    elif not WARNING_COLUMNS <= set(warn):
        error("air:warning", f"{WARNING} columns", f"missing {', '.join(sorted(WARNING_COLUMNS - set(warn)))}")
    else:
        bad = []
        prob = pd.to_numeric(warn["prob_gradient_boosting"], errors="coerce")
        if prob.isna().any() or (prob < 0).any() or (prob > 1).any():
            bad.append("probabilities missing or outside 0-1")
        key = "location_id" if "location_id" in warn else "station"
        if warn.duplicated([key, "date"]).any():
            bad.append("duplicate station issue dates")
        issue = warn["issue_date"] if "issue_date" in warn else warn["date"]
        target = warn["target_date"] if "target_date" in warn else issue.map(lambda v: (date.fromisoformat(str(v)) + timedelta(days=1)).isoformat())
        gap = (pd.to_datetime(target) - pd.to_datetime(issue)).dt.days
        if not (gap == 1).all():
            bad.append("a target date is not the day after its issue date")
        if (target.astype(str) < HOLDOUT_START).any():
            bad.append("a holdout pair targets a day before the holdout")
        label = (pd.to_numeric(warn["pm25_next"], errors="coerce") > threshold).astype(int)
        if warn["pm25_next"].isna().any():
            bad.append("missing next-day observations kept as labels")
        elif (label != warn["unhealthy_next"].astype(int)).any():
            bad.append("exceedance labels disagree with the next-day values")
        if bad:
            error("air:warning", "Warning pairs valid", "; ".join(bad))
        else:
            _check(checks, "air:warning", "Warning pairs valid", "ok",
                   f"{len(warn)} pairs, issued {issue.min()} to {issue.max()}, targets {target.min()} to {target.max()}")
        n = b2.get("pairs_holdout")
        if isinstance(n, int) and n != len(warn):
            error("air:warning-n", "Warning metric denominator", f"summary reports {n} pairs, the table has {len(warn)}")
        elif isinstance(n, int):
            _check(checks, "air:warning-n", "Warning metric denominator", "ok", f"{n} pairs in both")
        if obs is not None and "location_id" in warn:
            look = pd.MultiIndex.from_arrays([warn["location_id"], target.astype(str)])
            data = obs.reindex(look).to_numpy()
            off = int((np.abs(data - pd.to_numeric(warn["pm25_next"], errors="coerce").to_numpy()) > VALUE_TOLERANCE).sum() + np.isnan(data).sum())
            if off:
                error("air:warning-obs", "Next-day observations match the dataset", f"{off} values differ or are missing")
            else:
                _check(checks, "air:warning-obs", "Next-day observations match the dataset", "ok", "every target-day value matches")
        if b2.get("split_rule"):
            _check(checks, "air:warning-split", "Training pairs predict days before the holdout", "ok", b2["split_rule"])
        else:
            _check(checks, "air:warning-split", "Training pairs predict days before the holdout", "warning",
                   "This run split pairs by issue date, so a pair issued 30 Sep 2026 (target 1 Oct) was in training; "
                   "leave-one-year-out grouped by issue year. Runs from 4 Dec 2026 onward split by target date; the effect is a handful of pairs.")

    # ---- B4 table
    burn, problem = _read_csv(ml_dir / BURN)
    if burn is None:
        error("air:burn", f"{BURN} present", problem)
    elif not BURN_COLUMNS <= set(burn):
        error("air:burn", f"{BURN} columns", f"missing {', '.join(sorted(BURN_COLUMNS - set(burn)))}")
    elif burn["year"].duplicated().any() or _finite(burn, ["observed_pm25", "fire_part", "fires_200km"]):
        error("air:burn", "Burning-season table valid", "duplicate years or non-finite values")
    else:
        _check(checks, "air:burn", "Burning-season table valid", "ok", f"{len(burn)} seasons, {int(burn['year'].min())}-{int(burn['year'].max())}")

    # ---- B3 dependency on the active Part A decision run
    b3 = summary.get("b3_trees") or {}
    decision_path = ml_dir / "decision_summary.json"
    b3_compatible = True
    if b3 and decision_path.exists():
        try:
            decision = json.loads(decision_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            decision = {}
        depends = b3.get("depends_on") or {}
        recorded_run = (summary.get("run") or {}).get("decision_run_id")
        active_run = (read_manifest(ml_dir, PART_A_MANIFEST) or {}).get("run_id")
        if depends:
            changed = [name for name, digest in depends.items() if digest and (ml_dir / name).exists() and _sha256(ml_dir / name) != digest]
            other_run = bool(recorded_run and active_run and recorded_run != active_run)
            b3_compatible = not changed and not other_run
            _check(checks, "air:b3-dependency", "B3 built from the active planting run", "ok" if b3_compatible else "warning",
                   (f"decision artifacts match the recorded hashes{f' (decision run {active_run})' if active_run else ''}" if b3_compatible else
                    f"B3 was built against another decision run and is withheld: "
                    + "; ".join(filter(None, [f"changed since the air run: {', '.join(changed)}" if changed else "",
                                              f"recorded {recorded_run}, active {active_run}" if other_run else ""]))))
        else:
            active = ((decision.get("planting") or {}).get("optimised_plan") or {}).get("new_canopy_m2")
            saved = b3.get("plan_new_canopy_m2")
            match = isinstance(active, (int, float)) and isinstance(saved, (int, float)) and math.isclose(active, saved, abs_tol=0.5)
            _check(checks, "air:b3-dependency", "B3 built from the active planting run", "ok" if match else "warning",
                   (f"the saved B3 plan canopy ({saved} m2) equals the active default plan ({active} m2); this run did not hash its "
                    "decision inputs, so the page recomputes B3 from the active plan") if match else
                   f"saved B3 canopy {saved} m2 vs active plan {active} m2: the page recomputes B3 from the active plan")

    # ---- figures and input fingerprints
    missing_figs = [f for f in FIGURES if not (ml_dir / "figures" / f).exists()]
    _check(checks, "air:figures", "Figures 20-24 present", "warning" if missing_figs else "ok",
           f"missing {', '.join(missing_figs)}" if missing_figs else "5 figures")
    hashes = (summary.get("run") or {}).get("input_hashes")
    if hashes:
        changed = [name for name, digest in hashes.items() if digest and (air_raw / name).exists() and _sha256(air_raw / name) != digest]
        _check(checks, "air:inputs", "Air inputs unchanged since the run", "warning" if changed else "ok",
               f"changed: {', '.join(changed[:5])}" if changed else f"{len(hashes)} recorded input hashes match")
    else:
        _check(checks, "air:inputs", "Air inputs fingerprinted", "info",
               "This run predates air-input hashing; the observed values were cross-checked against the dataset instead.")
    return _finish(checks, errors, ml_dir, summary, manifest, b3_compatible)


def _finish(checks, errors, ml_dir: Path, summary: dict | None = None, manifest: dict | None = None,
            b3_compatible: bool = True) -> dict[str, Any]:
    warnings = [c for c in checks if c["status"] == "warning"]
    status = "error" if errors else ("warning" if warnings else "ok")
    run = (summary or {}).get("run") or {}
    return {"status": status, "servable": not errors, "errors": errors, "checks": checks, "ml_dir": ml_dir.name,
            "run_at_utc": run.get("run_at_utc"), "run_id": (manifest or {}).get("run_id"),
            "decision_run_id": run.get("decision_run_id"), "b3_compatible": b3_compatible and not errors,
            "versions": run.get("versions") or {}}


def report() -> dict[str, Any]:
    """Cached Part B report for the ML directory the API serves."""
    from . import ml_results

    ml_dir = ml_results.ML_DIR
    air_raw = config.RAW_DATA_DIR / "air"
    paths = [ml_dir / n for n in (SUMMARY, SEASON, WARNING, BURN, "decision_summary.json", "planting_budget_curve.csv",
                                  "cells_landcover_classifier.csv", PART_A_MANIFEST, PART_B_MANIFEST)] + [air_raw / "air_dataset.csv"] + \
            [ml_dir / "figures" / f for f in FIGURES]
    key = (tuple((str(p), p.stat().st_mtime_ns if p.exists() else None) for p in paths), str(ml_dir))
    if _cache["key"] != key:
        _cache.update(key=key, report=run_checks(ml_dir, air_raw))
    return _cache["report"]
