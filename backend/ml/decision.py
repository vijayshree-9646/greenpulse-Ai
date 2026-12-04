"""M8 - decision engine and planting optimiser.

Turns the validated ML/statistics outputs into a decision:

  1. Cell-level priority score (403 cells) from four measured criteria
     (heat, vegetation deficit, confirmed decline, built-up), weighted with
     the Analytic Hierarchy Process (AHP) and a consistency check.
  2. Robustness: Monte Carlo weight perturbation (Dirichlet) -> probability
     that each cell is in the top-K; TOPSIS as an independent ranking method;
     equal weights as a reference.
  3. Planting optimiser: mixed-integer linear programme (scipy / HiGHS)
     that chooses how many trees to plant in which cells for a given number
     of trees, subject to per-cell space limits, a minimum site size and a
     zone-fairness cap. Expected cooling uses the campus panel estimate
     (deg C per NDVI unit, with its 95 % CI). Compared with greedy and random
     plans and solved across a range of tree numbers.

All settings live in decision_config.json.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import Bounds, LinearConstraint, milp

from .planting_baselines import compare_plan, validate_plan

from . import config

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "decision_config.json"
CRITERIA = ["heat", "vegetation_deficit", "confirmed_decline", "built_up"]
RANDOM_INDEX = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45, 10: 1.49}


# ======================================================================= config
def load_config(path: Path | None = None) -> dict:
    return json.loads(Path(path or CONFIG_PATH).read_text(encoding="utf-8"))


# ======================================================================= AHP
SAATY_MIN, SAATY_MAX = 1 / 9, 9.0


def pairwise_matrix(judgements: dict[str, float], criteria: list[str]) -> np.ndarray:
    """Build a reciprocal matrix from 'a vs b': value judgements (Saaty scale 1/9 .. 9).

    Rejects anything that would silently give wrong weights: unknown or repeated criteria in a key,
    the same pair given twice (in either order), non-numeric / non-finite / non-positive values,
    values outside the Saaty scale and missing pairs.
    """
    n = len(criteria)
    index = {c: i for i, c in enumerate(criteria)}
    M = np.ones((n, n))
    seen: set[frozenset] = set()
    for key, value in judgements.items():
        parts = [s.strip() for s in str(key).split(" vs ")]
        if len(parts) != 2:
            raise ValueError(f"AHP judgement key '{key}' must look like 'criterion_a vs criterion_b'")
        a, b = parts
        if a not in index or b not in index:
            raise ValueError(f"Unknown criterion in AHP judgement '{key}'")
        if a == b:
            raise ValueError(f"AHP judgement '{key}' compares a criterion with itself")
        pair = frozenset((a, b))
        if pair in seen:
            raise ValueError(f"AHP judgement for '{a}' and '{b}' is given more than once")
        if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
            raise ValueError(f"AHP judgement '{key}' must be a number, not {type(value).__name__}")
        value = float(value)
        if not np.isfinite(value) or value <= 0:
            raise ValueError(f"AHP judgement '{key}' must be a positive, finite number")
        if not (SAATY_MIN - 1e-9 <= value <= SAATY_MAX + 1e-9):
            raise ValueError(f"AHP judgement '{key}' = {value:g} is outside the Saaty scale 1/9 .. 9")
        i, j = index[a], index[b]
        M[i, j], M[j, i] = value, 1.0 / value
        seen.add(pair)
    expected = n * (n - 1) // 2
    if len(seen) != expected:
        missing = [f"{a} vs {b}" for k, a in enumerate(criteria) for b in criteria[k + 1:] if frozenset((a, b)) not in seen]
        raise ValueError(f"AHP needs {expected} pairwise judgements, got {len(seen)}; missing: {', '.join(missing)}")
    return M


def ahp_weights(M: np.ndarray) -> dict:
    """Principal-eigenvector weights, lambda_max, consistency index and ratio (Saaty)."""
    n = M.shape[0]
    values, vectors = np.linalg.eig(M)
    k = int(np.argmax(values.real))
    w = np.abs(vectors[:, k].real)
    w = w / w.sum()
    lam = float(values[k].real)
    ci = (lam - n) / (n - 1) if n > 2 else 0.0
    ri = RANDOM_INDEX.get(n, 1.49)
    cr = ci / ri if ri > 0 else 0.0
    return {"weights": w, "lambda_max": lam, "consistency_index": ci, "consistency_ratio": cr,
            "consistent": bool(cr < 0.10)}


# ======================================================================= criteria
def _robust_scale(values: pd.Series) -> pd.Series:
    """Map to 0-100 using the 2nd-98th percentiles (limits the effect of outliers)."""
    lo, hi = values.quantile([0.02, 0.98])
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        return pd.Series(np.where(values.notna(), 50.0, np.nan), index=values.index)
    return ((values.clip(lo, hi) - lo) / (hi - lo) * 100).astype(float)


def build_criteria(output_dir: Path) -> tuple[pd.DataFrame, dict]:
    cells = pd.read_csv(output_dir / "cells_clean.csv")
    cells = cells[cells["included"]].set_index("cell_id")
    trends = pd.read_csv(output_dir / "cell_trends.csv").set_index("cell_id")
    df = cells[["zone_id", "zone_name", "cell_area_m2", "centroid_latitude", "centroid_longitude", "mean_ndbi"]].join(
        trends[["ndvi_mean_2018_2025", "s2_sen_slope", "s2_trend"]], how="inner")
    available = {}

    heat_path = output_dir / "cells_heat.csv"
    if heat_path.exists():
        heat = pd.read_csv(heat_path).set_index("cell_id")
        df = df.join(heat[["lst_mean"]], how="left")
        df["heat_raw"] = df["lst_mean"]
        available["heat"] = "Landsat summer LST (cells_heat.csv)"

    df["vegetation_deficit_raw"] = 1 - df["ndvi_mean_2018_2025"]
    available["vegetation_deficit"] = "1 - Sentinel-2 NDVI mean 2018-2025"

    monthly_path = output_dir / "cell_monthly_trends.csv"
    if monthly_path.exists():
        monthly = pd.read_csv(monthly_path).set_index("cell_id")
        df = df.join(monthly[["seasonal_sen_slope", "trend"]].rename(columns={"trend": "monthly_trend"}), how="left")
        confirmed = (df["monthly_trend"] == "significant decline") & (df["s2_sen_slope"] < 0)
        df["confirmed_decline_raw"] = np.where(confirmed, -df["seasonal_sen_slope"], 0.0)
        available["confirmed_decline"] = "monthly seasonal-Kendall decline confirmed by negative annual slope"
    else:
        confirmed = df["s2_trend"] == "significant decline"
        df["confirmed_decline_raw"] = np.where(confirmed, -df["s2_sen_slope"], 0.0)
        available["confirmed_decline"] = "annual Mann-Kendall decline (monthly series not available)"
    df["confirmed_decline_flag"] = confirmed

    df["built_up_raw"] = df["mean_ndbi"]
    available["built_up"] = "NDBI 2025"

    for c in CRITERIA:
        if f"{c}_raw" in df:
            df[f"{c}_score"] = _robust_scale(df[f"{c}_raw"])
    return df, available


# ======================================================================= ranking methods
def weighted_sum(S: np.ndarray, w: np.ndarray) -> np.ndarray:
    return S @ w


def topsis(S: np.ndarray, w: np.ndarray) -> np.ndarray:
    """TOPSIS closeness (0-1). All criteria are 'more = more need' (benefit type)."""
    norm = np.sqrt((S ** 2).sum(axis=0))
    norm[norm == 0] = 1
    V = S / norm * w
    best, worst = V.max(axis=0), V.min(axis=0)
    d_best = np.sqrt(((V - best) ** 2).sum(axis=1))
    d_worst = np.sqrt(((V - worst) ** 2).sum(axis=1))
    denom = d_best + d_worst
    denom[denom == 0] = 1
    return d_worst / denom


def _ranks(scores: np.ndarray) -> np.ndarray:
    return stats.rankdata(-scores, method="min").astype(int)


def _top(scores: np.ndarray, k: int) -> set:
    return set(np.argsort(-scores, kind="stable")[:k])


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if (a | b) else 1.0


def rank_stability(S: np.ndarray, w: np.ndarray, runs: int, concentration: float, k: int,
                   seed: int = config.SEED) -> dict:
    rng = np.random.default_rng(seed)
    base = weighted_sum(S, w)
    base_top = _top(base, k)
    in_top = np.zeros(len(S))
    all_ranks = np.empty((runs, len(S)), dtype=int)
    rhos, jacc = [], []
    for r in range(runs):
        wr = rng.dirichlet(np.maximum(w * concentration, 1e-3))
        sc = weighted_sum(S, wr)
        all_ranks[r] = _ranks(sc)
        top = _top(sc, k)
        for i in top:
            in_top[i] += 1
        rhos.append(stats.spearmanr(base, sc).statistic)
        jacc.append(_jaccard(base_top, top))
    return {
        "top_k_probability": in_top / runs,
        "rank_p05": np.percentile(all_ranks, 5, axis=0),
        "rank_p95": np.percentile(all_ranks, 95, axis=0),
        "median_spearman_vs_base": float(np.median(rhos)),
        "mean_top_k_jaccard_vs_base": float(np.mean(jacc)),
    }


# ======================================================================= planting
def cell_capacity(df: pd.DataFrame, output_dir: Path, p: dict) -> tuple[pd.Series, str]:
    canopy = p["canopy_m2_per_tree"]
    lc_path = output_dir / "cells_landcover_classifier.csv"
    if lc_path.exists():
        lc = pd.read_csv(lc_path).set_index("cell_id")
        open_pct = lc.get("grass_pct", 0) + lc.get("bare_pct", 0)
        open_area = (open_pct.reindex(df.index).fillna(0) / 100) * df["cell_area_m2"]
        cap = np.floor(open_area * p["landcover_usable_share_of_grass_and_bare"] / canopy)
        rule = "land-cover classifier: usable share of grass + bare area in each cell"
    else:
        cap = np.floor(df["cell_area_m2"] * p["fallback_max_new_canopy_share"] / canopy)
        cap = cap.where(df["ndvi_mean_2018_2025"] < p["skip_if_mean_ndvi_at_least"], 0)
        rule = (f"fallback until land cover (M5) exists: at most {p['fallback_max_new_canopy_share']:.0%} of a cell as new canopy; "
                f"cells with mean NDVI >= {p['skip_if_mean_ndvi_at_least']} skipped")
    return cap.clip(lower=0).astype(int), rule


def cooling_per_tree(df: pd.DataFrame, p: dict, beta: float) -> pd.Series:
    """Cell-average LST change (deg C) from one tree, and the same x cell area (deg C * m2)."""
    gain_per_tree = p["canopy_m2_per_tree"] * (p["canopy_ndvi"] - df["ndvi_mean_2018_2025"]).clip(lower=0) / df["cell_area_m2"]
    return gain_per_tree * beta  # negative = cooling


def solve_plan(benefit: np.ndarray, cap: np.ndarray, zones: np.ndarray, p: dict, budget: int,
               zone_cap: bool = True) -> dict:
    """MILP: max sum(benefit_i * n_i) s.t. sum(n_i) <= tree budget, n_i <= cap_i*y_i, n_i >= m*y_i, zone share."""
    n = len(benefit)
    m, share = p["min_trees_per_site"], p["max_zone_share_of_trees"]
    feasible = cap >= m
    obj = np.concatenate([-benefit, np.zeros(n)])
    rows, lb, ub = [], [], []
    rows.append(np.concatenate([np.ones(n), np.zeros(n)])); lb.append(-np.inf); ub.append(budget)
    A_cap = np.hstack([np.eye(n), -np.diag(cap.astype(float))])
    A_min = np.hstack([np.eye(n), -np.eye(n) * m])
    zone_rows = []
    for z in (np.unique(zones) if zone_cap else []):
        member = (zones == z).astype(float)
        zone_rows.append(np.concatenate([member - share, np.zeros(n)]))
    A = np.vstack([np.array(rows), A_cap, A_min] + ([np.array(zone_rows)] if zone_rows else []))
    lower = np.concatenate([lb, np.full(n, -np.inf), np.zeros(n), np.full(len(zone_rows), -np.inf)])
    upper = np.concatenate([ub, np.zeros(n), np.full(n, np.inf), np.zeros(len(zone_rows))])
    bounds = Bounds(np.zeros(2 * n), np.concatenate([np.where(feasible, cap, 0), feasible.astype(float)]))
    res = milp(obj, constraints=LinearConstraint(A, lower, upper), integrality=np.ones(2 * n), bounds=bounds,
               options={"time_limit": p.get("milp_time_limit_s", 60), "disp": False})
    if res.x is None:  # infeasible or no solution in time: report it, never relax a constraint to force a plan
        return {"status": res.message, "solver_status_code": int(res.status), "trees": np.zeros(n, dtype=int),
                "objective": 0.0, "mip_gap": None, "requested_trees": int(budget)}
    trees = np.round(res.x[:n]).astype(int)
    return {"status": "optimal" if res.status == 0 else res.message, "solver_status_code": int(res.status), "trees": trees,
            "objective": float(benefit @ trees), "mip_gap": float(getattr(res, "mip_gap", 0.0) or 0.0),
            "requested_trees": int(budget)}


def greedy_plan(order: np.ndarray, cap: np.ndarray, p: dict, budget: int) -> np.ndarray:
    """Fill cells in the given order with as many trees as fit (respecting the minimum site size)."""
    trees = np.zeros(len(cap), dtype=int)
    left = int(budget)
    for i in order:
        k = min(int(cap[i]), left)
        if k < p["min_trees_per_site"]:
            continue
        trees[i] = k
        left -= k
    return trees


def plan_metrics(trees: np.ndarray, df: pd.DataFrame, cool_per_tree: pd.Series, beta: float,
                 beta_ci: tuple[float, float], p: dict, hot_mask: np.ndarray, benefit: np.ndarray) -> dict:
    area = df["cell_area_m2"].to_numpy()
    cell_cooling = cool_per_tree.to_numpy() * trees  # deg C (negative)
    campus = float((cell_cooling * area).sum() / area.sum())
    sites = int((trees > 0).sum())
    scale = np.array(beta_ci) / beta if beta else np.array([1.0, 1.0])
    planted = trees > 0
    return {
        "trees": int(trees.sum()), "sites": sites,
        "new_canopy_m2": float(trees.sum() * p["canopy_m2_per_tree"]),
        "campus_mean_cooling_c": campus,
        "campus_mean_cooling_ci95_c": sorted([campus * scale[0], campus * scale[1]]),
        "hottest_decile_mean_cooling_c": float(cell_cooling[hot_mask].mean()) if hot_mask.any() else 0.0,
        "mean_cooling_in_planted_cells_c": float(cell_cooling[planted].mean()) if planted.any() else 0.0,
        "max_cell_cooling_c": float(cell_cooling.min()) if len(cell_cooling) else 0.0,
        "objective_priority_weighted": float(benefit @ trees),
        "max_zone_share_of_trees": float(pd.Series(trees, index=df["zone_id"].to_numpy()).groupby(level=0).sum().max() / trees.sum())
            if trees.sum() else 0.0,
    }


# ======================================================================= figures
def _figures(fig_dir: Path, df: pd.DataFrame, curve: pd.DataFrame, trees: np.ndarray, top_k: int) -> None:
    from matplotlib.figure import Figure

    fig_dir.mkdir(parents=True, exist_ok=True)
    lon, lat = df["centroid_longitude"], df["centroid_latitude"]

    def _plain(ax):
        ax.ticklabel_format(useOffset=False, style="plain")

    fig = Figure(figsize=(6.5, 6)); ax = fig.subplots()
    sc = ax.scatter(lon, lat, c=df["priority_score"], cmap="YlOrRd", s=38, marker="s")
    top = df["priority_rank"] <= top_k
    ax.scatter(lon[top], lat[top], facecolors="none", edgecolors="black", s=60, lw=1, label=f"top {top_k}")
    fig.colorbar(sc, ax=ax, label="Priority score (AHP weighted, 0-100)")
    ax.set(title="Cell-level environmental priority", xlabel="Longitude", ylabel="Latitude"); ax.legend(loc="lower left", fontsize=8); _plain(ax)
    fig.tight_layout(); fig.savefig(fig_dir / "15_priority_map.png", dpi=150)

    fig = Figure(figsize=(6.5, 6)); ax = fig.subplots()
    sc = ax.scatter(lon, lat, c=df["top_k_probability"], cmap="viridis", s=38, marker="s", vmin=0, vmax=1)
    fig.colorbar(sc, ax=ax, label=f"Probability of being in the top {top_k} (2,000 weight draws)")
    ax.set(title="How robust is each cell's priority?", xlabel="Longitude", ylabel="Latitude"); _plain(ax)
    fig.tight_layout(); fig.savefig(fig_dir / "16_rank_stability_map.png", dpi=150)

    fig = Figure(figsize=(6.5, 6)); ax = fig.subplots()
    ax.scatter(lon, lat, c="#dddddd", s=30, marker="s")
    planted = trees > 0
    sc = ax.scatter(lon[planted], lat[planted], s=20 + trees[planted] * 1.5, c=df.loc[planted, "expected_cooling_c"],
                    cmap="Blues_r", edgecolors="black", lw=0.5)
    fig.colorbar(sc, ax=ax, label="Expected cell cooling (deg C)")
    ax.set(title=f"Optimised planting plan ({int(trees.sum())} trees, {int(planted.sum())} sites)",
           xlabel="Longitude", ylabel="Latitude"); _plain(ax)
    fig.tight_layout(); fig.savefig(fig_dir / "17_planting_plan_map.png", dpi=150)

    fig = Figure(figsize=(6.5, 4)); ax = fig.subplots()
    x = curve["tree_budget"]
    ax.plot(x, curve["milp_objective"], "o-", label="MILP optimiser")
    ax.plot(x, curve["greedy_priority_objective"], "s--", label="Greedy: highest priority first")
    ax.plot(x, curve["random_objective_mean"], "^:", label="Random sites (mean)")
    ax.set(xlabel="Number of trees to plant", ylabel="Priority-weighted cooling benefit", title="Optimiser vs simple plans")
    ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(fig_dir / "18_tree_budget_curve.png", dpi=150)


# ======================================================================= runner
def run_decision(output_dir: Path, figures: bool = True, cfg: dict | None = None) -> dict:
    cfg = cfg or load_config()
    df, available = build_criteria(output_dir)
    used = [c for c in CRITERIA if f"{c}_score" in df]
    df = df.dropna(subset=[f"{c}_score" for c in used])

    full_M = pairwise_matrix(cfg["ahp"]["judgements"], CRITERIA)
    idx = [CRITERIA.index(c) for c in used]
    M = full_M[np.ix_(idx, idx)]
    ahp = ahp_weights(M)
    w = ahp["weights"]
    S = df[[f"{c}_score" for c in used]].to_numpy()

    df["priority_score"] = weighted_sum(S, w)
    df["priority_rank"] = _ranks(df["priority_score"].to_numpy())
    df["topsis_closeness"] = topsis(S, w)
    df["topsis_rank"] = _ranks(df["topsis_closeness"].to_numpy())
    eq = weighted_sum(S, np.full(len(used), 1 / len(used)))
    df["equal_weight_rank"] = _ranks(eq)

    sens = cfg["sensitivity"]
    k = int(sens["top_k_cells"])
    stab = rank_stability(S, w, int(sens["monte_carlo_runs"]), float(sens["dirichlet_concentration"]), k)
    df["top_k_probability"] = stab["top_k_probability"]
    df["rank_p05"], df["rank_p95"] = stab["rank_p05"], stab["rank_p95"]
    base_top = _top(df["priority_score"].to_numpy(), k)

    zone = (df.assign(w_score=df["priority_score"] * df["cell_area_m2"])
              .groupby(["zone_id", "zone_name"]).agg(w_score=("w_score", "sum"), area=("cell_area_m2", "sum"),
                                                     cells=("priority_score", "size"),
                                                     top_k_cells=("priority_rank", lambda r: int((r <= k).sum())))
              .reset_index())
    zone["mean_cell_priority"] = zone["w_score"] / zone["area"]
    zone = zone.drop(columns=["w_score", "area"]).sort_values("mean_cell_priority", ascending=False)
    zone["rank"] = range(1, len(zone) + 1)

    # ---------------- planting optimiser
    p = cfg["planting"]
    beta, beta_ci, beta_src = p["fallback_cooling_c_per_ndvi_unit"], None, "fallback value from config"
    heat_json = output_dir / "heat_summary.json"
    if heat_json.exists():
        panel = json.loads(heat_json.read_text()).get("campus_cells", {}).get("panel_fixed_effects")
        if panel:
            beta = panel["lst_change_c_per_0_1_ndvi"] * 10
            beta_ci = (panel["ci95_cell_bootstrap"][0] * 10, panel["ci95_cell_bootstrap"][1] * 10)
            beta_src = "campus panel with cell + year fixed effects (M6)"
    beta_ci = beta_ci or (beta, beta)

    cap, cap_rule = cell_capacity(df, output_dir, p)
    cpt = cooling_per_tree(df, p, beta)  # deg C per tree (cell average), negative
    area = df["cell_area_m2"].to_numpy()
    cooling_area = -cpt.to_numpy() * area  # deg C * m2 per tree (positive)
    if p.get("objective") == "cooling_only":
        benefit = cooling_area
    else:
        benefit = df["priority_score"].to_numpy() / 100 * cooling_area
    zones_arr = df["zone_id"].to_numpy()
    hot_mask = df["heat_raw"].to_numpy() >= np.nanquantile(df["heat_raw"], 0.9) if "heat_raw" in df else np.zeros(len(df), bool)

    def evaluate(trees):
        m = plan_metrics(trees, df, cpt, beta, beta_ci, p, hot_mask, benefit)
        m["respects_zone_cap"] = bool(m["max_zone_share_of_trees"] <= p["max_zone_share_of_trees"] + 1e-9)
        return m

    capv = cap.to_numpy()
    main = solve_plan(benefit, capv, zones_arr, p, p["tree_budget"])
    trees = main["trees"]
    no_cap = solve_plan(benefit, capv, zones_arr, p, p["tree_budget"], zone_cap=False)
    greedy_prio = greedy_plan(np.argsort(-df["priority_score"].to_numpy(), kind="stable"), capv, p, p["tree_budget"])
    greedy_value = greedy_plan(np.argsort(-benefit, kind="stable"), capv, p, p["tree_budget"])
    rng = np.random.default_rng(config.SEED)
    random_runs = [evaluate(greedy_plan(rng.permutation(len(df)), capv, p, p["tree_budget"]))
                   for _ in range(int(p["random_baseline_runs"]))]

    curve_rows, plan_rows, fair_rows = [], [], []
    budgets = sorted(set(int(b) for b in p["tree_budget_curve"]) | {int(p["tree_budget"])})
    for budget in budgets:
        sol = solve_plan(benefit, capv, zones_arr, p, budget)
        mt = evaluate(sol["trees"])
        for i in np.flatnonzero(sol["trees"]):
            plan_rows.append({"tree_budget": budget, "cell_id": df.index[i], "planned_trees": int(sol["trees"][i]),
                              "expected_cooling_c": float(cpt.iloc[i] * sol["trees"][i])})
        gp = evaluate(greedy_plan(np.argsort(-df["priority_score"].to_numpy(), kind="stable"), capv, p, budget))
        mt["greedy_max_zone_share"] = gp["max_zone_share_of_trees"]
        rr = [evaluate(greedy_plan(rng.permutation(len(df)), capv, p, budget))["objective_priority_weighted"] for _ in range(50)]
        fair = compare_plan(sol["trees"], df["priority_score"].to_numpy(), benefit, capv, zones_arr, budget,
                            p["min_trees_per_site"], p["max_zone_share_of_trees"], random_runs=200, seed=config.SEED)
        fair_rows.append({"tree_budget": budget, **fair})
        curve_rows.append({"tree_budget": budget, "milp_status": sol["status"], "trees": mt["trees"], "sites": mt["sites"],
                           "requested_trees": budget, "allocated_trees": mt["trees"], "milp_mip_gap": sol.get("mip_gap"),
                           "milp_feasible": fair["milp"]["feasible"],
                           "greedy_priority_constrained_objective": fair["greedy_priority_constrained"]["objective"],
                           "greedy_benefit_constrained_objective": fair["greedy_benefit_constrained"]["objective"],
                           "random_constrained_objective_mean": fair["random_constrained"]["objective_mean"],
                           "milp_objective": mt["objective_priority_weighted"], "campus_mean_cooling_c": mt["campus_mean_cooling_c"],
                           "hottest_decile_mean_cooling_c": mt["hottest_decile_mean_cooling_c"],
                           "mean_cooling_in_planted_cells_c": mt["mean_cooling_in_planted_cells_c"],
                           "campus_mean_cooling_ci95_low_c": mt["campus_mean_cooling_ci95_c"][0],
                           "campus_mean_cooling_ci95_high_c": mt["campus_mean_cooling_ci95_c"][1],
                           "greedy_priority_objective": gp["objective_priority_weighted"],
                           "greedy_priority_campus_cooling_c": gp["campus_mean_cooling_c"],
                           # The greedy baseline has no zone cap; record how far it exceeds it at this budget.
                           "greedy_priority_max_zone_share": mt["greedy_max_zone_share"],
                           "milp_max_zone_share": mt["max_zone_share_of_trees"],
                           "random_objective_mean": float(np.mean(rr))})
    curve = pd.DataFrame(curve_rows)

    df["capacity_trees"] = capv
    df["planned_trees"] = trees
    df["expected_ndvi_gain"] = (p["canopy_m2_per_tree"] * (p["canopy_ndvi"] - df["ndvi_mean_2018_2025"]).clip(lower=0)
                                / df["cell_area_m2"]) * trees
    df["expected_cooling_c"] = cpt * trees
    plan = df[df["planned_trees"] > 0].sort_values("priority_rank")

    plan_out = plan.reset_index()[["cell_id", "zone_id", "zone_name", "centroid_latitude", "centroid_longitude",
                                   "priority_score", "priority_rank", "top_k_probability", "capacity_trees",
                                   "planned_trees", "expected_ndvi_gain", "expected_cooling_c"]]

    main_metrics = evaluate(trees)
    gp_metrics, gv_metrics = evaluate(greedy_prio), evaluate(greedy_value)
    rand_obj = np.array([r["objective_priority_weighted"] for r in random_runs])
    summary = {
        "status": "done",
        "cells_scored": int(len(df)),
        "criteria_used": {c: available[c] for c in used},
        "ahp": {
            "source": cfg["ahp"]["source"],
            # Saved with the result so the API never pairs these weights with later, unrun edits of the config.
            "judgements": dict(cfg["ahp"]["judgements"]),
            "weights": {c: float(v) for c, v in zip(used, w)},
            "lambda_max": ahp["lambda_max"], "consistency_ratio": ahp["consistency_ratio"],
            "consistent_cr_below_0_10": ahp["consistent"],
        },
        "robustness": {
            "top_k": k,
            "monte_carlo_runs": int(sens["monte_carlo_runs"]),
            "median_spearman_vs_base": stab["median_spearman_vs_base"],
            "mean_top_k_jaccard_vs_base": stab["mean_top_k_jaccard_vs_base"],
            "cells_in_top_k_in_at_least_80pct_of_runs": int((df["top_k_probability"] >= 0.8).sum()),
            "topsis_spearman_vs_ahp": float(stats.spearmanr(df["priority_score"], df["topsis_closeness"]).statistic),
            "topsis_top_k_jaccard": _jaccard(base_top, _top(df["topsis_closeness"].to_numpy(), k)),
            "equal_weights_spearman_vs_ahp": float(stats.spearmanr(df["priority_score"], eq).statistic),
            "equal_weights_top_k_jaccard": _jaccard(base_top, _top(eq, k)),
        },
        "zones": zone.round(3).to_dict(orient="records"),
        "planting": {
            "tree_budget": p["tree_budget"],
            "assumptions": {key: p[key] for key in ("min_trees_per_site", "max_zone_share_of_trees",
                                                    "canopy_m2_per_tree", "canopy_ndvi")},
            "capacity_rule": cap_rule,
            "cells_with_capacity_for_a_site": int((capv >= p["min_trees_per_site"]).sum()),
            "cooling_coefficient_c_per_ndvi_unit": beta,
            "cooling_coefficient_ci95": list(beta_ci),
            "cooling_coefficient_source": beta_src,
            "solver": "scipy.optimize.milp (HiGHS)", "solver_status": main["status"], "solver_mip_gap": main.get("mip_gap"),
            "requested_trees": int(p["tree_budget"]),
            "feasibility_check": validate_plan(trees, capv, zones_arr, int(p["tree_budget"]), p["min_trees_per_site"],
                                               p["max_zone_share_of_trees"]),
            # Baselines that obey every optimiser constraint (zone cap, capacity, minimum site): the fair comparison.
            "fair_comparison_by_budget": fair_rows,
            "optimised_plan": main_metrics,
            "optimised_without_zone_cap": evaluate(no_cap["trees"]),
            "price_of_zone_fairness_pct": float((1 - main_metrics["objective_priority_weighted"]
                                                 / evaluate(no_cap["trees"])["objective_priority_weighted"]) * 100)
                if no_cap["trees"].sum() else None,
            # Historical reference only: these baselines ignore the zone cap, so their plans are not feasible.
            "greedy_highest_priority_first": gp_metrics,
            "greedy_best_benefit_per_tree_first": gv_metrics,
            "random_sites_mean": {"objective_priority_weighted": float(rand_obj.mean()),
                                  "objective_p95": float(np.percentile(rand_obj, 95))},
            "milp_gain_over_greedy_priority_pct": float((main_metrics["objective_priority_weighted"] / gp_metrics["objective_priority_weighted"] - 1) * 100)
                if gp_metrics["objective_priority_weighted"] else None,
            "milp_gain_over_random_pct": float((main_metrics["objective_priority_weighted"] / rand_obj.mean() - 1) * 100) if rand_obj.mean() else None,
            "trees_by_zone": df.groupby("zone_id")["planned_trees"].sum().astype(int).to_dict(),
            "caveat": ("Cooling uses the within-cell association between NDVI and summer surface temperature "
                       "(not a controlled experiment), canopy size is an assumption, and benefits "
                       "assume trees reach the stated canopy (about 5+ years)."),
        },
    }

    out_cols = ["zone_id", "zone_name", "centroid_latitude", "centroid_longitude", "cell_area_m2"] + \
        [f"{c}_raw" for c in used] + [f"{c}_score" for c in used] + \
        ["confirmed_decline_flag", "priority_score", "priority_rank", "topsis_closeness", "topsis_rank", "equal_weight_rank",
         "top_k_probability", "rank_p05", "rank_p95", "capacity_trees", "planned_trees", "expected_ndvi_gain", "expected_cooling_c"]
    df[out_cols].round(5).reset_index().to_csv(output_dir / "cell_priority.csv", index=False)
    plan_out.round(5).to_csv(output_dir / "planting_plan.csv", index=False)
    curve.round(5).to_csv(output_dir / "planting_budget_curve.csv", index=False)
    pd.DataFrame(plan_rows, columns=["tree_budget", "cell_id", "planned_trees", "expected_cooling_c"]).round(5).to_csv(
        output_dir / "planting_plans_by_budget.csv", index=False)
    if figures:
        try:
            _figures(output_dir / "figures", df, curve, trees, k)
        except Exception as exc:  # figures never break a run
            summary["figures_error"] = str(exc)
    from .pipeline import _write_json

    _write_json(output_dir / "decision_summary.json", summary)
    return summary
