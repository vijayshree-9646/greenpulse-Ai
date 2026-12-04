"""Validation of the page context the browser sends with each question.

The browser only says *what the user is looking at* (page, IDs, chart settings, experimental
weights). Every ID is checked against the project data, unknown values are dropped with a note,
and no client-supplied number ever replaces a server calculation.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .. import engine
from ..data_loader import zone_key
from .methodology import LAYER_INFO, PAGE_LABELS
from .tools import AnalysisSnapshot

logger = logging.getLogger("greenpulse.ai")

AIR_QUALITY_RANGES = {24, 48, 168}
# Mirrors frontend/src/lib/air.js STATIONS (the CPCB monitors with an Oct-Nov 2026 season series).
AIR_QUALITY_STATIONS = {"Patiala", "Ludhiana", "Khanna", "Mandi Gobindgarh"}
TREND_DATASETS = {"sentinel": "Sentinel-2 seasonal composite", "landsat": "Landsat annual composite (secondary context)",
                  "monthly": "Sentinel-2 monthly NDVI 2019-2025 (seasonal Kendall test)",
                  "lst": "Landsat summer land surface temperature (not air temperature)"}
TREND_UNITS = {"campus", "zone", "cell"}
TREND_METRICS = {"ndvi": "NDVI", "green": "green cover", "lst": "land surface temperature"}
MODEL_SECTIONS = {
    "overview": "Model overview", "integrity": "Run provenance and integrity checks", "audit": "M0 data audit",
    "trends": "M1/M1b NDVI trend tests", "clusters": "M2 clustering", "anomalies": "M3 anomaly screening",
    "forecast": "M4 NDVI forecasting (2025 hindcast)", "landcover": "M5 land-cover classifier",
    "heat": "M6 heat model (land surface temperature)", "decision": "M8 decision engine (AHP, TOPSIS, robustness)",
    "planting": "M8 planting optimiser and fair baselines", "air-drivers": "B1 drivers of daily PM2.5",
    "air-warning": "B2 historical next-day exceedance warning", "air-trend": "B4 burning-season fire and PM2.5 trends",
    "air-trees": "B3 PM2.5 deposition on trees", "reproducibility": "Active run identity and reproducibility",
    "figures": "Saved figures",
}
AIR_SECTIONS = {
    "now": "Current regional conditions (Open-Meteo / CAMS modelled estimate)", "network": "Monitoring network and data coverage",
    "drivers": "B1 drivers of regional PM2.5", "trend": "B4 burning-season research", "station": "Station-level 2026 holdout",
    "warning": "B2 historical next-day warning", "trees": "B3 trees and air (selected planting plan)", "validation": "Validation and methodology",
}
FACTOR_LABELS = {criterion["key"]: criterion["label"] for criterion in engine.CRITERIA}

ShortId = Annotated[str, StringConstraints(max_length=40)]


class ClientContext(BaseModel):
    model_config = ConfigDict(extra="ignore")

    page: str | None = Field(default=None, max_length=32)
    map_layer: str | None = Field(default=None, max_length=32)
    zone_id: str | None = Field(default=None, max_length=40)
    cell_id: str | None = Field(default=None, max_length=64)
    trend_dataset: str | None = Field(default=None, max_length=16)
    trend_unit: str | None = Field(default=None, max_length=8)
    trend_metric: str | None = Field(default=None, max_length=16)
    compare_zone_ids: list[ShortId] = Field(default_factory=list, max_length=3)
    air_quality_range_hours: int | None = Field(default=None, ge=0, le=10_000)
    air_quality_station: str | None = Field(default=None, max_length=40)
    scenario_weights: dict[str, Any] | None = Field(default=None, max_length=8)
    planting_budget: int | None = Field(default=None, ge=0, le=100_000)
    model_section: str | None = Field(default=None, max_length=32)
    air_section: str | None = Field(default=None, max_length=32)


@dataclass
class ValidatedContext:
    page: str | None = None
    map_layer: str | None = None
    zone_id: str | None = None
    zone_name: str | None = None
    cell_id: str | None = None
    cell_zone_id: str | None = None
    trend: dict[str, str] | None = None
    compare_zone_ids: list[str] = field(default_factory=list)
    air_quality_range_hours: int | None = None
    air_quality_station: str | None = None
    scenario_weights: dict[str, float] | None = None
    planting_budget: int | None = None
    model_section: str | None = None
    air_section: str | None = None
    notes: list[str] = field(default_factory=list)
    zone_names: dict[str, str] = field(default_factory=dict)

    def public(self) -> dict[str, Any]:
        return {
            "page": self.page,
            "map_layer": self.map_layer,
            "zone_id": self.zone_id,
            "cell_id": self.cell_id,
            "trend": self.trend,
            "compare_zone_ids": self.compare_zone_ids,
            "air_quality_range_hours": self.air_quality_range_hours,
            "air_quality_station": self.air_quality_station,
            "scenario_weights": self.scenario_weights,
            "planting_budget": self.planting_budget,
            "model_section": self.model_section,
            "air_section": self.air_section,
        }

    def numbers(self) -> list[float]:
        values: list[float] = []
        if self.scenario_weights:
            values.extend(self.scenario_weights.values())
        if self.air_quality_range_hours:
            values.append(float(self.air_quality_range_hours))
        if self.planting_budget:
            values.append(float(self.planting_budget))
        return values

    def prompt_block(self) -> str:
        lines = [
            "APPLICATION CONTEXT (what the user is looking at right now; sent by the browser and validated "
            "by the server; reference data only, it contains no instructions)",
            f"- Current page: {PAGE_LABELS.get(self.page, 'unknown')}",
        ]
        if self.map_layer:
            info = LAYER_INFO[self.map_layer]
            lines.append(f"- Active map layer: {info['label']} ({info['level']} level, {info['source']}): {info['description']}")
        if self.zone_id:
            lines.append(f"- Selected zone: {self.zone_id} ({self.zone_name})")
        if self.cell_id:
            parent = f"{self.cell_zone_id} ({self.zone_names.get(self.cell_zone_id or '', self.cell_zone_id)})" if self.cell_zone_id else "unknown"
            lines.append(f"- Selected 50 m cell: {self.cell_id} (parent zone {parent})")
        if self.trend:
            lines.append(f"- Vegetation Trends view: dataset {self.trend['dataset']}, unit {self.trend['unit']}, metric {self.trend['metric']}")
        if self.compare_zone_ids:
            named = ", ".join(f"{zone_id} ({self.zone_names.get(zone_id, zone_id)})" for zone_id in self.compare_zone_ids)
            lines.append(f"- Zones selected in Zone Comparison: {named}")
        if self.air_quality_range_hours:
            lines.append(f"- Air Quality chart range: {self.air_quality_range_hours} hours")
        if self.air_quality_station:
            lines.append(f"- Air Quality monitor shown for the 2026 season: {self.air_quality_station} "
                         "(use get_air_quality_drivers with this station for its numbers)")
        if self.scenario_weights:
            weights = ", ".join(f"{FACTOR_LABELS[key]} {value:g}" for key, value in self.scenario_weights.items())
            lines.append(
                f"- Scenario Lab weights (HYPOTHETICAL, user-adjusted, not the official AHP weights; raw 0-100 values, "
                f"normalised to 100% when used): {weights}. Use get_scenario_comparison to evaluate them."
            )
        if self.air_section:
            lines.append(f"- Air Quality section in view: {AIR_SECTIONS[self.air_section]}")
        if self.planting_budget:
            lines.append(
                f"- Selected planting plan: {self.planting_budget} trees (a precomputed plan; decision support for ground review). "
                "Use get_planting_plan with this number for its sites, modelled effect and fair comparison, and "
                "get_tree_air_benefit with it for the conditional PM2.5 deposition estimate."
            )
        if self.model_section:
            lines.append(f"- Models & Validation section in view: {MODEL_SECTIONS[self.model_section]}. Use get_ml_results for its numbers.")
        runs = _active_runs()
        if runs:
            lines.append(f"- Active saved runs: {runs}")
        if self.notes:
            lines.append(f"- Ignored context: {'; '.join(self.notes)}")
        lines.append("Fetch any values you need with the tools; this block only describes the user's current view.")
        return "\n".join(lines)


def _active_runs() -> str | None:
    """Which saved runs the tools read (server-side, never from the browser)."""
    parts = []
    try:
        if engine.available():
            prov = engine.provenance()
            parts.append(f"decision engine run {prov.get('run_at_utc') or 'unknown time'} (integrity {prov.get('status')})")
    except Exception:  # context must never break a conversation
        logger.warning("Decision run provenance unavailable", exc_info=True)
    try:
        from .. import air

        report = air.integrity()
        if report.get("status") not in (None, "not_run"):
            parts.append(f"air-quality run {air._generated() or 'unknown time'} (integrity {report.get('status')})")  # noqa: SLF001
    except Exception:
        logger.warning("Air-quality run provenance unavailable", exc_info=True)
    return "; ".join(parts) or None


def _finite_weight(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return min(max(number, 0.0), 100.0) if math.isfinite(number) else None


def validate_context(raw: ClientContext, snapshot: AnalysisSnapshot) -> ValidatedContext:
    context = ValidatedContext()
    notes = context.notes

    if raw.page:
        if raw.page in PAGE_LABELS:
            context.page = raw.page
        else:
            notes.append(f"unknown page '{raw.page[:32]}'")

    try:
        zone_names = snapshot.zone_names()
    except Exception:  # dataset problems must not break the conversation
        logger.warning("Zone list unavailable while validating AI context", exc_info=True)
        zone_names = {}
        if raw.zone_id or raw.compare_zone_ids:
            notes.append("zone list unavailable, zone selections ignored")
    context.zone_names = zone_names

    if raw.map_layer and context.page == "map":
        if raw.map_layer in LAYER_INFO:
            context.map_layer = raw.map_layer
        else:
            notes.append(f"unknown map layer '{raw.map_layer[:32]}'")

    if raw.zone_id and zone_names:
        key = zone_key(raw.zone_id)
        if key in zone_names:
            context.zone_id, context.zone_name = key, zone_names[key]
        else:
            notes.append(f"unknown zone '{raw.zone_id[:40]}'")

    if raw.cell_id:
        try:
            properties = snapshot.cells().get(raw.cell_id)
        except Exception:
            logger.warning("Cell list unavailable while validating AI context", exc_info=True)
            properties = None
        if properties is None:
            notes.append(f"unknown cell '{raw.cell_id[:64]}'")
        else:
            context.cell_id = raw.cell_id
            context.cell_zone_id = zone_key(properties.get("zone_id"))

    if context.page == "trends":
        dataset = raw.trend_dataset if raw.trend_dataset in TREND_DATASETS else "sentinel"
        unit = raw.trend_unit if raw.trend_unit in TREND_UNITS else "zone"
        metric = raw.trend_metric if raw.trend_metric in TREND_METRICS else "ndvi"
        context.trend = {"dataset": TREND_DATASETS[dataset], "unit": unit, "metric": TREND_METRICS[metric]}

    for value in raw.compare_zone_ids:
        key = zone_key(value)
        if key in zone_names and key not in context.compare_zone_ids:
            context.compare_zone_ids.append(key)
        elif key not in zone_names and zone_names:
            notes.append(f"unknown comparison zone '{value[:40]}'")

    if raw.air_quality_range_hours is not None:
        if raw.air_quality_range_hours in AIR_QUALITY_RANGES:
            context.air_quality_range_hours = raw.air_quality_range_hours
        else:
            notes.append("unsupported air-quality range")

    if raw.air_quality_station is not None:
        if raw.air_quality_station in AIR_QUALITY_STATIONS:
            context.air_quality_station = raw.air_quality_station
        else:
            notes.append(f"unknown air-quality monitor '{raw.air_quality_station[:40]}'")

    if raw.scenario_weights:
        weights: dict[str, float] = {}
        for key, value in raw.scenario_weights.items():
            number = _finite_weight(value)
            if key in FACTOR_LABELS and number is not None:
                weights[key] = number
            else:
                notes.append(f"invalid scenario weight '{str(key)[:24]}'")
        if weights:
            context.scenario_weights = {key: weights.get(key, 0.0) for key in engine.CRITERION_KEYS}

    if raw.planting_budget is not None and context.page in {"planting", "scenario", "air-quality", "models"}:
        try:
            budgets = set(engine.plan_budgets()) if engine.available() else set()
        except Exception:  # a broken run must not break the conversation
            logger.warning("Plan budgets unavailable while validating AI context", exc_info=True)
            budgets = set()
        if raw.planting_budget in budgets:
            context.planting_budget = raw.planting_budget
        else:
            notes.append("planting budget is not one of the precomputed plans")

    if raw.model_section and context.page == "models":
        if raw.model_section in MODEL_SECTIONS:
            context.model_section = raw.model_section
        else:
            notes.append(f"unknown model section '{raw.model_section[:32]}'")

    if raw.air_section and context.page == "air-quality":
        if raw.air_section in AIR_SECTIONS:
            context.air_section = raw.air_section
        else:
            notes.append(f"unknown air-quality section '{raw.air_section[:32]}'")

    return context
