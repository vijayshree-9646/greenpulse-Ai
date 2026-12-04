"""B3 - PM2.5 removed by tree canopy (dry deposition), one shared calculation.

Used by the offline run (``air_models.run_b3``), the API (``app/air.py``), the Air Quality page,
the Planting Optimizer, exports, the Copilot and the MCP server, so every surface reports the same
numbers for the same plan.

    removal [kg/yr] = Vd [m/s] * C [ug/m3] * 1e-9 [kg/ug] * (1 - resuspension) * LAI * canopy [m2] * seconds/yr

Vd = deposition velocity, C = annual mean PM2.5, LAI = leaf area index (leaf m2 per canopy m2). The
low / central / high scenarios pair the low, central and high deposition velocity with the matching
leaf area index (the i-Tree style approach of Nowak et al. 2013).

These are conditional estimates of PM2.5 mass deposited on leaves under stated assumptions. They are
not measurements, and they do not translate into a stated change in ambient concentration or health
risk: regional smoke and winter weather dominate PM2.5 in Punjab.

Standard library only (no numpy), so the API can import it without the ML dependencies.
"""

from __future__ import annotations

import math
from typing import Any

SECONDS_PER_YEAR = 365 * 86400
DEFAULT_ASSUMPTIONS = {
    "deposition_velocity_cm_s": (0.03, 0.10, 0.50),
    "leaf_area_index": (3.0, 4.0, 5.0),
    "resuspension_share": 0.5,
}
SCENARIOS = ("low", "central", "high")


class AirBenefitError(ValueError):
    """Raised when an input makes the estimate meaningless (never silently replaced by a default)."""


def _finite_non_negative(name: str, value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise AirBenefitError(f"{name} is missing or not a number") from exc
    if not math.isfinite(number) or number < 0:
        raise AirBenefitError(f"{name} must be a finite, non-negative number")
    return number


def removal_kg_per_year(canopy_m2: float, concentration_ugm3: float, deposition_cm_s: float, leaf_area_index: float,
                        resuspension_share: float) -> float:
    canopy = _finite_non_negative("canopy area", canopy_m2)
    conc = _finite_non_negative("PM2.5 concentration", concentration_ugm3)
    vd = _finite_non_negative("deposition velocity", deposition_cm_s)
    lai = _finite_non_negative("leaf area index", leaf_area_index)
    res = _finite_non_negative("resuspension share", resuspension_share)
    if res > 1:
        raise AirBenefitError("resuspension share must be between 0 and 1")
    return vd / 100 * conc * 1e-9 * (1 - res) * lai * canopy * SECONDS_PER_YEAR


def scenarios(canopy_m2: float, concentration_ugm3: float, assumptions: dict | None = None) -> dict[str, float]:
    """Low / central / high removal (kg per year) for a canopy area."""
    a = assumptions or DEFAULT_ASSUMPTIONS
    vds, lais = a.get("deposition_velocity_cm_s"), a.get("leaf_area_index")
    if not vds or not lais or len(vds) != 3 or len(lais) != 3:
        raise AirBenefitError("deposition assumptions are missing (three deposition velocities and leaf area indices)")
    res = a.get("resuspension_share")
    return {name: removal_kg_per_year(canopy_m2, concentration_ugm3, vd, lai, res)
            for name, vd, lai in zip(SCENARIOS, vds, lais)}


def plan_benefit(allocated_trees: int, canopy_m2_per_tree: float, concentration_ugm3: float,
                 assumptions: dict | None = None) -> dict[str, Any]:
    """Conditional removal for a planting plan, from the trees actually allocated (not the requested budget)."""
    trees = _finite_non_negative("allocated trees", allocated_trees)
    if trees != int(trees):
        raise AirBenefitError("allocated trees must be a whole number")
    per_tree = _finite_non_negative("canopy per tree", canopy_m2_per_tree)
    canopy = trees * per_tree
    return {"allocated_trees": int(trees), "canopy_m2_per_tree": per_tree, "new_canopy_m2": canopy,
            "concentration_ugm3": float(concentration_ugm3),
            "removal_kg_per_year": scenarios(canopy, concentration_ugm3, assumptions)}
