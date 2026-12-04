import logging
import math
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Callable

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import air, config, engine, integrity, planting_eval, trends_series
from .ai.routes import BodySizeLimitMiddleware, router as ai_router
from .air_routes import router as air_router
from .data_loader import (
    dataset_status,
    ensure_data_dirs,
    first_row_from_df,
    load_optional_dataset,
    load_required_dataset,
    records_from_df,
    write_json,
)
from .external_apis import get_environment_data, get_recent_open_meteo
from .ml_routes import router as ml_router
from .security import LocalOnlyMiddleware
from .schemas import HealthResponse, StatusResponse
from .spatial import cell_feature_collection, cell_history_records, spatial_summary

logger = logging.getLogger("greenpulse.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_data_dirs()
    yield


app = FastAPI(title=config.PROJECT_NAME, version=config.API_VERSION, lifespan=lifespan)

app.add_middleware(BodySizeLimitMiddleware, path_prefix="/api/ai/", max_bytes=config.AI_MAX_REQUEST_BYTES)
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=False,
    # POST is used only by the AI Copilot endpoints; every data endpoint is read-only GET.
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
# Outermost: refuse non-local Host headers and state-changing requests from other web pages (not authentication).
app.add_middleware(LocalOnlyMiddleware)
app.include_router(ai_router)
# Model cards, figures and raw ML outputs of the offline pipeline (backend/ml).
app.include_router(ml_router)
# Part B air-quality results (drivers, fire trend, next-day warning, trees). Context only, never priority.
app.include_router(air_router)


@app.exception_handler(engine.EngineUnavailable)
async def engine_unavailable_handler(_: Request, exc: engine.EngineUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def unexpected_error_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled API error", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error. See the server log for details."})


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _history_metadata(records: list[dict[str, Any]], dataset: str) -> dict[str, Any]:
    numeric = pd.to_numeric(pd.Series([r.get("year") for r in records], dtype=object), errors="coerce")
    years = sorted({int(year) for year in numeric if math.isfinite(year)})
    seasons = sorted({str(r.get("season")) for r in records if r.get("season")})
    return {
        "dataset": dataset,
        "available": bool(years),
        "baseline_year": years[0] if years else None,
        "latest_year": years[-1] if years else None,
        "years": years,
        "season": ", ".join(seasons) if seasons else None,
        "record_count": len(records),
    }


@app.get("/", response_model=StatusResponse)
def root() -> dict[str, str]:
    return {"project": config.PROJECT_NAME, "status": "running", "scope": "AHP-weighted ML decision engine"}


def _integrity_status() -> dict[str, Any]:
    report = integrity.report()
    return {"status": report.get("status"), "servable": report.get("servable"), "run_at_utc": report.get("run_at_utc"),
            "run_id": report.get("run_id"),
            "failed_checks": [c["id"] for c in report.get("checks", []) if c.get("status") == "error"],
            "stale_inputs": report.get("stale_inputs", [])}


def _air_integrity_status() -> dict[str, Any]:
    report = air.integrity()
    return {"status": report.get("status"), "servable": report.get("servable"), "run_id": report.get("run_id"),
            "decision_run_id": report.get("decision_run_id"), "b3_compatible": report.get("b3_compatible"),
            "failed_checks": [c["id"] for c in report.get("checks", []) if c.get("status") == "error"],
            "warnings": [c["id"] for c in report.get("checks", []) if c.get("status") == "warning"]}


@app.get("/health", response_model=HealthResponse)
def health() -> dict[str, Any]:
    status = dataset_status()
    return {
        "ok": True,
        "version": config.API_VERSION,
        "required_datasets_available": status["required_available"],
        "engine_available": engine.available(),
        "air_quality_models_available": air.available(),
        "ml_integrity": _integrity_status(),
        "air_integrity": _air_integrity_status(),
        "datasets": status,
    }


@app.get("/summary")
def summary() -> dict:
    return first_row_from_df(load_required_dataset("summary"))


@app.get("/zones/ndvi")
def zones_ndvi() -> list[dict]:
    return records_from_df(load_required_dataset("zone_ndvi"))


@app.get("/zones/land-cover")
def zones_land_cover() -> list[dict]:
    return records_from_df(load_required_dataset("land_cover"))


@app.get("/zones/historical-ndvi")
def zones_historical_ndvi() -> list[dict]:
    return records_from_df(load_required_dataset("historical_ndvi"))


@app.get("/zones/landsat-history")
def zones_landsat_history() -> dict:
    df = load_optional_dataset("landsat_history")
    if df.empty:
        return {"message": "Optional Landsat historical NDVI file is not available.", "records": [], "metadata": None}
    records = records_from_df(df)
    return {
        "message": "Optional Landsat historical NDVI file loaded.",
        "records": records,
        "metadata": _history_metadata(records, "Landsat annual composite (secondary context)"),
    }


@app.get("/aqi/open-meteo/recent")
def aqi_open_meteo_recent(
    start_date: str | None = Query(default=None, max_length=10),
    end_date: str | None = Query(default=None, max_length=10),
) -> dict:
    try:
        return get_recent_open_meteo(start_date=start_date, end_date=end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/environment/current")
def environment_current(refresh: bool = Query(default=False)) -> dict:
    return get_environment_data(history_hours=168, force_refresh=refresh)


@app.get("/api/environment/air-quality/history")
def environment_air_quality_history(
    hours: int = Query(default=168, ge=24, le=168),
    refresh: bool = Query(default=False),
) -> dict:
    return get_environment_data(history_hours=hours, force_refresh=refresh)


@app.get("/api/spatial/cells")
def spatial_cells() -> dict:
    payload = dict(cell_feature_collection())
    if not payload["available"]:
        payload["message"] = "Optional 50 m spatial cell dataset is not available."
        return payload
    features = engine.merge_into_features(payload["geojson"]["features"])
    payload["geojson"] = {"type": "FeatureCollection", "features": features}
    payload["scored_count"] = sum(1 for feature in features if feature["properties"].get("scored"))
    return payload


@app.get("/api/spatial/cells/history")
def spatial_cell_history(
    cell_id: str | None = Query(default=None, max_length=64, pattern=r"^[A-Za-z0-9_,.\-]+$"),
    zone_id: str | None = Query(default=None, max_length=32, pattern=r"^[A-Za-z0-9_\-]+$"),
) -> dict:
    if not cell_id and not zone_id:
        raise HTTPException(status_code=422, detail="Provide cell_id or zone_id.")
    records = cell_history_records(cell_id=cell_id, zone_id=zone_id)
    return {"count": len(records), "records": records}


# ---------------------------------------------------------------- decision engine


def _require_engine() -> None:
    if not engine.available():
        raise HTTPException(status_code=503, detail=engine.unavailable_reason())


# ---------------------------------------------------------------- observed series (Vegetation Trends page)


def _series(loader: Callable[..., dict], unit: str, item_id: str | None) -> dict:
    try:
        return loader(unit, item_id)
    except trends_series.SeriesNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/trends/monthly")
def monthly_ndvi(
    unit: str = Query(default="campus", pattern="^(campus|zone|cell)$"),
    id: str | None = Query(default=None, max_length=64, pattern=r"^[A-Za-z0-9_,.\-]+$"),  # noqa: A002 - public query name
) -> dict:
    """Monthly Sentinel-2 NDVI (2019-2025) for the campus, a zone or one scored cell."""
    return _series(trends_series.monthly_series, unit, id)


@app.get("/api/trends/lst")
def summer_lst(
    unit: str = Query(default="campus", pattern="^(campus|zone|cell)$"),
    id: str | None = Query(default=None, max_length=64, pattern=r"^[A-Za-z0-9_,.\-]+$"),  # noqa: A002 - public query name
) -> dict:
    """Summer (April-June) Landsat land surface temperature and NDVI by year."""
    return _series(trends_series.lst_series, unit, id)


@app.get("/api/method")
def priority_method() -> dict:
    """Criteria, AHP weights and consistency, robustness and the zone rule."""
    _require_engine()
    return {**engine.method(), "air_quality": {
        "models_available": air.available(),
        "integrity_status": air.integrity().get("status"),
        "role": "Context only: PM2.5 is not a priority criterion.",
        "modules": {"B1": "daily PM2.5 drivers (fires, weather, season)", "B2": "historical next-day threshold-exceedance warning",
                    "B3": "conditional PM2.5 removal by tree canopy", "B4": "burning-season fire and PM2.5 trends"},
        "endpoints": ["/api/air/summary", "/api/air/network", "/api/air/season", "/api/air/burn-seasons", "/api/air/warning",
                      "/api/air/trees", "/api/air/integrity"],
    }}


@app.get("/api/priority/cells")
def priority_cells() -> dict:
    """Every scored 50 m cell: criteria (raw + 0-100), priority, rank, robustness and model outputs."""
    _require_engine()
    rows = engine.cells()
    return {"count": len(rows), "criteria": [c["key"] for c in engine.CRITERIA], "weights": engine.weights(),
            "top_k": engine.top_k(), "cells": rows, "disclaimer": engine.DISCLAIMER}


@app.get("/api/priority/cells/{cell_id}")
def priority_cell(cell_id: str) -> dict:
    if len(cell_id) > 64:
        raise HTTPException(status_code=422, detail="Cell ID too long.")
    _require_engine()
    row = engine.cell(cell_id)
    if row is None:
        raise HTTPException(status_code=404, detail="This cell is not scored (cells under 1,000 m² are excluded).")
    return {**row, "contributions": engine.contributions(row)}


@app.get("/api/priority/zones")
def priority_zones() -> dict:
    """Zones ranked by the area-weighted mean priority of their cells."""
    _require_engine()
    return {"zone_rule": engine.ZONE_RULE, "zones": engine.zones(), "top_k": engine.top_k()}


@app.get("/api/plan")
def planting_plan(trees: int | None = Query(default=None, ge=1, le=100_000, description="Number of trees; one of the precomputed budgets.")) -> dict:
    _require_engine()
    budget = trees or engine.default_budget()
    result = engine.plan(budget) if budget else None
    if result is None:
        raise HTTPException(status_code=404, detail=f"No precomputed plan for {trees} trees. Available: {engine.plan_budgets()}.")
    return result


@app.get("/api/plan/fair-comparison")
def planting_fair_comparison() -> dict:
    """The saved plans against baselines that obey every optimiser constraint, with an independent feasibility check."""
    _require_engine()
    return planting_eval.fair_comparison()


@app.get("/dashboard")
def dashboard() -> dict:
    notes = list(config.DASHBOARD_NOTES)

    def safe_load(label: str, loader: Callable[[], Any], fallback: Any) -> Any:
        try:
            return loader()
        except HTTPException as exc:
            notes.append(f"{label}: {exc.detail}")
        except engine.EngineUnavailable as exc:
            notes.append(f"{label}: {exc}")
        except Exception:
            logger.exception("Dashboard section failed: %s", label)
            notes.append(f"{label}: could not be prepared. See the server log for details.")
        return fallback

    summary_payload = safe_load("Campus summary", lambda: first_row_from_df(load_required_dataset("summary")), {})
    historical_payload = safe_load(
        "Historical NDVI", lambda: records_from_df(load_required_dataset("historical_ndvi")), []
    )
    recent_aqi_payload = safe_load("Modelled air quality", get_environment_data, {})
    spatial_payload = safe_load("50 m spatial analysis", spatial_summary, {})
    engine_payload = safe_load("Decision engine", engine.dashboard_block, {"available": False})

    payload = {
        "summary": summary_payload,
        "engine": engine_payload,
        "historical_ndvi": historical_payload,
        "recent_aqi": recent_aqi_payload,
        "spatial_analysis": spatial_payload,
        "datasets": {
            "sentinel2_zone_history": _history_metadata(historical_payload, "Sentinel-2 seasonal composite"),
        },
        "notes": notes,
        "generated_at": _utc_now_iso(),
    }
    write_json(config.PROCESSED_DASHBOARD_FILE, payload)
    return payload
