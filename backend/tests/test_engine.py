"""The decision engine (app/engine.py) against the committed ML outputs (final run, 3 Dec 2026)."""

import json
import os

import pandas as pd
import pytest

from app import engine, ml_results


def test_zone_means_reproduce_the_pipeline_summary():
    """The engine recomputes zone means from the cells; they must match what backend/ml saved."""
    saved = json.loads((ml_results.ML_DIR / "decision_summary.json").read_text(encoding="utf-8"))["zones"]
    zones = {row["zone_id"]: row for row in engine.zones()}
    for row in saved:
        assert zones[row["zone_id"]]["rank"] == row["rank"]
        assert zones[row["zone_id"]]["mean_priority"] == pytest.approx(row["mean_cell_priority"], abs=0.01)
        assert zones[row["zone_id"]]["top_k_cells"] == row["top_k_cells"]
        assert zones[row["zone_id"]]["cells"] == row["cells"]


def test_cell_priority_is_the_ahp_weighted_sum_of_the_criteria():
    w = engine.weights()
    assert sum(w.values()) == pytest.approx(1.0)
    for row in engine.cells()[:50]:
        parts = engine.contributions(row, w)
        assert sum(item["points"] for item in parts) == pytest.approx(row["priority_score"], abs=0.05)
        assert parts == sorted(parts, key=lambda item: -item["points"])


def test_zone_criteria_points_add_up_to_the_zone_priority():
    for row in engine.zones():
        assert sum(item["points"] for item in row["contributions"]) == pytest.approx(row["mean_priority"], abs=0.05)
        assert row["drivers"] == [item["key"] for item in row["contributions"][:2]]
        assert set(row["criteria"]) == set(engine.CRITERION_KEYS)


def test_method_reports_weights_consistency_and_judgements():
    method = engine.method()
    assert [item["key"] for item in method["criteria"]] == engine.CRITERION_KEYS
    assert method["ahp"]["consistent"] is True and method["ahp"]["consistency_ratio"] < 0.1
    assert len(method["ahp"]["judgements"]) == 6
    assert method["top_k"] == 40 and method["cells_scored"] == 403
    assert "PM" in method["disclaimer"]


def test_scenario_reranks_cells_and_zones():
    official = {key: value * 100 for key, value in engine.weights().items()}
    same = engine.scenario(official)
    assert same["top_k_overlap"] == 40 and same["spearman_vs_official"] == 1.0
    heat_only = engine.scenario({"heat": 50})
    assert heat_only["effective_weights"]["heat"] == 1.0
    top = heat_only["top_cells"][0]
    assert engine.cell(top["cell_id"])["heat_score"] == max(row["heat_score"] for row in engine.cells())
    assert sorted(row["scenario_rank"] for row in heat_only["zones"]) == [1, 2, 3, 4, 5]
    assert engine.scenario({}) is None and engine.scenario({"heat": -5}) is None


def test_plans_come_from_the_precomputed_budgets():
    assert engine.plan_budgets() == [50, 100, 200, 500, 1000]
    assert engine.default_budget() == 200
    plan = engine.plan(500)
    assert plan["tree_budget"] == 500 and sum(site["planned_trees"] for site in plan["sites"]) == 500
    assert engine.plan(7) is None


def test_features_get_priority_or_none():
    scored_id = engine.cells()[0]["cell_id"]
    features = [{"type": "Feature", "properties": {"cell_id": scored_id}}, {"type": "Feature", "properties": {"cell_id": "C_0,0"}}]
    merged = engine.merge_into_features(features)
    assert merged[0]["properties"]["scored"] is True and merged[0]["properties"]["priority_rank"] == 1
    assert merged[1]["properties"]["scored"] is False and merged[1]["properties"]["priority_score"] is None
    assert features[0]["properties"] == {"cell_id": scored_id}  # input is not mutated


def test_cache_follows_the_output_files(tmp_path, monkeypatch):
    d = tmp_path / "ml"
    d.mkdir()
    (d / "run_metadata.json").write_text("{}", encoding="utf-8")
    frame = pd.DataFrame({
        "cell_id": ["A", "B"], "zone_id": ["Z01", "Z02"], "zone_name": ["North", "South"], "cell_area_m2": [100.0, 100.0],
        **{f"{key}_score": [90.0, 10.0] for key in engine.CRITERION_KEYS},
        "priority_score": [90.0, 10.0], "priority_rank": [1, 2], "top_k_probability": [1.0, 0.0], "planned_trees": [10, 0],
    })
    frame.to_csv(d / "cell_priority.csv", index=False)
    monkeypatch.setattr(ml_results, "ML_DIR", d)
    # Without a decision summary nothing is served: weights are never re-derived from the scores.
    with pytest.raises(engine.EngineUnavailable):
        engine.zones()
    weights = {key: 0.25 for key in engine.CRITERION_KEYS}
    (d / "decision_summary.json").write_text(json.dumps({"status": "done", "ahp": {"weights": weights, "consistency_ratio": 0.0}}),
                                             encoding="utf-8")
    assert [row["zone_id"] for row in engine.zones()] == ["Z01", "Z02"]
    assert engine.weights() == pytest.approx(weights)
    frame.assign(priority_score=[10.0, 90.0], priority_rank=[2, 1], **{f"{k}_score": [10.0, 90.0] for k in engine.CRITERION_KEYS}).to_csv(
        d / "cell_priority.csv", index=False)
    os.utime(d / "cell_priority.csv", ns=(1, 10**18))
    assert [row["zone_id"] for row in engine.zones()] == ["Z02", "Z01"]


def test_missing_outputs_raise_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(ml_results, "ML_DIR", tmp_path / "none")
    assert engine.available() is False
    assert engine.dashboard_block()["available"] is False
    with pytest.raises(engine.EngineUnavailable):
        engine.zones()
