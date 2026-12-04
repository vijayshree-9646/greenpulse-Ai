/**
 * Pure helpers for the planting comparison. The API validates every plan independently
 * (capacity, minimum site, zone cap, budget); these functions only label its results.
 */

const finite = (value) => (typeof value === "number" && Number.isFinite(value) ? value : null);

export const BASELINE_LABELS = {
  greedy_priority_constrained: "Greedy by priority (same constraints)",
  greedy_benefit_constrained: "Greedy by benefit per tree (same constraints)",
  random_constrained: "Random sites (same constraints, mean of 200)",
  greedy_priority_unconstrained_reference: "Historical greedy, no zone cap (reference only)",
};

/** "+8.9%" / "0.0% (same plan)" / "—". */
export function gainText(pct, digits = 1) {
  const value = finite(pct);
  if (value === null) return "—";
  if (Math.abs(value) < 0.05) return "0.0% (same score)";
  return `${value > 0 ? "+" : "−"}${Math.abs(value).toFixed(digits)}%`;
}

/** One summary sentence for the selected budget's fair comparison. */
export function fairVerdict(fair) {
  if (!fair) return null;
  const priority = finite(fair.milp_gain_over_greedy_priority_constrained_pct);
  const benefit = finite(fair.milp_gain_over_greedy_benefit_constrained_pct);
  const random = finite(fair.milp_gain_over_random_constrained_pct);
  const ties = benefit !== null && Math.abs(benefit) < 0.05;
  return {
    tone: fair.milp_not_below_any_feasible_heuristic ? "positive" : "negative",
    label: fair.milp_not_below_any_feasible_heuristic ? "Never below a feasible baseline" : "Below a feasible baseline",
    text:
      `Against baselines that obey the same constraints, the optimiser scores ${gainText(priority)} versus greedy by priority, ` +
      `${ties ? "the same as greedy by benefit per tree (both find this plan)" : `${gainText(benefit)} versus greedy by benefit per tree`}` +
      `${random !== null ? ` and ${gainText(random, 0)} versus random sites` : ""}.`,
  };
}

/** Rows for the across-budget table: requested, allocated and objective for every method. */
export function fairRows(budgets) {
  return (budgets || []).map((row) => ({
    trees: row.requested_trees,
    milp: row.milp || {},
    priority: row.greedy_priority_constrained || {},
    benefit: row.greedy_benefit_constrained || {},
    random: row.random_constrained || {},
    legacy: row.greedy_priority_unconstrained_reference || {},
    gainPriority: finite(row.milp_gain_over_greedy_priority_constrained_pct),
    gainBenefit: finite(row.milp_gain_over_greedy_benefit_constrained_pct),
    gainRandom: finite(row.milp_gain_over_random_constrained_pct),
    notBelow: Boolean(row.milp_not_below_any_feasible_heuristic),
    solverStatus: row.solver_status || null,
    reproduced: row.objective_reproduced !== false,
  }));
}
