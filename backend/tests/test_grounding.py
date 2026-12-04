"""Claim-level grounding of Copilot answers (app/ai/grounding.py) and the agent's bounded correction.

The unit tests build facts with the same alias tables the tools use, with values fixed in the test, so they do
not depend on the active run. Several answers are the real Gemini answers recorded in the 4 Dec 2026 live check.
"""

import pytest

from app.ai import agent as agent_module
from app.ai import grounding as gr
from app.ai.tools import DRIVER_ENTITIES, PLAN_BASELINES, TREND_ENTITIES, WARNING_ENTITIES, WARNING_METRICS

from .test_ai import ai, ask, call_response, text_response  # noqa: F401  (fixtures and helpers)

RUN_A, RUN_B = "A-test", "B-test"


def plan_facts(gains=(8.850099935, 14.641582850, 191.472397755), budget=100):
    out = [gr.make_fact("planting.optimiser_gain_pct", label, value, "%", aliases=aliases, generic=[r"\bgreedy\b"], context=str(budget),
                        decimals=1, run_id=RUN_A, source="fair comparison")
           for (label, _, aliases), value in zip(PLAN_BASELINES, gains)]
    out += [gr.make_fact("b3.plan_removal_kg_per_year", f"{budget}-tree plan, {level}", value, "kg/yr", aliases=[], context=str(budget),
                         decimals=1, run_id=RUN_B, source="B3") for level, value in (("low", 1.56), ("central", 6.92), ("high", 43.3))]
    return out


def warning_facts():
    rows = {"gradient_boosting": ("Gradient boosting", {"f1": 0.883, "auc": 0.932, "brier": 0.0958}),
            "logistic_regression": ("Logistic regression", {"f1": 0.898, "auc": 0.933, "brier": 0.0985}),
            "persistence_today_over_60": ("Same as today", {"f1": 0.887})}
    out = []
    for key, (label, metrics) in rows.items():
        for metric, value in metrics.items():
            out.append(gr.make_fact(f"b2.{metric}", f"{label} (holdout)", value, "score", aliases=WARNING_ENTITIES[key],
                                    metric_terms=WARNING_METRICS[metric], context="holdout_2026", decimals=3, run_id=RUN_B, source="B2"))
    out.append(gr.make_fact("b2.pairs", "holdout pairs", 228, "count", aliases=[r"\bholdout\b"], nouns=["pair", "day"], decimals=0,
                            run_id=RUN_B, source="B2"))
    return out


def trend_facts():
    values = {"fires_200km": (-58.2, 0.047604, -133.8), "fire_part": (-26.2, 0.047604, -0.978), "observed_pm25": (1.8, 0.916965, -0.0672894),
              "non_fire_pm25": (14.4, 0.916965, 0.875)}
    units = {"fires_200km": "count", "fire_part": "µg/m³/yr", "observed_pm25": "µg/m³/yr", "non_fire_pm25": "µg/m³/yr"}
    out = []
    for key, (change, p, slope) in values.items():
        aliases = TREND_ENTITIES[key]
        out.append(gr.make_fact("b4.change_pct", key, change, "%", aliases=aliases, decimals=1, run_id=RUN_B, source="B4"))
        out.append(gr.make_fact("b4.mann_kendall_p", key, p, "p", aliases=aliases, decimals=3, run_id=RUN_B, source="B4",
                                metric_terms=[r"\bp\s*[=<>]", r"p-value", r"Mann[- ]Kendall"]))
        out.append(gr.make_fact("b4.sen_slope_per_year", key, slope, units[key], aliases=aliases, decimals=3, run_id=RUN_B, source="B4",
                                metric_terms=[r"\bSen", r"slope", r"per year"]))
    return out


def statuses(report):
    return [(c["text"], c["status"]) for c in report["claims"]]


# ---------------------------------------------------------------- planting: swapped, drifted, ambiguous, rounding

def test_correct_baseline_pairing_is_verified_entity_by_entity():
    text = ("Under the same constraints the optimiser gains **8.9%** over a greedy baseline of highest priority first, **14.6%** over "
            "a greedy baseline of highest benefit per tree first, and **191.5%** over random site ordering (mean of 200 runs).")
    report = gr.check_answer(text, plan_facts(), sources=[{"label": "random site order (mean of 200 runs)"}])
    assert report["problems"] == []
    verified = {c["text"]: c["entity"] for c in report["claims"] if c["status"] == "verified"}
    assert verified == {"8.9%": "greedy: highest priority first", "14.6%": "greedy: highest benefit per tree first",
                        "191.5%": "random site order (mean of 200 runs)"}
    assert all(c["run_id"] == RUN_A for c in report["claims"] if c["status"] == "verified")


def test_a_drifted_figure_is_contradicted_with_the_expected_value():
    # The live re-check of 4 Dec 2026: Gemini wrote 195.5% for the random baseline (data: 191.5%).
    text = ("For the 100-tree planting plan, the mixed-integer linear optimiser achieves an objective value of 2,802.3. Compared to "
            "feasible baselines, the optimiser gains 8.9% over a greedy baseline of highest priority first, 14.6% over a greedy "
            "baseline of highest benefit per tree first, and 195.5% over random site ordering (mean of 200 runs).")
    report = gr.check_answer(text, plan_facts(), sources=[{"objective": 2802.30126, "label": "random site order (mean of 200 runs)"}])
    [problem] = report["problems"]
    assert problem["text"] == "195.5%" and problem["status"] == "contradicted"
    assert problem["expected"] == 191.5 and problem["entity"].startswith("random")


def test_swapped_baseline_values_are_detected():
    text = "The optimiser is 8.9% better than greedy by benefit per tree and 14.6% better than greedy by highest priority."
    report = gr.check_answer(text, plan_facts())
    swapped = {p["text"]: (p["entity"], p["expected"], p["belongs_to"]) for p in report["problems"] if p["status"] == "swapped"}
    assert swapped == {"8.9%": ("greedy: highest benefit per tree first", 14.6, "greedy: highest priority first"),
                       "14.6%": ("greedy: highest priority first", 8.9, "greedy: highest benefit per tree first")}


def test_the_live_answer_that_mixed_up_the_baselines_is_flagged():
    # The first live answer of 4 Dec 2026 attached both gains to "the feasible greedy baseline" and described them with
    # the wrong baseline's words; both must be flagged (as swapped or ambiguous) so neither reaches the user unchecked.
    text = ("The 100-tree optimised planting plan outperforms the feasible greedy baseline by **14.6%** in priority-weighted benefit "
            "(and **8.9%** in priority-constrained gain), while outperforming a random baseline by **191.5%**.")
    report = gr.check_answer(text, plan_facts())
    assert {p["text"] for p in report["problems"]} == {"14.6%", "8.9%"}
    assert {p["status"] for p in report["problems"]} <= {"swapped", "ambiguous"}
    assert ("191.5%", "verified") in statuses(report)


@pytest.mark.parametrize("written, status", [("9%", "verified"), ("8.85%", "verified"), ("8.9 per cent", "verified"),
                                             ("8.8%", "contradicted"), ("10.9%", "contradicted")])
def test_rounding_to_the_precision_written(written, status):
    report = gr.check_answer(f"The optimiser beats greedy by highest priority by {written}.", plan_facts())
    assert [c["status"] for c in report["claims"]] == [status]


def test_counts_are_sent_to_the_model_as_whole_numbers():
    # Live check of 4 Dec 2026: with 232.0 in the facts table Gemini wrote "232.0 pairs".
    rows = gr.public_facts(warning_facts())["rows"]
    pairs = next(row for row in rows if row[0] == "b2.pairs")
    assert pairs[2] == 228 and isinstance(pairs[2], int)
    assert next(row for row in rows if row[0].startswith("b2.f1"))[2] == 0.883


def test_a_hallucinated_figure_is_unsupported():
    report = gr.check_answer("Against random sites the optimiser gains 23.4%.", plan_facts())
    assert [(p["text"], p["status"]) for p in report["problems"]] == [("23.4%", "unsupported")]


def test_thousands_separators_western_and_indian():
    report = gr.check_answer("The objective is 2,802.3 and the dataset has 3,40,074 rows.", [], sources=[{"objective": 2802.30126, "rows": 340074}])
    assert report["problems"] == [] and report["checked"] == 2


def test_b3_range_is_checked_by_value():
    ok = gr.check_answer("The 100-tree plan could deposit 6.9 kg/yr (range 1.6-43.3 kg).", plan_facts())
    assert ok["problems"] == []
    assert {c["text"]: c["entity"] for c in ok["claims"] if c["status"] == "matched"} == {
        "6.9kg/yr": "100-tree plan, central", "1.6": "100-tree plan, low", "43.3kg/yr": "100-tree plan, high"}
    bad = gr.check_answer("The 100-tree plan could deposit 7.4 kg/yr.", plan_facts())
    assert [p["status"] for p in bad["problems"]] == ["unsupported"]


# ---------------------------------------------------------------- metrics, signs, units

def test_recorded_warning_answer_keeps_metrics_apart():
    text = ("On the October-November 2026 holdout (228 days across monitors), the models performed closely compared to the baseline "
            "of assuming the next day matches today (\"Same as today\", which had an F1 of 0.887 and accuracy of 0.877):\n"
            "- **Logistic regression** achieved an F1 score of 0.898, accuracy of 0.886, and Brier score of 0.0985 (AUC 0.933).\n"
            "- **Gradient boosting** achieved an F1 score of 0.883, accuracy of 0.868, and Brier score of 0.0958 (AUC 0.932).")
    sources = [{"accuracy": [0.877, 0.886, 0.868], "holdout_period": ["2026-10-01", "2026-11-30"]}]
    report = gr.check_answer(text, warning_facts(), sources=sources)
    assert report["problems"] == []
    assert report["grounded"] == 8  # 228 pairs, 3 F1, 2 Brier, 2 AUC; accuracy is supported by the evidence, not a fact
    wrong_year = gr.check_answer("On the October-November 2025 holdout logistic regression reached an F1 of 0.898.", warning_facts(),
                                 sources=sources)
    assert [(p["text"], p["status"]) for p in wrong_year["problems"]] == [("2025", "unsupported_date")]


def test_f1_and_auc_swapped_within_one_model_are_caught():
    report = gr.check_answer("Logistic regression reached an F1 of 0.933 and an AUC of 0.898.", warning_facts())
    assert {p["text"] for p in report["problems"]} == {"0.933", "0.898"}


def test_signs_and_negative_values():
    facts = trend_facts()
    ok = gr.check_answer("Fire detections within 200 km fell by 58.2%, and the modelled fire contribution changed by -26.2%.", facts)
    assert ok["problems"] == []
    bad = gr.check_answer("Fire detections within 200 km rose by +58.2%.", facts)
    assert [p["status"] for p in bad["problems"]] == ["sign_mismatch"]


def test_recorded_trend_answer_catches_the_wrong_unit():
    # Live answer of 4 Dec 2026 wrote µg/m² for a µg/m³ slope.
    text = ("Fire detections within 200 km fell by 58.2% and the modelled fire contribution fell by 26.2% between the 2018-2019 and "
            "2025-2026 seasons. However, observed October-November PM2.5 showed no significant trend (Mann-Kendall $p = 0.917$, "
            "Sen's slope $-0.067$ µg/m²/year, with an overall change of 1.8%).")
    report = gr.check_answer(text, trend_facts(), sources=[{"years": "2018-2019 to 2025-2026"}])
    assert [(p["text"], p["status"]) for p in report["problems"]] == [("-0.067µg/m²", "unit_mismatch")]
    fixed = gr.check_answer(text.replace("µg/m²", "µg/m³"), trend_facts(), sources=[{"years": "2018-2019 to 2025-2026"}])
    assert fixed["problems"] == [] and fixed["grounded"] == 5


def test_a_concentration_is_not_read_as_a_model_error():
    facts = [gr.make_fact("b1.mae_ugm3", "Gradient boosting (holdout)", 18.8, "µg/m³", aliases=DRIVER_ENTITIES["gradient_boosting"],
                          metric_terms=[r"\bMAE\b", r"\berrors?\b"], requires_term=True, decimals=1, source="B1"),
             gr.make_fact("b1.mae_ugm3", "Linear model (holdout)", 22.0, "µg/m³", aliases=DRIVER_ENTITIES["linear_ridge"],
                          metric_terms=[r"\bMAE\b", r"\berrors?\b"], requires_term=True, decimals=1, source="B1")]
    concentration = gr.check_answer("Gradient boosting predicts 22.0 µg/m³ on an average smoky day.", facts, sources=[{"mean": 22.0}])
    assert concentration["problems"] == []
    error = gr.check_answer("Gradient boosting has an MAE of 22.0 µg/m³.", facts)
    assert [p["status"] for p in error["problems"]] == ["swapped"]


def test_patiala_holdout_value_is_not_mistaken_for_the_all_monitor_value():
    facts = [gr.make_fact("b1.fire_part_ugm3", "all monitors", 16.8, "µg/m³", aliases=[r"all (?:monitors|stations)"], source="B1"),
             gr.make_fact("b1.fire_part_ugm3", "Patiala", 20.7, "µg/m³", aliases=[r"\bpatiala\b"], source="B1"),
             gr.make_fact("b1.fire_part_ugm3", "Patiala, 2026 holdout", 17.04, "µg/m³", aliases=[r"\bpatiala\b"], context="holdout_2026",
                          source="B1")]
    text = ("In the model (B1), the estimated fire contribution to October-November PM2.5 at Patiala averages **17 µg/m³** "
            "(with seasonal mean model predictions of 62.1 µg/m³ and 45.0 µg/m³ without fires). **Is this source apportionment?** "
            "No, this is **not** measured source apportionment.")
    report = gr.check_answer(text, facts, sources=[{"mean_model_ugm3": 62.1, "without": 45.0}])
    assert report["problems"] == []


# ---------------------------------------------------------------- dates and conclusions

def test_dates_must_appear_in_the_evidence():
    sources = [{"train_period": ["2018-01-01", "2026-09-30"]}]
    ok = gr.check_answer("The holdout model was trained on days up to 30 September 2026.", [], sources=sources)
    assert ok["problems"] == []
    bad = gr.check_answer("The holdout model was trained on days up to 31 August 2026.", [], sources=sources)
    assert [p["status"] for p in bad["problems"]] == ["unsupported_date"]


@pytest.mark.parametrize("text, flagged", [
    ("The 26% fire share is source apportionment of PM2.5.", True),
    ("The 26% fire share is not source apportionment.", False),
    ("Is this source apportionment?", False),
    ("Tomorrow's PM2.5 at Patiala will be about 80 µg/m³.", True),
    ("B2 cannot tell you tomorrow's PM2.5; it is a historical evaluation.", False),
    ("Planting 100 trees would reduce ambient PM2.5 concentrations on campus.", True),
    ("The trees would deposit a few kilograms a year; that does not reduce ambient concentrations measurably.", False),
    ("Crop fires caused 26% of the PM2.5.", True),
    ("PM2.5 raises the priority of the North-West Zone.", True),
])
def test_unsupported_scientific_conclusions(text, flagged):
    report = gr.check_answer(text, [], sources=[{"share": 0.26, "value": 80, "trees": 100}])
    assert any(p["status"] == "unsupported_conclusion" for p in report["problems"]) is flagged


# ---------------------------------------------------------------- suppression

def test_suppression_removes_only_the_bad_statement_and_lists_the_data():
    text = ("The plan is feasible and respects the 40% zone cap. Against random sites it gains 195.5%. Against greedy by highest "
            "priority first it gains 8.9%.")
    report = gr.check_answer(text, plan_facts())
    answer, removed = gr.suppress(text, report, plan_facts())
    assert removed == ["Against random sites it gains 195.5%."]
    assert "195.5" not in answer and "Against greedy by highest priority first it gains 8.9%." in answer
    assert "random site order (mean of 200 runs), 100 trees" not in answer  # labels come from the fact, not invented
    assert "191.5%" in answer and RUN_A in answer


def test_suppression_falls_back_to_the_data_when_little_is_left():
    report = gr.check_answer("Random: 195.5%.", plan_facts())
    answer, removed = gr.suppress("Random: 195.5%.", report, plan_facts())
    assert answer.startswith("I could not produce an answer whose figures all match") and "191.5%" in answer


# ---------------------------------------------------------------- the agent's bounded correction (scripted Gemini)

GOOD = ("Under the same constraints the 100-tree plan gains 8.9% over greedy by highest priority first, 14.6% over greedy by benefit "
        "per tree first and 191.5% over random site order.")
SWAPPED = ("Under the same constraints the 100-tree plan gains 14.6% over greedy by highest priority first and 8.9% over greedy by "
           "benefit per tree first.")
DRIFTED = "Under the same constraints the 100-tree plan gains 195.5% over random site order."


def test_a_correct_answer_needs_no_correction(client, ai):
    fake = ai(call_response(("get_planting_plan", {"trees": 100})), text_response(GOOD))
    body = ask(client, "How does the 100-tree plan compare with the baselines?").json()
    assert body["verification"]["status"] == "verified" and body["verification"]["grounded"] == 3
    assert body["verification"]["correction"] is None and len(fake.requests) == 2
    assert body["verification"]["run_ids"] and body["verification"]["run_ids"][0].startswith("A-")


def test_swapped_values_get_one_correction_and_are_rechecked(client, ai):
    fake = ai(call_response(("get_planting_plan", {"trees": 100})), text_response(SWAPPED), text_response(GOOD))
    body = ask(client, "How does the 100-tree plan compare with the baselines?").json()
    verification = body["verification"]
    assert verification["status"] == "corrected" and body["answer"].startswith("Under the same constraints the 100-tree plan gains 8.9%")
    assert verification["correction"]["attempted"] and verification["correction"]["resolved"]
    assert {p["status"] for p in verification["correction"]["first_draft_problems"]} == {"swapped"}
    correction_request = fake.requests[2]
    assert correction_request["config"].tool_config.function_calling_config.mode == "NONE"
    prompt = correction_request["contents"][-1].parts[0].text
    assert "planting.optimiser_gain_pct[greedy_highest_priority_first]@100" in prompt and "| 8.9 |" in prompt


def test_a_figure_still_wrong_after_correction_is_removed(client, ai):
    fake = ai(call_response(("get_planting_plan", {"trees": 100})), text_response(DRIFTED), text_response(DRIFTED))
    body = ask(client, "How does the 100-tree plan compare with random sites?").json()
    assert len(fake.requests) == 3  # exactly one bounded correction
    verification = body["verification"]
    assert verification["status"] == "suppressed" and verification["unverified"] == ["195.5%"]
    assert "195.5" not in body["answer"] and "191.5%" in body["answer"]
    assert verification["problems"][0]["expected"] == 191.5


def test_a_failed_correction_call_still_suppresses_the_bad_figure(client, ai):
    from google.genai import errors

    error = errors.ServerError(503, {"error": {"code": 503, "message": "overloaded", "status": "UNAVAILABLE"}})
    ai(call_response(("get_planting_plan", {"trees": 100})), text_response(DRIFTED), error)
    body = ask(client, "How does the 100-tree plan compare with random sites?").json()
    assert body["verification"]["status"] == "suppressed"
    assert body["verification"]["correction"]["error"] and "195.5" not in body["answer"]


def test_no_correction_when_time_is_short(client, ai, monkeypatch):
    monkeypatch.setattr(agent_module, "CORRECTION_MIN_SECONDS", 10_000.0)
    fake = ai(call_response(("get_planting_plan", {"trees": 100})), text_response(DRIFTED))
    body = ask(client, "How does the 100-tree plan compare with random sites?").json()
    assert len(fake.requests) == 2 and body["verification"]["status"] == "suppressed"
    assert body["verification"]["correction"]["attempted"] is False
