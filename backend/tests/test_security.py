"""Local-only guards, path handling, run changes while the server runs, and concurrent requests.

The guards in app/security.py are safeguards for a localhost demonstration, not authentication.
"""

import json
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app import air, air_integrity, config, ml_results
from app.main import app
from app.security import _host_name

BACKEND = Path(__file__).resolve().parents[1]
ML_DIR = BACKEND / "data" / "ml"
HAS_RUN = (ML_DIR / "decision_summary.json").exists() and (ML_DIR / "air_summary.json").exists()
CHAT = {"message": "Which zone needs the most attention?", "history": [], "context": {}}


def _reset():
    ml_results._cache.update(key=None, summary=None, cells=None)  # noqa: SLF001
    air._cache.update(key=None, data={})  # noqa: SLF001
    air_integrity._cache.update(key=None)  # noqa: SLF001


@pytest.fixture()
def local():
    return TestClient(app, base_url="http://127.0.0.1:8000")


# ---------------------------------------------------------------- Host header (DNS rebinding)

@pytest.mark.parametrize("host, expected", [("127.0.0.1:8000", "127.0.0.1"), ("localhost", "localhost"), ("[::1]:8000", "::1"),
                                            ("LOCALHOST:5173", "localhost"), ("evil.example:8000", "evil.example")])
def test_host_names_are_parsed_with_ports_and_ipv6(host, expected):
    assert _host_name(host) == expected


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "[::1]:8000"])
def test_local_host_headers_are_served(local, host):
    assert local.get("/health", headers={"host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8000", "127.0.0.1.evil.example", "0.0.0.0:8000"])
def test_other_host_headers_are_refused(local, host):
    response = local.get("/api/priority/zones", headers={"host": host})
    assert response.status_code == 400 and "localhost" in response.json()["detail"]


# ---------------------------------------------------------------- Origin on state-changing requests (CORS is not enough)

def test_a_post_from_another_web_page_is_refused_before_it_reaches_the_ai(local):
    from app.ai.routes import get_service

    from fastapi import HTTPException

    reached = []

    def stand_in():
        reached.append(True)
        raise HTTPException(status_code=418)

    app.dependency_overrides[get_service] = stand_in
    try:
        response = local.post("/api/ai/chat", json=CHAT, headers={"origin": "https://evil.example"})
        assert response.status_code == 403
        assert "access-control-allow-origin" not in response.headers
        assert local.post("/api/ai/chat", json=CHAT, headers={"sec-fetch-site": "cross-site"}).status_code == 403
        assert local.post("/api/ai/chat", json=CHAT, headers={"origin": "null"}).status_code == 403
        assert reached == []                                      # the AI service (and Gemini) was never reached
        assert local.post("/api/ai/chat", json=CHAT, headers={"origin": config.CORS_ORIGINS[0]}).status_code == 418
        assert reached == [True]                                 # the override is live: an allowed origin gets through
    finally:
        app.dependency_overrides.pop(get_service, None)


def test_the_configured_frontend_origin_passes_the_guard(local):
    origin = config.CORS_ORIGINS[0]
    response = local.post("/api/ai/cancel/not-a-request", headers={"origin": origin})
    assert response.status_code != 403                          # reaches the route (validation or not-found is fine)
    assert local.get("/health", headers={"origin": origin}).headers.get("access-control-allow-origin") == origin


def test_cross_origin_reads_get_no_cors_grant(local):
    response = local.get("/api/priority/zones", headers={"origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers  # the browser will not hand the data to that page


# ---------------------------------------------------------------- paths

@pytest.mark.parametrize("name", ["..%2F..%2F.env", "..%2Frun_manifest.json", "%2E%2E%2F%2E%2E%2Fapp%2Fconfig.py", "..\\..\\.env",
                                  "C:%2FWindows%2Fwin.ini", "01_ndvi.png%00.env"])
def test_figure_names_cannot_escape_the_figure_folder(local, name):
    response = local.get(f"/api/ml/figures/{name}")
    assert response.status_code == 404
    assert b"GEMINI" not in response.content and b"import" not in response.content


# ---------------------------------------------------------------- run changes and concurrency

@pytest.fixture()
def run_copy(tmp_path, monkeypatch):
    if not HAS_RUN:
        pytest.skip("committed ML and air runs not present")
    target = tmp_path / "ml"
    shutil.copytree(ML_DIR, target, ignore=shutil.ignore_patterns("candidate*", "__pycache__"))
    monkeypatch.setattr(ml_results, "ML_DIR", target)
    _reset()
    yield target
    _reset()


def test_a_run_changed_while_the_server_runs_is_detected_on_the_next_request(run_copy, local):
    assert local.get("/api/priority/zones").status_code == 200
    original = (run_copy / "planting_plans_by_budget.csv").read_bytes()
    plans = pd.read_csv(run_copy / "planting_plans_by_budget.csv")
    plans.loc[0, "planned_trees"] += 1
    plans.to_csv(run_copy / "planting_plans_by_budget.csv", index=False)
    assert local.get("/api/priority/zones").status_code == 503      # no cached result from the old files
    (run_copy / "planting_plans_by_budget.csv").write_bytes(original)
    assert local.get("/api/priority/zones").status_code == 200


@pytest.mark.skipif(not HAS_RUN, reason="committed ML and air runs not present")
def test_concurrent_requests_get_one_consistent_run(local):
    _reset()
    budgets = local.get("/api/air/trees").json()["available_budgets"]
    health = local.get("/health").json()

    def fetch(i):
        budget = budgets[i % len(budgets)]
        plan = local.get("/api/plan", params={"trees": budget}).json()
        trees = local.get("/api/air/trees", params={"trees": budget}).json()
        summary = local.get("/api/air/summary").json()
        return budget, plan, trees, summary

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(fetch, range(32)))
    for budget, plan, trees, summary in results:
        assert plan["requested_trees"] == budget and plan["tree_budget"] == budget
        assert plan["allocated_trees"] <= budget
        # B3 is the same number on the planting page, the air page and for the same budget in every response
        assert plan["air_benefit"]["removal_kg_per_year"] == trees["removal_kg_per_year"]
        assert trees["allocated_trees"] == plan["allocated_trees"]
        assert trees["decision_run_id"] == health["ml_integrity"]["run_id"]
        assert summary["run"]["decision_run_id"] == health["ml_integrity"]["run_id"]
    assert len({json.dumps(r[3]["trees"], sort_keys=True) for r in results}) == 1
