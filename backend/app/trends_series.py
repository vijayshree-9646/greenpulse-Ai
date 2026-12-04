"""Read-only monthly NDVI and summer land-surface-temperature series for the Vegetation Trends page.

Sources are the Earth Engine exports the offline pipeline already uses (data/raw/gee):

* ``gp_cells_monthly_ndvi_*.csv``  - monthly Sentinel-2 NDVI per 50 m cell (M1b input)
* ``gp_cells_lst_summer_*.csv``    - April-June Landsat LST and NDVI per cell and year (M6 input)

The filters match the pipeline exactly: only scored cells (area >= 1,000 m2, the set in
cell_priority.csv), monthly rows need ``valid_fraction >= 0.5``, LST rows need ``clear_obs >= 1``.
Zone and campus values are cell-area-weighted means, the same aggregation rule the decision engine
uses for zones. Nothing here is modelled: these are observed satellite values, and LST is a
land surface temperature, not an air temperature.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pandas as pd

from . import config, ml_results

GEE_DIR = config.RAW_DATA_DIR / "gee"
MONTHLY_PATTERN = "gp_cells_monthly_ndvi_*.csv"
LST_PATTERN = "gp_cells_lst_summer_*.csv"
MIN_VALID_FRACTION = 0.5
MIN_CLEAR_OBS = 1
UNITS = ("campus", "zone", "cell")
_cache: dict[str, Any] = {}


class SeriesNotFound(LookupError):
    """The requested zone or cell has no rows (unknown id, or an unscored fragment)."""


def _find(pattern: str) -> Path | None:
    files = sorted(GEE_DIR.glob(pattern))
    return files[-1] if files else None


def _scored_cells() -> pd.DataFrame | None:
    frame = ml_results._csv("cell_priority.csv")  # noqa: SLF001 - shared CSV reader
    if frame is None or not {"cell_id", "zone_id", "zone_name"} <= set(frame.columns):
        return None
    frame["zone_id"] = frame["zone_id"].astype(str).str.strip()
    return frame[["cell_id", "zone_id", "zone_name"]].drop_duplicates("cell_id")


def _load(kind: str) -> pd.DataFrame | None:
    path = _find(MONTHLY_PATTERN if kind == "monthly" else LST_PATTERN)
    scored = _scored_cells()
    if path is None or scored is None:
        return None
    key = (str(path), path.stat().st_mtime_ns, ml_results._key())  # noqa: SLF001
    cached = _cache.get(kind)
    if cached and cached[0] == key:
        return cached[1]
    frame = pd.read_csv(path)
    frame["cell_id"] = frame["cell_id"].astype(str).str.strip()
    frame = frame.merge(scored, on="cell_id", how="inner")
    if kind == "monthly":
        frame = frame[pd.to_numeric(frame["valid_fraction"], errors="coerce") >= MIN_VALID_FRACTION]
        frame = frame.dropna(subset=["ndvi", "year", "month"])
        frame["month"] = frame["month"].astype(int)
    else:
        frame = frame[pd.to_numeric(frame["clear_obs"], errors="coerce") >= MIN_CLEAR_OBS].dropna(subset=["lst_c", "year"])
    frame["year"] = frame["year"].astype(int)
    frame["weight"] = pd.to_numeric(frame["cell_area_m2"], errors="coerce").fillna(0.0).clip(lower=0.0)
    frame = frame.reset_index(drop=True)
    _cache[kind] = (key, frame, path.name)
    return frame


def _source(kind: str) -> str | None:
    cached = _cache.get(kind)
    return cached[2] if cached else None


def _r(value: Any, digits: int = 4) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, digits) if math.isfinite(number) else None


def _weighted(group: pd.DataFrame, column: str) -> float | None:
    values = pd.to_numeric(group[column], errors="coerce")
    mask = values.notna() & (group["weight"] > 0)
    if not mask.any():
        return None
    return float((values[mask] * group.loc[mask, "weight"]).sum() / group.loc[mask, "weight"].sum())


def _subset(frame: pd.DataFrame, unit: str, item_id: str | None) -> tuple[pd.DataFrame, dict[str, Any]]:
    if unit not in UNITS:
        raise ValueError(f"unit must be one of {', '.join(UNITS)}")
    if unit == "campus":
        return frame, {"unit": "campus", "id": None, "label": "Campus (all scored cells)"}
    if not item_id:
        raise ValueError(f"id is required for unit '{unit}'")
    column = "zone_id" if unit == "zone" else "cell_id"
    subset = frame[frame[column].astype(str) == str(item_id)]
    if subset.empty:
        raise SeriesNotFound(f"No {unit} '{item_id}' among the scored cells (cells under 1,000 m² are excluded).")
    label = f"{item_id} · {subset['zone_name'].iloc[0]}"
    return subset, {"unit": unit, "id": str(item_id), "label": label, "zone_id": str(subset["zone_id"].iloc[0])}


def monthly_series(unit: str = "campus", item_id: str | None = None) -> dict[str, Any]:
    frame = _load("monthly")
    if frame is None:
        return {"available": False, "note": "Monthly Sentinel-2 NDVI export (gee/03) or the saved ML run is not available."}
    subset, meta = _subset(frame, unit, item_id)
    series = []
    for (year, month), group in subset.groupby(["year", "month"], sort=True):
        series.append({"date": f"{year:04d}-{month:02d}", "year": int(year), "month": int(month),
                       "ndvi": _r(_weighted(group, "ndvi")), "cells": int(group["cell_id"].nunique()),
                       "valid_fraction_mean": _r(group["valid_fraction"].mean(), 3)})
    climatology = []
    for month, group in subset.groupby("month", sort=True):
        climatology.append({"month": int(month), "ndvi": _r(_weighted(group, "ndvi")), "years": int(group["year"].nunique())})
    years = sorted({row["year"] for row in series})
    by_year = {year: [row for row in series if row["year"] == year] for year in years}
    payload: dict[str, Any] = {
        "available": True, **meta, "series": series, "climatology": climatology,
        "years": years, "months_with_data": len(series),
        "incomplete_years": [year for year, rows in by_year.items() if len(rows) < 12],
        "trend": _monthly_trend(meta),
        "source": _source("monthly"),
        "method": ("Monthly Sentinel-2 NDVI per 50 m cell from Earth Engine; months with less than 50% clear pixels in a "
                   "cell are dropped. Zone and campus values are cell-area-weighted means of the scored cells."),
        "caveat": ("Monsoon months have fewer clear scenes, so some months are missing or noisier. The seasonal Kendall "
                   "test treats months as independent, so its significance can be overstated."),
    }
    return ml_results._clean(payload)  # noqa: SLF001


def _monthly_trend(meta: dict[str, Any]) -> dict[str, Any] | None:
    trends = ml_results._csv("cell_monthly_trends.csv")  # noqa: SLF001
    if trends is None or "trend" not in trends:
        return None
    if meta["unit"] == "cell":
        row = trends[trends["cell_id"] == meta["id"]]
        if row.empty:
            return None
        rec = row.iloc[0]
        return {"test": "Seasonal Kendall (M1b)", "trend": rec.get("trend"), "p": _r(rec.get("seasonal_kendall_p"), 5),
                "q_fdr": _r(rec.get("seasonal_kendall_q"), 5), "sen_slope_per_year": _r(rec.get("seasonal_sen_slope"), 5),
                "months_observed": int(rec.get("months_observed") or 0)}
    subset = trends if meta["unit"] == "campus" else trends[trends["zone_id"].astype(str) == meta["id"]]
    counts = subset["trend"].value_counts().to_dict()
    return {"test": "Seasonal Kendall (M1b), cells per result", "cells": int(len(subset)),
            "counts": {str(k): int(v) for k, v in counts.items()}}


def lst_series(unit: str = "campus", item_id: str | None = None) -> dict[str, Any]:
    frame = _load("lst")
    if frame is None:
        return {"available": False, "note": "Summer Landsat LST export (gee/02) or the saved ML run is not available."}
    subset, meta = _subset(frame, unit, item_id)
    series = []
    for year, group in subset.groupby("year", sort=True):
        series.append({"year": int(year), "lst_c": _r(_weighted(group, "lst_c"), 3), "ndvi": _r(_weighted(group, "ndvi"), 4),
                       "cells": int(group["cell_id"].nunique())})
    heat = ml_results._json("heat_summary.json") or {}  # noqa: SLF001
    panel = ((heat.get("campus_cells") or {}).get("panel_fixed_effects")) or {}
    payload = {
        "available": True, **meta, "series": series, "source": _source("lst"),
        "panel_association": {"lst_change_c_per_0_1_ndvi": _r(panel.get("lst_change_c_per_0_1_ndvi"), 3),
                              "ci95": [_r(x, 3) for x in panel.get("ci95_cell_bootstrap", [])],
                              "note": panel.get("note")} if panel else None,
        "method": ("Mean April-June Landsat land surface temperature (LST) and NDVI per year; cells need at least one "
                   "clear observation. Zone and campus values are cell-area-weighted means of the scored cells."),
        "caveat": ("LST is the temperature of the ground surface seen by the satellite, not air temperature. The thermal band "
                   "is 100 m, resampled to the 50 m grid. Year-to-year changes include weather."),
    }
    return ml_results._clean(payload)  # noqa: SLF001
