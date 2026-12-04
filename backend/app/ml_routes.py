"""Read-only API for the offline ML phase-2 results (see app/ml_results.py)."""

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from . import integrity, ml_details, ml_results

router = APIRouter(prefix="/api/ml", tags=["ml"])


@router.get("/summary")
def ml_summary() -> dict:
    """Headline findings, model cards, decision engine and planting-plan curve."""
    return ml_results.ml_summary()


@router.get("/details")
def ml_details_route() -> dict:
    """Structured per-module results (audit, trends, clusters, anomalies, forecast, land cover, heat, decision)."""
    return ml_details.ml_details()


@router.get("/integrity")
def ml_integrity() -> dict:
    """Provenance and consistency checks of the saved ML run (input hashes, constraints, score arithmetic)."""
    return integrity.report()


@router.get("/cells")
def ml_cells() -> dict:
    """Per-cell ML results (priority, robustness, trend, cluster, anomaly, heat, planned trees)."""
    return ml_results.ml_cells()


@router.get("/cells/{cell_id}")
def ml_cell(cell_id: str) -> dict:
    if len(cell_id) > 64:
        raise HTTPException(status_code=422, detail="Cell ID too long.")
    row = ml_results.ml_cell(cell_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No ML results for this cell.")
    return row


@router.get("/plan")
def ml_plan(trees: int = Query(ge=1, le=100_000, description="Number of trees; one of the precomputed budgets.")) -> dict:
    plan = ml_results.ml_plan(trees)
    if plan is None:
        budgets = ml_results.ml_summary().get("planting", {}).get("tree_budgets", [])
        raise HTTPException(status_code=404, detail=f"No precomputed plan for {trees} trees. Available: {budgets}.")
    return plan


@router.get("/figures")
def ml_figures() -> dict:
    return {"figures": ml_results.list_figures()}


@router.get("/figures/{name}")
def ml_figure(name: str) -> FileResponse:
    path = ml_results.figure_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail="Figure not found.")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "max-age=300"})
