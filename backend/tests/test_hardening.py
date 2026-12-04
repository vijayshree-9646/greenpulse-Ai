"""Regression tests for the scientific hardening of Parts A and B.

Each test pins one rule that the hardening introduced, so a later change cannot quietly undo it:
next-day pairs split by target date, training-only model selection, constraint-matched planting
baselines, B3 driven by allocated trees, and Part B failures that never break Part A.
Synthetic data where the rule is about the method; the committed run where it is about the outputs.
"""

import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")
pytest.importorskip("scipy")

from fastapi.testclient import TestClient  # noqa: E402

from app import air, air_integrity, config, engine, ml_results, planting_eval  # noqa: E402
from app.main import app  # noqa: E402
from ml import air_benefit, air_models as am, decision, forecast, gee_models  # noqa: E402
from ml.planting_baselines import compare_plan, constrained_greedy, validate_plan  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
ML_DIR = BACKEND / "data" / "ml"
HAS_RUN = (ML_DIR / "decision_summary.json").exists() and (ML_DIR / "air_summary.json").exists()
needs_run = pytest.mark.skipif(not HAS_RUN, reason="committed ML and air runs not present")


# ---------------------------------------------------------------- B2: next-day pairs


def _daily(station, dates, pm25):
    dates = pd.to_datetime(pd.Series(dates))
    return pd.DataFrame({
        "location_id": station, "date": dates.dt.strftime("%Y-%m-%d"), "pm25": pm25, "pm25_cams": np.nan,
        "doy_sin": np.sin(2 * np.pi * dates.dt.dayofyear / 365.25), "doy_cos": np.cos(2 * np.pi * dates.dt.dayofyear / 365.25),
        "weekend": (dates.dt.dayofweek >= 5).astype(int), "diwali_window": 0,
        "month": dates.dt.month, "year": dates.dt.year,
    })


def _weather(d):
    w = d[["location_id", "date"]].copy()
    for c in am.WEATHER:
        w[c] = 1.0
    return w


def test_pair_issued_30_sep_targets_1_oct_and_belongs_to_the_holdout():
    d = _daily(1, ["2026-09-29", "2026-09-30", "2026-10-01"], [50.0, 70.0, 80.0])
    p = am.build_pairs(d, _weather(d))
    assert list(p["issue_date"]) == ["2026-09-29", "2026-09-30"]
    pair = p[p["issue_date"] == "2026-09-30"].iloc[0]
    assert pair["target_date"] == "2026-10-01" and pair["target_year"] == 2026
    assert pair["pm25_next"] == 80.0 and pair["unhealthy_next"] == 1
    # The split rule keys on the target date: this pair is a holdout pair, not a training pair.
    assert pair["target_date"] >= am.HOLDOUT_START


def test_new_year_pair_belongs_to_the_target_year():
    d = _daily(1, ["2025-12-31", "2026-01-01"], [90.0, 40.0])
    p = am.build_pairs(d, _weather(d))
    assert len(p) == 1
    assert p.iloc[0]["year"] == 2025 and p.iloc[0]["target_year"] == 2026
    assert p.iloc[0]["unhealthy_next"] == 0


def test_missing_next_day_drops_the_pair_instead_of_labelling_it_clean():
    d = _daily(1, ["2026-01-01", "2026-01-03", "2026-01-04"], [70.0, 70.0, np.nan])
    p = am.build_pairs(d, _weather(d))
    # 1 Jan -> 2 Jan: no observation; 3 Jan -> 4 Jan: observation is NaN. Neither becomes a "no exceedance" label.
    assert p.empty


def test_duplicate_station_days_are_refused():
    d = _daily(1, ["2026-01-01", "2026-01-01", "2026-01-02"], [70.0, 71.0, 72.0])
    with pytest.raises(ValueError, match="duplicate station-days"):
        am.build_pairs(d, _weather(d.drop_duplicates(["location_id", "date"])))


def test_b2_trains_on_targets_before_october_and_tests_from_october():
    rng = np.random.default_rng(0)
    dates = pd.date_range("2024-01-01", "2026-12-31", freq="D")
    frames = []
    for station, (lat, lon) in {1: (30.3, 76.4), 2: (30.9, 75.8)}.items():
        frame = _daily(station, dates, np.exp(rng.normal(4.0, 0.5, len(dates))))
        frame["pm25_cams"] = frame["pm25"] * rng.uniform(0.6, 1.4, len(dates))
        frame["lat"], frame["lon"] = lat, lon
        for c in am.FIRE:
            frame[c] = rng.poisson(3, len(dates)).astype(float)
        frames.append(frame)
    d = pd.concat(frames, ignore_index=True)
    weather = _weather(d)
    for c in am.WEATHER:
        weather[c] = rng.normal(0, 1, len(weather))
        d[c] = weather[c].to_numpy()                                   # the issue day's own weather (issue-time features)
    summary, test = am.run_b2(d, weather)
    assert summary["train_target_dates"][1] == "2026-09-30"
    assert summary["holdout_target_dates"][0] == "2026-10-01"
    assert summary["holdout_issue_dates"][0] == "2026-09-30"          # issued in September, scored as holdout
    assert (test["target_date"] >= am.HOLDOUT_START).all()
    assert summary["leave_one_year_out_grouping"] == "target year"
    assert summary["split_rule"].startswith("by target date")


# ---------------------------------------------------------------- B2 metrics


@pytest.mark.parametrize("prob", [[0.2, np.nan, 0.4, 0.5], [0.2, 1.2, 0.4, 0.5], [-0.1, 0.3, 0.4, 0.5]])
def test_metrics_refuse_invalid_probabilities(prob):
    with pytest.raises(ValueError, match="within \\[0, 1\\]"):
        am._cls_metrics(np.array([1, 0, 1, 0]), np.array(prob))  # noqa: SLF001


def test_single_class_holdout_reports_why_auc_is_missing():
    out = am._cls_metrics(np.array([1, 1, 1]), np.array([0.9, 0.6, 0.4]))  # noqa: SLF001
    assert "auc" not in out and "brier" not in out
    assert "only one outcome class" in out["single_class_note"]


# ---------------------------------------------------------------- B1: baselines see training data only


def test_forward_chaining_trains_only_on_earlier_years(monkeypatch):
    seen = []

    def fake_fit_predict(model, train, test, cols):
        seen.append((int(train["year"].max()), set(test["year"])))
        return None, np.full(len(test), 50.0)

    monkeypatch.setattr(am, "_fit_predict", fake_fit_predict)
    dates = pd.date_range("2019-01-01", "2022-12-31", freq="7D")
    d = pd.concat([_daily(s, dates, 60.0) for s in (1, 2)], ignore_index=True)
    result = am._forward_chain(d, [2020, 2021, 2022])  # noqa: SLF001
    assert result["years"] == [2020, 2021, 2022]
    assert seen and all(last < min(test_years) for last, test_years in seen)


def test_unseen_station_gets_the_training_month_mean_not_its_own_history():
    train = pd.DataFrame({"location_id": [1, 1, 2, 2], "month": [10, 11, 10, 11], "pm25": [100.0, 80.0, 60.0, 40.0]})
    test = pd.DataFrame({"location_id": [3, 3], "month": [10, 11], "pm25": [999.0, 999.0]})
    assert list(am._station_month_clim(train, test)) == [80.0, 60.0]  # noqa: SLF001


# ---------------------------------------------------------------- B3: driven by allocated trees


def test_b3_scales_with_allocated_trees_and_handles_zero():
    one = air_benefit.plan_benefit(100, 25.0, 60.0)
    two = air_benefit.plan_benefit(200, 25.0, 60.0)
    for scenario in air_benefit.SCENARIOS:
        assert two["removal_kg_per_year"][scenario] == pytest.approx(2 * one["removal_kg_per_year"][scenario])
    low, central, high = (one["removal_kg_per_year"][k] for k in air_benefit.SCENARIOS)
    assert 0 < low < central < high
    zero = air_benefit.plan_benefit(0, 25.0, 60.0)
    assert zero["new_canopy_m2"] == 0 and all(v == 0 for v in zero["removal_kg_per_year"].values())


@pytest.mark.parametrize("trees, per_tree, conc", [(-1, 25.0, 60.0), (10.5, 25.0, 60.0), (float("nan"), 25.0, 60.0),
                                                   (None, 25.0, 60.0), (100, -5.0, 60.0), (100, 25.0, float("inf"))])
def test_b3_rejects_invalid_inputs_instead_of_defaulting(trees, per_tree, conc):
    with pytest.raises(air_benefit.AirBenefitError):
        air_benefit.plan_benefit(trees, per_tree, conc)


def test_b3_rejects_missing_or_impossible_assumptions():
    with pytest.raises(air_benefit.AirBenefitError):
        air_benefit.plan_benefit(100, 25.0, 60.0, {"deposition_velocity_cm_s": None, "leaf_area_index": None, "resuspension_share": 0.5})
    with pytest.raises(air_benefit.AirBenefitError):
        air_benefit.plan_benefit(100, 25.0, 60.0, {**air_benefit.DEFAULT_ASSUMPTIONS, "resuspension_share": 1.5})


@needs_run
def test_b3_is_identical_on_every_surface():
    for budget in engine.plan_budgets():
        plan = engine.plan(budget)
        block = air.tree_benefit(budget)
        assert plan["air_benefit"] == block
        assert block["requested_trees"] == budget and block["allocated_trees"] == plan["allocated_trees"]
    default = air.tree_benefit(engine.default_budget())
    summary_plan = air.summary()["trees"]["plan_kg_per_year"]
    for scenario in ("low", "central", "high"):
        assert round(default["removal_kg_per_year"][scenario], 1) == summary_plan[scenario]
    assert air.tree_benefit(7) is None                                  # unsupported budget: no invented plan


@needs_run
def test_b3_is_identical_for_the_copilot_and_the_mcp_server():
    """The figures Gemini and MCP clients receive, and the grounded facts the answer is checked against, equal the API's."""
    from app import mcp_server
    from app.ai.tools import AnalysisSnapshot, run_tool

    api = TestClient(app)
    for budget in engine.plan_budgets():
        expected = api.get("/api/plan", params={"trees": budget}).json()["air_benefit"]["removal_kg_per_year"]
        _, plan_payload = run_tool("get_planting_plan", {"trees": budget}, AnalysisSnapshot(lambda: {}))
        _, trees_payload = run_tool("get_tree_air_benefit", {"trees": budget}, AnalysisSnapshot(lambda: {}))
        assert plan_payload["air_benefit_kg_per_year"] == expected
        mcp = mcp_server.execute("get_planting_plan", {"trees": budget}).structured_content["data"]
        assert mcp["air_benefit_kg_per_year"] == expected
        for payload in (plan_payload, trees_payload):
            facts = {row[1]: row[2] for row in payload["verified_facts"]["rows"] if row[0] == f"b3.plan_removal_kg_per_year@{budget}"}
            assert facts == {f"{budget}-tree plan, {level}": round(expected[level], 1) for level in ("low", "central", "high")}


@needs_run
def test_trees_endpoint_validates_the_budget():
    api = TestClient(app)
    body = api.get("/api/air/trees", params={"trees": 100}).json()
    assert body["status"] == "done" and body["allocated_trees"] == 100
    assert body["removal_kg_per_year"] == air.tree_benefit(100)["removal_kg_per_year"]
    assert api.get("/api/air/trees", params={"trees": 7}).status_code == 404
    assert api.get("/api/air/trees", params={"trees": 0}).status_code == 422


@needs_run
def test_network_endpoint_lists_monitors_without_modelled_values():
    body = TestClient(app).get("/api/air/network").json()
    assert body["status"] == "done" and len(body["monitors"]) == 24
    for row in body["monitors"]:
        assert row["station_days"] > 0 and row["first_date"] <= row["last_date"]
        assert not {"pred_gradient_boosting", "fire_contribution", "prob_gradient_boosting"} & set(row)
    assert sum(1 for row in body["monitors"] if row["in_2026_holdout"]) == 4


# ---------------------------------------------------------------- Part B failures never break Part A


@pytest.fixture()
def run_copy(tmp_path, monkeypatch):
    if not HAS_RUN:
        pytest.skip("committed ML and air runs not present")
    target = tmp_path / "ml"
    shutil.copytree(ML_DIR, target, ignore=shutil.ignore_patterns("candidate*", "__pycache__"))
    monkeypatch.setattr(ml_results, "ML_DIR", target)
    ml_results._cache.update(key=None, summary=None, cells=None)  # noqa: SLF001
    air._cache.update(key=None, data={})  # noqa: SLF001
    air_integrity._cache.update(key=None)  # noqa: SLF001
    yield target
    ml_results._cache.update(key=None, summary=None, cells=None)  # noqa: SLF001
    air._cache.update(key=None, data={})  # noqa: SLF001
    air_integrity._cache.update(key=None)  # noqa: SLF001


def _air_check(report, check_id):
    return next(c for c in report["checks"] if c["id"] == check_id)


def test_corrupt_air_results_leave_part_a_working(run_copy):
    warn = pd.read_csv(run_copy / air_integrity.WARNING)
    warn.loc[0, "prob_gradient_boosting"] = 1.5
    warn.to_csv(run_copy / air_integrity.WARNING, index=False)
    api = TestClient(app)
    health = api.get("/health").json()
    assert health["engine_available"] is True and health["air_quality_models_available"] is False
    assert api.get("/api/priority/zones").status_code == 200
    plan = api.get("/api/plan", params={"trees": 200})
    assert plan.status_code == 200 and plan.json()["allocated_trees"] == 200
    assert plan.json()["air_benefit"]["status"] != "done"            # B3 withheld, the plan is still served
    assert api.get("/api/air/warning").json()["status"] != "done"


def test_air_run_with_a_mismatched_denominator_is_not_servable(run_copy):
    summary = json.loads((run_copy / air_integrity.SUMMARY).read_text(encoding="utf-8"))
    summary["b2_warning"]["pairs_holdout"] += 1
    (run_copy / air_integrity.SUMMARY).write_text(json.dumps(summary), encoding="utf-8")
    report = air_integrity.run_checks(run_copy, config.RAW_DATA_DIR / "air")
    assert not report["servable"] and _air_check(report, "air:warning-n")["status"] == "error"


def test_b3_built_from_another_planting_run_is_flagged(run_copy):
    summary = json.loads((run_copy / air_integrity.SUMMARY).read_text(encoding="utf-8"))
    summary["b3_trees"]["depends_on"] = {"planting_budget_curve.csv": "0" * 64}
    (run_copy / air_integrity.SUMMARY).write_text(json.dumps(summary), encoding="utf-8")
    check = _air_check(air_integrity.run_checks(run_copy, config.RAW_DATA_DIR / "air"), "air:b3-dependency")
    assert check["status"] == "warning" and "planting_budget_curve.csv" in check["detail"]


def test_ahp_criteria_never_include_air_quality():
    config_criteria = json.loads((BACKEND / "ml" / "decision_config.json").read_text(encoding="utf-8"))["criteria"]
    names = set(decision.CRITERIA) | set(engine.CRITERION_KEYS) | set(config_criteria)
    assert names == {"heat", "vegetation_deficit", "confirmed_decline", "built_up"}
    assert not any("pm" in name or "air" in name for name in names)


# ---------------------------------------------------------------- Part A: training-only selection


def test_landcover_choice_does_not_depend_on_test_labels(tmp_path, monkeypatch):
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier

    # Same candidates and selection rule, smaller ensembles so the test runs in seconds.
    monkeypatch.setattr(gee_models, "RandomForestClassifier", lambda **kw: RandomForestClassifier(**{**kw, "n_estimators": 25}))
    monkeypatch.setattr(gee_models, "HistGradientBoostingClassifier", lambda **kw: HistGradientBoostingClassifier(**{**kw, "max_iter": 25}))
    monkeypatch.setattr(gee_models, "HAS_XGBOOST", False)
    rng = np.random.default_rng(5)
    rows = []
    for cls in range(7):
        for k in range(40):
            row = {f: rng.normal(cls, 1.5) for f in gee_models.LANDCOVER_FEATURES}
            row.update({"class": cls, "lon": 76.3 + k * 0.003, "lat": 30.3, "block_id": k % 10,
                        "split": "test" if k % 10 < 3 else "train"})
            rows.append(row)
    frame = pd.DataFrame(rows)
    choices = []
    for shuffle in (False, True):
        sample = frame.copy()
        if shuffle:
            test = sample["split"] == "test"
            sample.loc[test, "class"] = rng.permutation(sample.loc[test, "class"].to_numpy())
        out = tmp_path / ("shuffled" if shuffle else "original")
        out.mkdir()
        path = out / "gp_landcover_samples_2025.csv"
        sample.to_csv(path, index=False)
        master = pd.DataFrame({"cell_id": [f"C_{i},1" for i in range(20)], "zone_id": "Z01", "included": True,
                               "built_up_percent": 100.0, "tree_percent": 0.0})
        selection = gee_models.run_landcover(path, None, None, master, out)["model_selection"]
        choices.append((selection["selected"], json.dumps(selection["fold_scores"], sort_keys=True)))
    assert choices[0] == choices[1]


@needs_run
def test_the_land_cover_caveat_follows_the_runs_own_selection_rule():
    # The 4 Dec 2026 run selects on training-only spatial CV; the Models page and the model card must not repeat the
    # superseded run's "chosen on the test points" caveat (found on the page during the final screenshot review).
    from app import ml_details

    lc = ml_details.ml_details()["landcover"]
    assert lc["selection_on_test"] is False
    assert "training points only" in lc["selection_note"] and "same test points" not in lc["selection_note"]
    card = next(c for c in ml_results.ml_summary()["model_cards"] if c["id"] == "M5")
    assert "training points only" in card["limitations"] and "same test points" not in card["limitations"]
    legacy = {"models": {}, "best_model": "hist_gradient_boosting"}  # a run without a model_selection record
    assert ml_results.landcover_selected_on_test(legacy) is True
    assert "same test points" in ml_results.landcover_selection_note(legacy)


def test_forecast_reselection_never_sees_held_out_blocks(monkeypatch):
    from sklearn.linear_model import LinearRegression
    from sklearn.model_selection import GroupKFold

    rng = np.random.default_rng(2)
    cells = [f"c{i}" for i in range(60)]
    coords = pd.DataFrame({"x_m": [(i % 10) * 60.0 for i in range(60)], "y_m": [(i // 10) * 60.0 for i in range(60)]}, index=cells)
    rows = pd.DataFrame([{"cell_id": c, "target_year": y, "f1": rng.normal(), "persistence": rng.normal(),
                          "target": rng.normal()} for c in cells for y in range(2020, 2026)])
    seen = []

    def fake_select(train_sel, val, features):
        seen.append(set(train_sel["block"]) | set(val["block"]))
        return "linear", 0, 0.0

    monkeypatch.setattr(forecast, "_select_on_validation", fake_select)
    monkeypatch.setattr(forecast, "regressor_grid", lambda: {"linear": [LinearRegression()]})
    result = forecast._spatial_holdout_reselected(rows, ["f1"], coords)  # noqa: SLF001
    blocked = rows.assign(block=forecast._blocks(rows, coords))  # noqa: SLF001
    test_rows = blocked[blocked["target_year"] == forecast.TEST_YEAR]
    folds = [set(test_rows.iloc[te]["block"]) for _, te in GroupKFold(n_splits=5).split(test_rows, groups=test_rows["block"])]
    assert len(seen) == len(folds) == 5
    for visible, held in zip(seen, folds):
        assert visible and not visible & held
    assert result["selection"].startswith("family and configuration re-selected in every fold")


# ---------------------------------------------------------------- M8: fair planting baselines


def test_validator_finds_each_kind_of_violation():
    cap, zones = np.array([20, 20, 20, 20]), np.array(["A", "A", "B", "C"])
    assert validate_plan([10, 0, 10, 10], cap, zones, 30, 10, 0.4)["feasible"]
    cases = {
        "above their capacity": [25, 0, 10, 10],
        "below the minimum": [5, 0, 10, 10],
        "for a budget of": [20, 0, 20, 20],
        "cap 40%": [10, 10, 10, 0],
        "not integers": [10.5, 0, 10, 10],
        "negative": [-10, 0, 10, 10],
    }
    for phrase, trees in cases.items():
        result = validate_plan(trees, cap, zones, 40 if phrase != "for a budget of" else 50, 10, 0.4)
        assert not result["feasible"] and any(phrase in v for v in result["violations"]), (phrase, result)


@pytest.mark.parametrize("seed", range(6))
def test_constrained_baselines_are_always_feasible(seed):
    rng = np.random.default_rng(seed)
    n = 40
    capacity = rng.integers(0, 60, n)
    zones = rng.choice(list("ABCDE"), n)
    value = rng.uniform(0, 1, n)
    for budget in (20, 50, 200, 400):
        for order in (np.argsort(-value), rng.permutation(n)):
            trees = constrained_greedy(order, capacity, zones, value, budget, 10, 0.4)
            assert validate_plan(trees, capacity, zones, budget, 10, 0.4)["feasible"]


def test_a_plan_below_a_feasible_heuristic_is_reported():
    capacity, zones = np.array([30, 30, 30, 30]), np.array(["A", "B", "C", "D"])
    benefit = np.array([4.0, 3.0, 2.0, 1.0])
    worse = np.array([0, 0, 20, 20])                                    # feasible but clearly below greedy
    result = compare_plan(worse, benefit, benefit, capacity, zones, 40, 10, 0.5, random_runs=20)
    assert result["milp"]["feasible"] and not result["milp_not_below_any_feasible_heuristic"]
    assert result["milp_gain_over_greedy_priority_constrained_pct"] < 0


@needs_run
def test_saved_plans_are_feasible_and_never_below_a_feasible_heuristic():
    data = planting_eval.fair_comparison()
    assert data["available"] and data["all_milp_plans_feasible"] and data["milp_never_below_a_feasible_heuristic"]
    for row in data["budgets"]:
        assert row["objective_reproduced"], row["requested_trees"]
        assert row["greedy_priority_constrained"]["feasible"] and row["greedy_benefit_constrained"]["feasible"]
        assert row["milp_gain_over_greedy_priority_constrained_pct"] >= -0.01
        assert row["milp_gain_over_greedy_benefit_constrained_pct"] >= -0.01
        # The historical baseline broke the zone cap; it is kept only as a labelled reference.
        assert not row["greedy_priority_unconstrained_reference"]["feasible"]


@needs_run
def test_every_surface_reports_the_fair_gain():
    fair = planting_eval.for_budget(engine.default_budget())
    summary = engine.plan_summary()
    assert summary["baselines_obey_constraints"] is True
    assert summary["gain_over_greedy_pct"] == pytest.approx(fair["milp_gain_over_greedy_priority_constrained_pct"])
    m8 = next(card for card in ml_results.ml_summary()["model_cards"] if card["id"] == "M8")
    assert m8["metrics"]["gain_over_greedy_pct"] == round(fair["milp_gain_over_greedy_priority_constrained_pct"], 1)
    assert "same constraints" in m8["validation"]
    assert engine.plan(engine.default_budget())["fair_comparison"] == fair


# ---------------------------------------------------------------- Copilot tools


@needs_run
def test_tree_tool_follows_the_budget_and_rejects_unsupported_ones():
    from app.ai.tools import TOOLS, AnalysisSnapshot, run_tool

    assert len(TOOLS) == 17
    snapshot = AnalysisSnapshot(environment_loader=lambda: {})
    result, payload = run_tool("get_tree_air_benefit", {"trees": 100}, snapshot)
    assert result is not None and "error" not in payload
    text = json.dumps(payload)
    expected = air.tree_benefit(100)["removal_kg_per_year"]["central"]
    assert str(expected) in text
    _, bad = run_tool("get_tree_air_benefit", {"trees": 7}, snapshot)
    assert "No precomputed plan for 7 trees" in bad["error"]


@needs_run
def test_planting_tool_pairs_each_gain_with_its_baseline():
    """A live answer once swapped the two greedy percentages; each gain now travels with its baseline's name."""
    from app.ai.tools import AnalysisSnapshot, run_tool

    _, payload = run_tool("get_planting_plan", {"trees": 100}, AnalysisSnapshot(environment_loader=lambda: {}))
    fair = planting_eval.for_budget(100)
    rows = {row["baseline"]: row["optimiser_gain_pct"] for row in payload["optimiser_vs_baselines_same_constraints"]}
    assert rows["greedy: highest priority first"] == round(fair["milp_gain_over_greedy_priority_constrained_pct"], 1)
    assert rows["greedy: highest benefit per tree first"] == round(fair["milp_gain_over_greedy_benefit_constrained_pct"], 1)
    assert rows["random site order (mean of 200 runs)"] == round(fair["milp_gain_over_random_constrained_pct"], 1)
    assert payload["optimiser_never_below_a_feasible_baseline"] is True
    assert "not a fair comparison" in payload["fair_comparison_note"]
    _, trend = run_tool("get_fire_trend", {}, AnalysisSnapshot(environment_loader=lambda: {}))
    assert trend["sen_slope_units"]["observed_pm25"] == "µg/m³ per year"
