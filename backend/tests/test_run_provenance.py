"""Run identity and artifact mixing: outputs from two runs are never served as one.

Each pipeline run writes a manifest (run_manifest.json for Part A, air_run_manifest.json for Part B) with the
SHA-256 of every output, the pipeline code fingerprint and a run ID. These tests tamper with a copy of the active
run to show that an edited or foreign file is refused, and that B3 (which reads the Part A planting plans) is
withheld when Part A comes from another run while B1, B2 and B4 are still served.
"""

import json
import re
import shutil
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

pytest.importorskip("scipy")

from app import air, air_integrity, config, integrity, ml_results, planting_eval  # noqa: E402
from app.main import app  # noqa: E402
from ml import provenance  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
ML_DIR = BACKEND / "data" / "ml"
HAS_MANIFESTS = (ML_DIR / provenance.PART_A_MANIFEST).exists() and (ML_DIR / provenance.PART_B_MANIFEST).exists()
needs_manifests = pytest.mark.skipif(not HAS_MANIFESTS, reason="active run has no manifests")
RUN_ID = re.compile(r"^[AB]-\d{8}T\d{6}Z-[0-9a-f]{10}$")


def _reset():
    ml_results._cache.update(key=None, summary=None, cells=None)  # noqa: SLF001
    air._cache.update(key=None, data={})  # noqa: SLF001
    air_integrity._cache.update(key=None)  # noqa: SLF001


@pytest.fixture()
def run_copy(tmp_path, monkeypatch):
    if not HAS_MANIFESTS:
        pytest.skip("active run has no manifests")
    target = tmp_path / "ml"
    shutil.copytree(ML_DIR, target, ignore=shutil.ignore_patterns("candidate*", "__pycache__"))
    monkeypatch.setattr(ml_results, "ML_DIR", target)
    _reset()
    yield target
    _reset()


def _check(report, check_id):
    return next((c for c in report["checks"] if c["id"] == check_id), None)


# ---------------------------------------------------------------- hashing and run IDs

def test_text_hashes_ignore_line_endings_and_binary_hashes_do_not(tmp_path):
    lf, crlf = tmp_path / "a.csv", tmp_path / "b.csv"
    lf.write_bytes(b"cell_id,score\nC_1,2.5\n")
    crlf.write_bytes(b"cell_id,score\r\nC_1,2.5\r\n")
    assert provenance.file_sha256(lf) == provenance.file_sha256(crlf)   # a git checkout with autocrlf hashes the same
    png_lf, png_crlf = tmp_path / "a.png", tmp_path / "b.png"
    png_lf.write_bytes(b"\x89PNG\n\x00")
    png_crlf.write_bytes(b"\x89PNG\r\n\x00")
    assert provenance.file_sha256(png_lf) != provenance.file_sha256(png_crlf)


def test_run_id_is_deterministic_and_changes_with_any_output():
    hashes = {"cell_priority.csv": "a" * 64, "decision_summary.json": "b" * 64}
    first = provenance.run_id("A", "2026-12-04T04:44:47Z", hashes)
    assert RUN_ID.match(first) and first.startswith("A-20261204T044447Z-")
    assert provenance.run_id("A", "2026-12-04T04:44:47Z", dict(reversed(hashes.items()))) == first
    assert provenance.run_id("A", "2026-12-04T04:44:47Z", {**hashes, "cell_priority.csv": "c" * 64}) != first


@needs_manifests
def test_active_runs_are_identified_and_linked():
    part_a = json.loads((ML_DIR / provenance.PART_A_MANIFEST).read_text(encoding="utf-8"))
    part_b = json.loads((ML_DIR / provenance.PART_B_MANIFEST).read_text(encoding="utf-8"))
    report_a = integrity.run_checks(ML_DIR, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    report_b = air_integrity.run_checks(ML_DIR, config.RAW_DATA_DIR / "air")
    assert RUN_ID.match(report_a["run_id"]) and report_a["run_id"] == part_a["run_id"]
    assert RUN_ID.match(report_b["run_id"]) and report_b["run_id"] == part_b["run_id"]
    assert report_b["decision_run_id"] == report_a["run_id"] and report_b["b3_compatible"] is True
    assert _check(report_a, "provenance:outputs")["status"] == "ok"
    assert _check(report_b, "air:outputs")["status"] == "ok"
    # the manifests cover every output the API serves
    assert {"cell_priority.csv", "decision_summary.json", "planting_plans_by_budget.csv", "planting_budget_curve.csv"} <= set(part_a["output_hashes"])
    assert {"air_summary.json", "air_warning_holdout_2026.csv", "air_pm25_holdout_2026.csv", "air_burn_season_by_year.csv"} <= set(part_b["output_hashes"])


@needs_manifests
def test_api_reports_the_run_ids():
    _reset()
    health = TestClient(app).get("/health").json()
    assert RUN_ID.match(health["ml_integrity"]["run_id"]) and RUN_ID.match(health["air_integrity"]["run_id"])
    assert health["air_integrity"]["decision_run_id"] == health["ml_integrity"]["run_id"]
    assert health["air_integrity"]["b3_compatible"] is True


# ---------------------------------------------------------------- Part A

def test_a_part_a_output_edited_after_the_run_is_refused(run_copy):
    plans = pd.read_csv(run_copy / "planting_plans_by_budget.csv")
    plans.loc[0, "planned_trees"] += 1
    plans.to_csv(run_copy / "planting_plans_by_budget.csv", index=False)
    report = integrity.run_checks(run_copy, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    assert not report["servable"]
    check = _check(report, "provenance:outputs")
    assert check["status"] == "error" and "planting_plans_by_budget.csv" in check["detail"]


def test_metadata_from_another_part_a_run_is_refused(run_copy):
    meta = json.loads((run_copy / "run_metadata.json").read_text(encoding="utf-8"))
    meta["run_at_utc"] = "2026-12-03T17:14:59Z"   # the superseded run
    (run_copy / "run_metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    report = integrity.run_checks(run_copy, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    assert not report["servable"] and _check(report, "provenance:run")["status"] == "error"


def test_a_missing_manifest_falls_back_to_the_content_checks(run_copy):
    (run_copy / provenance.PART_A_MANIFEST).unlink()
    report = integrity.run_checks(run_copy, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    assert report["servable"] and _check(report, "provenance:outputs")["status"] == "info"
    assert _check(report, "engine:weights")["status"] == "ok"


# ---------------------------------------------------------------- Part B and the B3 dependency

def test_a_part_b_output_edited_after_the_run_is_refused_and_part_a_still_serves(run_copy):
    warn = pd.read_csv(run_copy / air_integrity.WARNING)
    warn.loc[0, "pm25"] = float(warn.loc[0, "pm25"]) + 1.0
    warn.to_csv(run_copy / air_integrity.WARNING, index=False)
    report = air_integrity.run_checks(run_copy, config.RAW_DATA_DIR / "air")
    assert not report["servable"] and _check(report, "air:outputs")["status"] == "error"
    api = TestClient(app)
    assert api.get("/api/priority/zones").status_code == 200
    assert api.get("/api/air/warning").json()["status"] != "done"


def test_b3_from_another_part_a_run_is_withheld_while_b1_b2_b4_serve(run_copy):
    # Part A re-run (new run ID) while Part B was not: the trees' deposition estimate refers to other plans.
    manifest = json.loads((run_copy / provenance.PART_A_MANIFEST).read_text(encoding="utf-8"))
    manifest["run_id"] = "A-20991231T000000Z-0000000000"
    (run_copy / provenance.PART_A_MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    report = air_integrity.run_checks(run_copy, config.RAW_DATA_DIR / "air")
    assert report["servable"] and report["b3_compatible"] is False
    assert _check(report, "air:b3-dependency")["status"] == "warning"
    api = TestClient(app)
    summary = api.get("/api/air/summary").json()
    assert summary["trees"]["status"] == "unavailable" and summary["trees"]["reason"] == "b3_from_another_decision_run"
    plan = api.get("/api/plan", params={"trees": 100}).json()
    assert plan["allocated_trees"] == 100 and plan["air_benefit"]["status"] == "unavailable"
    assert api.get("/api/air/warning").json()["status"] == "done"     # B2
    assert api.get("/api/air/season").status_code == 200              # B1
    assert api.get("/api/air/burn-seasons").status_code == 200        # B4


def test_b3_built_from_other_planting_files_is_withheld(run_copy):
    summary = json.loads((run_copy / air_integrity.SUMMARY).read_text(encoding="utf-8"))
    summary["b3_trees"]["depends_on"] = {"planting_budget_curve.csv": "0" * 64}
    (run_copy / air_integrity.SUMMARY).write_text(json.dumps(summary), encoding="utf-8")
    report = air_integrity.run_checks(run_copy, config.RAW_DATA_DIR / "air")
    # the summary itself was edited, so the run is refused; the dependency check still names the cause
    assert not report["servable"] and report["b3_compatible"] is False
    assert "planting_budget_curve.csv" in _check(report, "air:b3-dependency")["detail"]


# ---------------------------------------------------------------- runtime optimiser comparison

@needs_manifests
def test_runtime_baselines_reproduce_the_baselines_the_run_saved():
    _reset()
    planting_eval._cache.update(key=None, value=None)  # noqa: SLF001
    result = planting_eval.fair_comparison()
    assert result["run_id"] == integrity.report()["run_id"]
    assert result["baselines_match_saved_run"] is True
    assert all(row["objective_reproduced"] and row["baselines_match_saved_run"] for row in result["budgets"])
