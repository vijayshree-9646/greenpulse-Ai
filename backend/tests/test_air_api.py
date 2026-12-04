"""Tests for the read-only Part B air-quality API (/api/air/*), model cards B1-B4 and figure captions."""

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import air, ml_results
from app.main import app


@pytest.fixture()
def api():
    return TestClient(app)


@pytest.fixture()
def saved():
    return json.loads((ml_results.ML_DIR / "air_summary.json").read_text(encoding="utf-8"))


def test_summary_reads_the_saved_results(api, saved):
    body = api.get("/api/air/summary").json()
    assert body["status"] == "done"
    b1 = saved["b1_drivers"]
    model = next(row for row in body["drivers"]["baselines"] if row["key"] == "gradient_boosting")
    assert model["mae_all"] == round(b1["leave_one_year_out"]["gradient_boosting"]["all"]["mae"], 1)
    assert model["mae_2026_unseen"] == round(b1["holdout_2026"]["gradient_boosting"]["all"]["mae"], 1)
    fire = body["drivers"]["fire_contribution"]
    assert fire["share_of_oct_nov_pm25"] == round(b1["fire_contribution_oct_nov"]["share_of_predicted_pm25"], 3)
    assert set(body["drivers"]["shap_groups_oct_nov"]) == {"fires", "weather", "season and calendar", "location"}
    assert {h["source"] for h in body["headline"]} == {"B1", "B2", "B3", "B4"}
    assert body["fire_trend"]["finding"].startswith("Fewer crop fires have not meant cleaner")
    assert "not a priority criterion" in body["priority_effect"]
    assert len(body["limits"]) >= 5 and len(body["sources"]) == 5


def test_season_series_for_patiala(api):
    body = api.get("/api/air/season", params={"station": "patiala"}).json()
    assert body["station_short"] == "Patiala"
    assert body["period"][0].startswith("2026-10")
    first = body["series"][0]
    assert set(first) == {"date", "observed", "model", "model_without_fires", "cams", "upwind_fires", "fire_contribution"}
    frame = pd.read_csv(ml_results.ML_DIR / "air_pm25_holdout_2026.csv")
    assert len(body["series"]) == int(frame["station"].str.contains("Patiala").sum())
    # A model without fires never predicts more than the model with them on average.
    model = sum(row["model"] for row in body["series"])
    without = sum(row["model_without_fires"] for row in body["series"])
    assert without <= model


@pytest.mark.parametrize("station", ["Nowhere", "PPCB"])  # unknown, and matching every monitor
def test_unknown_or_ambiguous_station_is_404(api, station):
    response = api.get("/api/air/season", params={"station": station})
    assert response.status_code == 404
    assert "Patiala" in response.json()["detail"]


def test_burn_seasons_and_trend(api, saved):
    body = api.get("/api/air/burn-seasons").json()
    assert [row["year"] for row in body["rows"]] == list(range(2018, 2027))
    assert body["trends"]["fires_200km"]["mann_kendall_p"] == saved["b4_fire_trend"]["trends_2018_2026"]["fires_200km"]["mann_kendall_p"]
    assert body["stations"] == ["Khanna", "Patiala", "Ludhiana", "Mandi Gobindgarh"]


def test_warning_is_a_historical_evaluation_not_a_live_forecast(api):
    body = api.get("/api/air/warning").json()
    assert body["kind"] == "historical_evaluation"
    assert len(body["stations"]) == 4
    frame = pd.read_csv(ml_results.ML_DIR / "air_warning_holdout_2026.csv")
    latest = frame["date"].max()
    for row in body["stations"]:
        assert row["date"] == row["issue_date"] == latest
        # Target = issue + 1 day, and the label says it is historical, never "tomorrow".
        assert pd.Timestamp(row["target_date"]) - pd.Timestamp(row["issue_date"]) == pd.Timedelta(days=1)
        assert row["date_label"].startswith("issued ") and row["date_label"].endswith("(historical)")
        assert "tomorrow" not in row["date_label"].lower()
        assert 0 <= row["probability_unhealthy_next_day"] <= 1
        assert row["likely_unhealthy"] == (row["probability_unhealthy_next_day"] >= 0.5)
        assert row["outcome"] in {"hit", "miss", "false alarm", "correct no"}
    assert body["note"].startswith("Not a live forecast")
    assert [m["label"] for m in body["skill"]["all_years"]] == [
        "Gradient boosting", "Logistic regression", "Same as today", "Monthly climatology", "CAMS next day"]
    for row in body["skill"]["oct_nov_2026"]:
        assert {"precision", "recall", "f1", "false_alarm_ratio", "days"} <= set(row)
        assert (row["auc"] is None) == (not row["probabilistic"])


def test_warning_evaluation_counts_match_the_saved_pairs(api):
    body = api.get("/api/air/warning").json()
    frame = pd.read_csv(ml_results.ML_DIR / "air_warning_holdout_2026.csv")
    assert sum(sum(block["counts"].values()) for block in body["evaluation"]) == len(frame)
    for block in body["evaluation"]:
        for day in block["days"]:
            assert pd.Timestamp(day["target_date"]) - pd.Timestamp(day["issue_date"]) == pd.Timedelta(days=1)
            said, was = day["predicted_exceedance"], day["observed_exceedance"]
            expected = {(True, True): "hit", (False, True): "miss", (True, False): "false alarm", (False, False): "correct no"}[(said, was)]
            assert day["outcome"] == expected


def test_not_run_when_results_are_missing(api, tmp_path, monkeypatch):
    monkeypatch.setattr(ml_results, "ML_DIR", tmp_path / "none")
    for path in ("/api/air/summary", "/api/air/burn-seasons", "/api/air/warning", "/api/air/season?station=Patiala"):
        response = api.get(path)
        assert response.status_code == 200
        assert response.json()["status"] == "not_run"
    assert api.get("/health").json()["air_quality_models_available"] is False


def test_health_method_cards_and_figures(api):
    assert api.get("/health").json()["air_quality_models_available"] is True
    method = api.get("/api/method").json()["air_quality"]
    assert method["models_available"] is True and "not a priority criterion" in method["role"]
    summary = ml_results.ml_summary()
    cards = {card["id"]: card for card in summary["model_cards"]}
    assert {"B1", "B2", "B3", "B4"} <= set(cards)
    assert cards["B1"]["metrics"]["unseen_2026_mae"] < cards["B1"]["metrics"]["unseen_2026_average_mae"]
    captions = {f["name"][:2]: f["caption"] for f in summary["figures"]}
    for number in ("20", "21", "22", "23", "24"):
        assert captions[number] == ml_results.FIGURE_CAPTIONS[number]


def test_short_station_names():
    assert air.short_station("Model Town, Patiala - PPCB") == "Patiala"
    assert air.short_station("RIMT University, Mandi Gobindgarh - PPCB") == "Mandi Gobindgarh"
    assert air.short_station("Plain") == "Plain"
