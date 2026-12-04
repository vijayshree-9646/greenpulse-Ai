"""Scientific regression tests: guards on the numbers and claims the app shows.

Two kinds of test live here:

* method tests on synthetic data (AHP validation, scaling, TOPSIS ties, MILP constraints and
  degenerate cases, seeded robustness, headless plotting);
* invariants of the committed 3 December 2026 run in backend/data/ml (integrity checks, AHP weights
  reproducible from the config, honest model comparisons), plus tamper tests that copy that run to
  a temporary folder and prove mixed or edited outputs are detected. The committed files are only read.
"""

import json
import math
import os
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")

from app import config, integrity, ml_details, ml_results, trends_series  # noqa: E402
from ml import decision  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
ML_DIR = BACKEND / "data" / "ml"
CRIT = decision.CRITERIA
HAS_RUN = (ML_DIR / "decision_summary.json").exists()
needs_run = pytest.mark.skipif(not HAS_RUN, reason="committed ML run not present")


def _equal_judgements():
    return {f"{CRIT[i]} vs {CRIT[j]}": 1.0 for i in range(len(CRIT)) for j in range(i + 1, len(CRIT))}


# ---------------------------------------------------------------- AHP


@pytest.mark.parametrize("mutate", [
    lambda j: j.update({"vegetation_deficit vs heat": 1.0}),          # duplicate pair, reversed orientation
    lambda j: j.update({"heat vs heat": 1.0}),                        # self-comparison
    lambda j: j.update({"heat vs rainfall": 3.0}),                    # unknown criterion
    lambda j: j.update({"heat-built_up": 3.0}),                       # malformed key
    lambda j: j.update({"heat vs built_up": True}),                   # bool is not a judgement
    lambda j: j.update({"heat vs built_up": "3"}),                    # strings are not accepted
    lambda j: j.update({"heat vs built_up": float("nan")}),
    lambda j: j.update({"heat vs built_up": float("inf")}),
    lambda j: j.update({"heat vs built_up": 0.0}),
    lambda j: j.update({"heat vs built_up": -3.0}),
    lambda j: j.update({"heat vs built_up": 10.0}),                   # above Saaty 9
    lambda j: j.update({"heat vs built_up": 1 / 10}),                 # below Saaty 1/9
    lambda j: j.pop("heat vs built_up"),                              # missing pair
], ids=["duplicate", "self", "unknown", "malformed", "bool", "string", "nan", "inf", "zero", "negative",
        "above-9", "below-1/9", "missing"])
def test_pairwise_matrix_rejects_invalid_judgements(mutate):
    judgements = _equal_judgements()
    mutate(judgements)
    with pytest.raises(ValueError):
        decision.pairwise_matrix(judgements, CRIT)


def test_pairwise_matrix_is_reciprocal_and_weights_are_normalised():
    rng = np.random.default_rng(3)
    judgements = {key: float(rng.choice([1 / 5, 1 / 3, 1, 3, 5])) for key in _equal_judgements()}
    M = decision.pairwise_matrix(judgements, CRIT)
    np.testing.assert_allclose(M * M.T, np.ones_like(M))
    np.testing.assert_allclose(np.diag(M), 1.0)
    res = decision.ahp_weights(M)
    assert res["weights"].sum() == pytest.approx(1.0)
    assert np.all(res["weights"] > 0)
    assert res["lambda_max"] >= len(CRIT) - 1e-9  # Saaty: lambda_max >= n for positive reciprocal matrices


@needs_run
def test_committed_weights_are_reproducible_from_the_config():
    """The weights the app serves equal the eigenvector of the judgements in decision_config.json."""
    cfg = decision.load_config()
    res = decision.ahp_weights(decision.pairwise_matrix(cfg["ahp"]["judgements"], CRIT))
    saved = json.loads((ML_DIR / "decision_summary.json").read_text(encoding="utf-8"))["ahp"]
    for key, weight in zip(CRIT, res["weights"]):
        assert saved["weights"][key] == pytest.approx(weight, abs=1e-5)
    assert saved["consistency_ratio"] == pytest.approx(res["consistency_ratio"], abs=1e-5)
    assert saved["consistency_ratio"] < 0.10


# ---------------------------------------------------------------- scaling, TOPSIS, ranking


def test_robust_scale_bounds_constant_and_missing_values():
    values = pd.Series(list(np.arange(200, dtype=float)) + [100_000.0, np.nan])
    scaled = decision._robust_scale(values)  # noqa: SLF001
    finite = scaled.dropna()
    assert finite.min() == pytest.approx(0.0) and finite.max() == pytest.approx(100.0)
    assert finite.is_monotonic_increasing                     # order preserved
    assert np.isnan(scaled.iloc[-1])                          # missing stays missing
    assert scaled.iloc[-2] == pytest.approx(100.0)            # the outlier is clipped to the 98th percentile ...
    assert scaled.iloc[100] == pytest.approx(50.0, abs=2.0)   # ... so it does not squash ordinary cells towards 0
    constant = decision._robust_scale(pd.Series([4.0, 4.0, np.nan]))  # noqa: SLF001
    assert constant.iloc[0] == 50.0 and np.isnan(constant.iloc[2])


def test_topsis_ties_and_degenerate_matrix():
    S = np.array([[60, 40, 20, 10], [60, 40, 20, 10], [10, 10, 10, 10]], dtype=float)
    closeness = decision.topsis(S, np.full(4, 0.25))
    assert closeness[0] == pytest.approx(closeness[1])        # identical cells tie
    assert closeness[0] > closeness[2]
    flat = decision.topsis(np.zeros((3, 4)), np.full(4, 0.25))
    assert np.all(np.isfinite(flat))                          # no division by zero


def test_ranks_give_ties_the_same_rank():
    assert decision._ranks(np.array([3.0, 3.0, 1.0])).tolist() == [1, 1, 3]  # noqa: SLF001


def test_rank_stability_is_seeded_and_bounded():
    rng = np.random.default_rng(0)
    S = rng.uniform(0, 100, (50, 4))
    w = np.array([0.4, 0.3, 0.2, 0.1])
    a = decision.rank_stability(S, w, runs=200, concentration=50, k=10, seed=7)
    b = decision.rank_stability(S, w, runs=200, concentration=50, k=10, seed=7)
    np.testing.assert_array_equal(a["top_k_probability"], b["top_k_probability"])
    assert np.all((a["top_k_probability"] >= 0) & (a["top_k_probability"] <= 1))
    assert a["top_k_probability"].sum() == pytest.approx(10)  # exactly k cells are in the top k per draw
    assert np.all(a["rank_p05"] <= a["rank_p95"])


# ---------------------------------------------------------------- planting MILP


def _p(**over):
    p = {"min_trees_per_site": 10, "max_zone_share_of_trees": 0.4, "milp_time_limit_s": 30}
    p.update(over)
    return p


def test_milp_plants_nothing_when_no_site_can_hold_the_minimum():
    sol = decision.solve_plan(np.ones(5), np.array([3, 5, 9, 0, 9]), np.array(list("ABCAB")), _p(), budget=100)
    assert sol["trees"].sum() == 0 and sol["objective"] == 0.0


def test_milp_budget_below_minimum_site_plants_nothing():
    sol = decision.solve_plan(np.ones(6), np.full(6, 50), np.array(list("ABCABC")), _p(), budget=9)
    assert sol["trees"].sum() == 0


def test_milp_zone_cap_cannot_be_met_by_a_single_zone():
    """With one zone and a 40% share cap the only feasible plan is no trees: never a cap violation."""
    sol = decision.solve_plan(np.ones(4), np.full(4, 50), np.array(["A"] * 4), _p(), budget=100)
    assert sol["trees"].sum() == 0


def test_milp_constraints_hold_across_budgets():
    rng = np.random.default_rng(11)
    n = 40
    benefit, cap = rng.uniform(0.1, 1, n), rng.integers(0, 40, n)
    zones = np.array(list("ABCDE"))[rng.integers(0, 5, n)]
    for budget in (50, 100, 200, 400):
        t = decision.solve_plan(benefit, cap, zones, _p(), budget)["trees"]
        assert t.sum() <= budget
        assert np.all(t <= cap)
        assert np.all((t == 0) | (t >= 10))
        if t.sum():
            assert pd.Series(t, index=zones).groupby(level=0).sum().max() / t.sum() <= 0.4 + 1e-9


# ---------------------------------------------------------------- integrity of the committed run


@needs_run
def test_committed_run_passes_every_integrity_check():
    report = integrity.run_checks(ML_DIR, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    assert report["servable"] and report["status"] == "ok", report["errors"]
    assert not [c for c in report["checks"] if c["status"] in ("error", "warning")]
    matched = [row for row in report["inputs"] if row["status"] == "match"]
    assert len(matched) >= 4                                   # Sentinel-2, Landsat, master grid, AHP config


@pytest.fixture()
def run_copy(tmp_path):
    if not HAS_RUN:
        pytest.skip("committed ML run not present")
    target = tmp_path / "ml"
    target.mkdir()
    for path in ML_DIR.iterdir():
        if path.is_file():
            shutil.copy2(path, target / path.name)
    return target


def _check(report, check_id):
    return [c for c in report["checks"] if c["id"] == check_id]


def test_edited_priority_is_detected_as_a_mixed_run(run_copy):
    frame = pd.read_csv(run_copy / "cell_priority.csv")
    frame.loc[0, "priority_score"] += 1.0
    frame.to_csv(run_copy / "cell_priority.csv", index=False)
    report = integrity.run_checks(run_copy, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    assert not report["servable"]
    assert _check(report, "engine:weights")[0]["status"] == "error"          # the content check names the cause
    if (run_copy / "run_manifest.json").exists():                             # and the fingerprint names the file
        assert _check(report, "provenance:outputs")[0]["status"] == "error"


def test_weights_from_another_run_are_detected(run_copy):
    summary = json.loads((run_copy / "decision_summary.json").read_text(encoding="utf-8"))
    summary["ahp"]["weights"] = {"heat": 0.25, "vegetation_deficit": 0.25, "confirmed_decline": 0.25, "built_up": 0.25}
    (run_copy / "decision_summary.json").write_text(json.dumps(summary), encoding="utf-8")
    assert not integrity.run_checks(run_copy, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)["servable"]


def test_plan_over_capacity_is_flagged(run_copy):
    plans = pd.read_csv(run_copy / "planting_plans_by_budget.csv")
    curve = pd.read_csv(run_copy / "planting_budget_curve.csv")
    budget = int(curve["tree_budget"].iloc[0])
    row = plans.index[plans["tree_budget"] == budget][0]
    plans.loc[row, "planned_trees"] += 10_000
    plans.to_csv(run_copy / "planting_plans_by_budget.csv", index=False)
    report = integrity.run_checks(run_copy, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    assert _check(report, "plan:constraints")[0]["status"] == "warning"


def test_changed_input_marks_the_run_stale(run_copy):
    meta = json.loads((run_copy / "run_metadata.json").read_text(encoding="utf-8"))
    name = next(iter(meta["dataset_sha256"]))
    meta["dataset_sha256"][name] = "0" * 64
    (run_copy / "run_metadata.json").write_text(json.dumps(meta), encoding="utf-8")
    manifest_path = run_copy / "run_manifest.json"
    if manifest_path.exists():  # a consistent run whose recorded input differs from today's file, not a hand edit
        from ml.provenance import file_sha256

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["output_hashes"]["run_metadata.json"] = file_sha256(run_copy / "run_metadata.json")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    report = integrity.run_checks(run_copy, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    assert report["status"] == "stale" and name in report["stale_inputs"]
    assert report["servable"]                                   # stale is disclosed, not hidden


def test_missing_required_output_is_not_servable(run_copy):
    (run_copy / "decision_summary.json").unlink()
    report = integrity.run_checks(run_copy, config.RAW_DATA_DIR, integrity.DECISION_CONFIG_PATH)
    assert report["status"] == "error" and not report["servable"]


def test_api_refuses_a_mixed_run(run_copy, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    frame = pd.read_csv(run_copy / "cell_priority.csv")
    frame.loc[0, "priority_score"] += 5.0
    frame.to_csv(run_copy / "cell_priority.csv", index=False)
    monkeypatch.setattr(ml_results, "ML_DIR", run_copy)
    ml_results._cache.update(key=None, summary=None, cells=None)  # noqa: SLF001
    response = TestClient(app).get("/api/priority/zones")
    assert response.status_code == 503
    detail = response.json()["detail"]
    assert "integrity checks" in detail and ("mixed" in detail or "edited" in detail)


# ---------------------------------------------------------------- honest reporting of the saved models


@needs_run
def test_model_details_are_finite_json_and_keep_negative_results():
    details = ml_details.ml_details()
    json.dumps(details, allow_nan=False)
    lc = details["landcover"]
    baseline = next(m for m in lc["local_models"] if m["family"] == "baseline")
    selected = next(m for m in lc["local_models"] if m["selected"])
    assert baseline["accuracy_6"] > selected["accuracy_6"]      # the simpler baseline wins: shown, not hidden
    assert "test points" in lc["selection_note"]
    for row in lc["earth_engine"]:
        assert len(row["class_order"]) == row["classes"]
        if row["confusion_matrix"]:
            assert len(row["confusion_matrix"]) == row["classes"]
    forecast = details["forecast"]
    assert "not forecasts of 2026" in forecast["note"]
    assert forecast["protocol"]["model_selection_year"] < forecast["protocol"]["final_test_year"]
    for target in forecast["targets"].values():
        assert target["spatial_holdout"]["model"] == target["best_model"]
    assert "not air temperature" in details["heat"]["interpretation"]


@needs_run
def test_headline_wording_does_not_overclaim():
    cards = {card["id"]: card for card in ml_results.ml_summary()["headline"]}
    assert "hindcast" in cards["forecast"]["label"]
    assert "not air temperature" in cards["cooling"]["detail"] and "not proof" in cards["cooling"]["detail"]
    assert cards["plan"]["label"].startswith("Modelled")
    assert "not confirmed" in cards["decline"]["detail"]
    # The committed run has no Sentinel-2 decline that survives FDR correction; the headline must say so.
    assert "none survives false-discovery-rate correction" in cards["decline"]["detail"]


# ---------------------------------------------------------------- observed series


@needs_run
def test_monthly_series_is_the_area_weighted_mean_of_scored_cells():
    series = trends_series.monthly_series("campus")
    assert series["available"]
    first = series["series"][0]
    raw = pd.read_csv(next((config.RAW_DATA_DIR / "gee").glob("gp_cells_monthly_ndvi_*.csv")))
    raw["cell_id"] = raw["cell_id"].astype(str).str.strip()
    scored = set(pd.read_csv(ML_DIR / "cell_priority.csv")["cell_id"].astype(str))
    month = raw[(raw["year"] == first["year"]) & (raw["month"] == first["month"]) & raw["cell_id"].isin(scored)
                & (raw["valid_fraction"] >= 0.5)].dropna(subset=["ndvi"])
    expected = float((month["ndvi"] * month["cell_area_m2"]).sum() / month["cell_area_m2"].sum())
    assert first["ndvi"] == pytest.approx(expected, abs=1e-4)
    assert first["cells"] == month["cell_id"].nunique()


@needs_run
def test_series_reject_unknown_and_excluded_cells():
    with pytest.raises(trends_series.SeriesNotFound):
        trends_series.lst_series("zone", "Z99")
    master = pd.read_csv(config.RAW_DATA_DIR / "thapar_50m_master_current_2025.csv")
    fragment = master.loc[pd.to_numeric(master["cell_area_m2"], errors="coerce") < 1000, "cell_id"].astype(str).iloc[0]
    with pytest.raises(trends_series.SeriesNotFound):
        trends_series.monthly_series("cell", fragment)
    with pytest.raises(ValueError):
        trends_series.monthly_series("zone", None)


# ---------------------------------------------------------------- runtime safety


def test_pipeline_plots_headless():
    import ml  # noqa: F401 - importing the package sets the backend default
    from ml.models import headless_pyplot

    assert os.environ.get("MPLBACKEND", "").lower() == "agg" or "agg" in os.environ.get("MPLBACKEND", "").lower()
    plt = headless_pyplot()
    import matplotlib

    assert "agg" in matplotlib.get_backend().lower()
    plt.close("all")


def test_mcp_tool_failure_returns_a_clean_error(monkeypatch):
    from app import engine, mcp_server

    def broken(*_args, **_kwargs):
        raise engine.EngineUnavailable("integrity check failed")

    monkeypatch.setattr(mcp_server, "run_tool", broken)
    monkeypatch.setattr(mcp_server, "AnalysisSnapshot", lambda: None)
    result = mcp_server.execute("get_zone_rankings", {})
    assert result.is_error
    assert "Decision engine unavailable" in result.content[0].text and "Traceback" not in result.content[0].text

    def crash(*_args, **_kwargs):
        raise RuntimeError("secret path C:/x")

    monkeypatch.setattr(mcp_server, "run_tool", crash)
    result = mcp_server.execute("get_zone_rankings", {})
    assert result.is_error and "secret" not in result.content[0].text


@needs_run
def test_copilot_context_validates_budget_and_model_section():
    from app.ai.context import ClientContext, validate_context
    from app.ai.tools import AnalysisSnapshot
    from app import engine

    budget = engine.plan_budgets()[0]
    good = validate_context(ClientContext(page="planting", planting_budget=budget), AnalysisSnapshot())
    assert good.planting_budget == budget and f"{budget} trees" in good.prompt_block()
    bad = validate_context(ClientContext(page="planting", planting_budget=budget + 1), AnalysisSnapshot())
    assert bad.planting_budget is None and bad.notes
    section = validate_context(ClientContext(page="models", model_section="landcover"), AnalysisSnapshot())
    assert section.model_section == "landcover" and "land-cover" in section.prompt_block()
    ignored = validate_context(ClientContext(page="overview", model_section="landcover"), AnalysisSnapshot())
    assert ignored.model_section is None
    assert math.isfinite(sum(good.numbers()))


# ---------------------------------------------------------------- copilot answer checks


def test_answer_checker_reads_thousands_separators():
    from app.ai.verify import extract_figures, verify_figures

    # Seen in a live answer: "5,310.6 compared to 5,043" was checked as "310.6" and "043".
    assert extract_figures("an objective of 5,310.6 compared to the greedy 5,043") == ["5310.6", "5043"]
    assert extract_figures("Indian grouping: 1,00,000 trees") == ["100000"]
    assert extract_figures("budgets of 50, 100 and 200 trees") == ["50", "100", "200"]
    assert extract_figures("cell C_12636,67180 has priority 86.2") == ["86.2"]
    result = verify_figures("objective 5,310.6 vs greedy 5,043", [{"milp_objective": 5310.58458, "greedy": 5043.00887}])
    assert result == {"status": "verified", "checked": 2, "unverified": []}
