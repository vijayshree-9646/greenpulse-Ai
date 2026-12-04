"""Read-only API for the Part B air-quality results (see app/air.py)."""

from fastapi import APIRouter, HTTPException, Query

from . import air

router = APIRouter(prefix="/api/air", tags=["air quality"])


@router.get("/summary")
def air_summary() -> dict:
    """Headline figures, data audit, drivers (B1), warning skill (B2), trees (B3), fire trend (B4), limits and sources."""
    return air.summary()


@router.get("/network")
def air_network() -> dict:
    """Verified reference monitors with their coverage in the modelling data (no modelled values)."""
    return air.network()


@router.get("/integrity")
def air_integrity() -> dict:
    """Integrity checks on the saved air-quality run (independent of the Part A checks)."""
    return air.integrity()


@router.get("/season")
def air_season(station: str = Query("Patiala", min_length=2, max_length=80, description="Monitor short name or part of its name, e.g. Patiala.")) -> dict:
    """Daily Oct-Nov 2026 holdout series: observed, model, model without fires, CAMS, upwind fires, coverage and errors."""
    result = air.season(station)
    if result is None:
        raise HTTPException(status_code=404, detail=f"No single monitor matches '{station}'. Available: {', '.join(air.stations())}.")
    return result


@router.get("/burn-seasons")
def air_burn_seasons() -> dict:
    """Oct-Nov of each year 2018-2026 at the four CPCB monitors, with coverage and trend statistics (B4)."""
    return air.burn_seasons()


@router.get("/warning")
def air_warning() -> dict:
    """Historical next-day exceedance evaluation per CPCB monitor: issue date, target date, probability, observed outcome (B2)."""
    return air.warning()


@router.get("/trees")
def air_trees(trees: int | None = Query(default=None, ge=1, le=100_000, description="Tree budget; one of the precomputed plans.")) -> dict:
    """Conditional PM2.5 removal (B3) for a planting plan, from the trees the plan actually allocates."""
    result = air.tree_benefit(trees)
    if result is None:
        from . import engine

        raise HTTPException(status_code=404, detail=f"No precomputed plan for {trees} trees. Available: {engine.plan_budgets()}.")
    return result
