"""Loading and validation of the 50 m cell datasets exported from Earth Engine."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import config


class DatasetError(ValueError):
    """Raised when a required dataset is missing or malformed."""


REQUIRED_COLUMNS = {
    "master": [
        "cell_id", "zone_id", "zone_name", "cell_area_m2", "centroid_latitude",
        "centroid_longitude", "mean_ndvi", "mean_ndbi", "mean_ndwi",
        "green_cover_percent", "built_up_percent", "tree_percent", "grass_percent",
        "bare_land_percent", "potential_plantable_percent",
    ],
    "sentinel2": ["cell_id", "zone_id", "year", "image_count", "mean_ndvi", "green_cover_percent"],
    "landsat": ["cell_id", "zone_id", "year", "image_count", "mean_ndvi_landsat", "valid_fraction_landsat"],
}


@dataclass
class CellData:
    master: pd.DataFrame
    sentinel2: pd.DataFrame
    landsat: pd.DataFrame | None
    hashes: dict[str, str]


def file_sha256(path: Path) -> str:
    """SHA-256 used for run provenance (text files hashed with LF line endings; see ml/provenance.py)."""
    from .provenance import file_sha256 as _file_sha256

    return _file_sha256(path)


def _read(path: Path, kind: str) -> pd.DataFrame:
    frame = pd.read_csv(path, encoding="utf-8-sig")
    frame.columns = [str(c).strip() for c in frame.columns]
    missing = [c for c in REQUIRED_COLUMNS[kind] if c not in frame.columns]
    if missing:
        raise DatasetError(f"{path.name} is missing columns: {missing}")
    frame = frame.drop(columns=[c for c in (".geo", "system:index") if c in frame.columns])
    frame["cell_id"] = frame["cell_id"].astype(str).str.strip()
    frame["zone_id"] = frame["zone_id"].astype(str).str.strip()
    if "year" in frame.columns:
        if not frame["year"].map(lambda v: pd.notna(v) and float(v).is_integer()).all():
            raise DatasetError(f"{path.name} has non-integer or missing years")
        frame["year"] = frame["year"].astype(int)
        if frame.duplicated(["cell_id", "year"]).any():
            raise DatasetError(f"{path.name} has duplicate cell-year rows")
    elif frame["cell_id"].duplicated().any():
        raise DatasetError(f"{path.name} has duplicate cell IDs")
    return frame


def load_cell_data(raw_dir: Path | None = None) -> CellData:
    raw_dir = Path(raw_dir or config.RAW_DIR)
    paths = {kind: raw_dir / name for kind, name in config.FILES.items()}
    for kind in ("master", "sentinel2"):
        if not paths[kind].exists():
            raise DatasetError(f"Required dataset not found: {paths[kind]}")
    master = _read(paths["master"], "master")
    sentinel2 = _read(paths["sentinel2"], "sentinel2")
    landsat = _read(paths["landsat"], "landsat") if paths["landsat"].exists() else None
    hashes = {kind: file_sha256(p) for kind, p in paths.items() if p.exists()}

    unknown = set(sentinel2["cell_id"]) - set(master["cell_id"])
    if unknown:
        raise DatasetError(f"Sentinel-2 history has {len(unknown)} cells not in the master table")
    return CellData(master=master, sentinel2=sentinel2, landsat=landsat, hashes=hashes)
