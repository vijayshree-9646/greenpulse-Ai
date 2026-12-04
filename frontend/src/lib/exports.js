import { lowHighText } from "./air";
import { CRITERIA, DEFAULT_TOP_K, engineWeights } from "./constants";
import { dateStamp, downloadText, EXPORT_DISCLAIMER, safeFilename, toCsv } from "./csv";
import { formatNumber } from "./numbers";
import { scoredCells } from "./priority";

function methodRows(engine) {
  const method = engine?.method || {};
  const weights = engineWeights(engine);
  return [
    ["Method", method.name || "AHP-weighted cell priority (decision engine)"],
    ["Formula", method.formula || "Priority = sum of AHP weight x criterion score (0-100)"],
    ["AHP weights", weights ? CRITERIA.map((criterion) => `${criterion.key}=${formatNumber(weights[criterion.key], 4)}`).join("; ") : "unavailable"],
    ["Consistency ratio", formatNumber(method.ahp?.consistency_ratio, 4)],
    ["Model run (UTC)", method.run_at_utc || "unknown"],
  ];
}

const criterionColumns = (suffix) => CRITERIA.map((criterion) => ({ key: `${criterion.key}${suffix}`, label: `${criterion.key}${suffix}` }));

/** Zone ranking: area-weighted mean cell priority per zone, with criterion scores and weighted points. */
export function zoneRankingCsv({ ranking, engine }) {
  const rows = (ranking || []).map((zone) => ({
    ...zone,
    ...Object.fromEntries(CRITERIA.map((criterion) => [`${criterion.key}_score`, zone.criteria?.[criterion.key] ?? null])),
    ...Object.fromEntries((zone.contributions || []).map((item) => [`${item.key}_points`, item.points])),
  }));
  return toCsv({
    metadata: [
      ["GreenPulse AI", "Zone priority ranking (decision engine)"],
      ...methodRows(engine),
      ["Zone rule", engine?.method?.zone_rule || "Zone priority = area-weighted mean of its cell priorities"],
      ["Units", "scores and priority 0-100; points = weight x score; areas in hectares"],
      ["Exported", new Date().toISOString()],
      ["Note", EXPORT_DISCLAIMER],
    ],
    columns: [
      { key: "rank", label: "rank" },
      { key: "zone_id", label: "zone_id" },
      { key: "zone_name", label: "zone_name" },
      { key: "mean_priority", label: "zone_priority" },
      ...criterionColumns("_score"),
      ...criterionColumns("_points"),
      { key: "cells", label: "scored_cells" },
      { key: "top_k_cells", label: `cells_in_top_${DEFAULT_TOP_K}` },
      { key: "best_cell_rank", label: "best_cell_rank" },
      { key: "confirmed_decline_cells", label: "confirmed_decline_cells" },
      { key: "planned_trees_default_plan", label: "trees_in_default_plan" },
      { key: "area_hectares", label: "scored_area_ha" },
      { key: "green_cover_percent", label: "green_cover_percent" },
      { key: "tree_percent", label: "tree_percent" },
      { key: "ndvi_change", label: "ndvi_change" },
    ],
    rows,
  });
}

/** Every scored 50 m cell with its criterion scores, priority, rank and robustness. */
export function cellPriorityCsv({ cells, engine }) {
  const rows = scoredCells(cells).sort((a, b) => a.priority_rank - b.priority_rank);
  return toCsv({
    metadata: [
      ["GreenPulse AI", "Cell priority (decision engine)"],
      ...methodRows(engine),
      ["Robustness", `top_k_probability = share of 2,000 random weight draws in which the cell stays in the top ${DEFAULT_TOP_K}`],
      ["Exported", new Date().toISOString()],
      ["Note", EXPORT_DISCLAIMER],
    ],
    columns: [
      { key: "priority_rank", label: "priority_rank" },
      { key: "cell_id", label: "cell_id" },
      { key: "zone_id", label: "zone_id" },
      { key: "priority_score", label: "priority_score" },
      ...CRITERIA.map((criterion) => ({ key: criterion.scoreField, label: criterion.scoreField })),
      ...CRITERIA.map((criterion) => ({ key: criterion.rawField, label: criterion.rawField })),
      { key: "confirmed_decline_flag", label: "confirmed_decline" },
      { key: "top_k_probability", label: `top${DEFAULT_TOP_K}_probability` },
      { key: "topsis_rank", label: "topsis_rank" },
      { key: "planned_trees", label: "trees_in_default_plan" },
      { key: "centroid_latitude", label: "latitude" },
      { key: "centroid_longitude", label: "longitude" },
    ],
    rows,
  });
}

/** One precomputed planting plan (sites and trees). */
/** B3 as the page shows it: the same central value (1 decimal) and range, or why it is unavailable. */
export function planAirBenefitText(plan) {
  const air = plan?.air_benefit;
  if (air?.status !== "done") return `unavailable${air?.note || air?.reason ? `: ${air.note || air.reason}` : ""}`;
  return `${formatNumber(air.removal_kg_per_year?.central, 1)} kg/yr central (range ${lowHighText(air.removal_kg_per_year, 1)}); conditional dry-deposition estimate, not a change in ambient PM2.5`;
}

export function planCsv(plan) {
  const assumptions = plan?.assumptions || {};
  const air = plan?.air_benefit || {};
  return toCsv({
    metadata: [
      ["GreenPulse AI", "Optimised planting plan (decision support)"],
      ["Trees", plan?.tree_budget ?? ""],
      ["Allocated trees", plan?.allocated_trees !== undefined ? `${plan.allocated_trees} of ${plan.requested_trees ?? plan.tree_budget} requested` : ""],
      ["PM2.5 deposited (B3)", planAirBenefitText(plan)],
      ["Run", [air.decision_run_id && `decision ${air.decision_run_id}`, air.air_run_id && `air quality ${air.air_run_id}`].filter(Boolean).join("; ") || "N/A"],
      ["Method", `Mixed-integer linear programme maximising priority-weighted cooling; >=${assumptions.min_trees_per_site ?? 10} trees per site; <=${Math.round((assumptions.max_zone_share_of_trees ?? 0.4) * 100)}% of trees per zone`],
      ["Space rule", plan?.capacity_rule || ""],
      ["Caveat", plan?.caveat || "Cooling is an association from satellite data, not a controlled experiment."],
      ["Note", "Decision support for ground review, not verified planting sites"],
      ["Exported", new Date().toISOString()],
      ["Disclaimer", EXPORT_DISCLAIMER],
    ],
    columns: [
      { key: "priority_rank", label: "priority_rank" },
      { key: "cell_id", label: "cell_id" },
      { key: "zone_id", label: "zone_id" },
      { key: "planned_trees", label: "planned_trees" },
      { key: "expected_cooling_c", label: "expected_cooling_c" },
      { key: "priority_score", label: "priority_score" },
      { key: "top_k_probability", label: `top${DEFAULT_TOP_K}_probability` },
    ],
    rows: plan?.sites || [],
  });
}

export function analysisSnapshot({ summary, ranking, engine, environment, datasets, spatial, landsatMeta, notes }) {
  const { records, ...environmentSummary } = environment || {};
  return {
    application: "GreenPulse AI",
    exported_at: new Date().toISOString(),
    disclaimer: EXPORT_DISCLAIMER,
    study_area: { name: "Thapar Institute of Engineering and Technology campus", latitude: 30.356, longitude: 76.367 },
    campus_summary: summary,
    method: engine?.method ?? null,
    zone_ranking: ranking,
    top_cells: engine?.top_cells ?? [],
    default_planting_plan: engine?.plan ?? null,
    modelled_air_quality: { ...environmentSummary, note: "Regional context only; does not affect priority.", hourly_record_count: records?.length ?? 0, hourly_records: records ?? [] },
    datasets: { ...datasets, landsat_context: landsatMeta, spatial_grid: spatial },
    notes,
  };
}

export function downloadZoneRankingCsv(context) {
  downloadText(safeFilename(`greenpulse-zone-priority-${dateStamp()}`), zoneRankingCsv(context));
}

export function downloadCellPriorityCsv(context) {
  downloadText(safeFilename(`greenpulse-cell-priority-${dateStamp()}`), cellPriorityCsv(context));
}

export function downloadPlanCsv(plan) {
  if (!plan) return;
  downloadText(safeFilename(`greenpulse-planting-plan-${plan.tree_budget}-trees-${dateStamp()}`), planCsv(plan));
}

export function downloadSnapshot(context) {
  downloadText(safeFilename(`greenpulse-analysis-snapshot-${dateStamp()}`, "json"), `${JSON.stringify(analysisSnapshot(context), null, 2)}\n`, "application/json");
}
