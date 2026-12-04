/** Zone comparison rows and a deterministic, numbers-only interpretation on the four criteria. */
import { inlineLabel, zoneLabel } from "./analysis";
import { CRITERIA, DEFAULT_TOP_K } from "./constants";
import { formatNumber, toNumber } from "./numbers";
import { zoneContributions } from "./priority";

export const MAX_COMPARE = 3;

/** Rows of the comparison table. `value` reads a flattened zone row (see flattenZone). */
export const COMPARISON_METRICS = [
  { key: "mean_priority", label: "Zone priority (mean of cells)", digits: 2, unit: "", value: (zone) => zone.mean_priority },
  { key: "rank", label: "Rank", digits: 0, unit: "", isRank: true, value: (zone) => zone.rank },
  { key: "top_k_cells", label: `Cells in the top ${DEFAULT_TOP_K}`, digits: 0, unit: "", value: (zone) => zone.top_k_cells },
  ...CRITERIA.map((criterion) => ({
    key: criterion.scoreField,
    label: `${criterion.label} score`,
    digits: 1,
    unit: "",
    criterion: criterion.key,
    value: (zone) => zone.criteria?.[criterion.key],
  })),
  { key: "cells", label: "Scored 50 m cells", digits: 0, unit: "", value: (zone) => zone.cells },
  { key: "confirmed_decline_cells", label: "Cells with confirmed decline", digits: 0, unit: "", value: (zone) => zone.confirmed_decline_cells },
  { key: "planned_trees_default_plan", label: "Trees in the default plan", digits: 0, unit: "", value: (zone) => zone.planned_trees_default_plan },
  { key: "green_cover_percent", label: "Green cover (Sentinel-2 NDVI)", digits: 1, unit: "%", value: (zone) => zone.green_cover_percent },
  { key: "tree_percent", label: "Tree cover (Dynamic World)", digits: 1, unit: "%", value: (zone) => zone.tree_percent },
  { key: "built_up_percent", label: "Built-up (Dynamic World label)", digits: 1, unit: "%", value: (zone) => zone.built_up_percent },
  { key: "mean_ndvi", label: "Mean NDVI (current)", digits: 3, unit: "", value: (zone) => zone.mean_ndvi },
  { key: "ndvi_change", label: "NDVI change", digits: 3, unit: "", signed: true, value: (zone) => zone.ndvi_change },
  { key: "area_hectares", label: "Scored area", digits: 1, unit: " ha", value: (zone) => zone.area_hectares },
];

export function metricValue(metric, zone) {
  return toNumber(metric.value(zone || {}));
}

/** Toggle a zone in an ordered selection, keeping survivors in place (stable colour slots). */
export function toggleZone(selection, zoneId, max = MAX_COMPARE) {
  const id = String(zoneId);
  if (selection.includes(id)) return selection.filter((item) => item !== id);
  if (selection.length >= max) return selection;
  return [...selection, id];
}

export function metricSpread(zones, metric) {
  const values = zones.map((zone) => metricValue(metric, zone)).filter((value) => value !== null);
  if (values.length < 2) return null;
  return Math.max(...values) - Math.min(...values);
}

/** Pairwise explanation of adjacent zones (by zone priority), in weighted criterion points. */
export function interpretComparison(zones) {
  const valid = zones.filter((zone) => toNumber(zone?.mean_priority) !== null);
  const sentences = [];
  if (valid.length < 2) return sentences;

  const ordered = [...valid].sort((a, b) => b.mean_priority - a.mean_priority);
  for (let index = 0; index < ordered.length - 1; index += 1) {
    const higher = ordered[index];
    const lower = ordered[index + 1];
    const gap = higher.mean_priority - lower.mean_priority;
    if (Math.abs(gap) < 0.005) {
      sentences.push(`${zoneLabel(higher)} and ${zoneLabel(lower)} have the same zone priority (${formatNumber(higher.mean_priority, 2)}).`);
      continue;
    }
    const lowerPoints = new Map(zoneContributions(lower).map((item) => [item.key, item.points ?? 0]));
    const deltas = zoneContributions(higher).map((item) => ({
      label: inlineLabel(item.label),
      delta: (item.points ?? 0) - (lowerPoints.get(item.key) ?? 0),
    }));
    const pushes = deltas.filter((item) => item.delta > 0.005).sort((a, b) => b.delta - a.delta);
    const offsets = deltas.filter((item) => item.delta < -0.005).sort((a, b) => a.delta - b.delta);
    let sentence = `${zoneLabel(higher)} is ${formatNumber(gap, 2)} points above ${zoneLabel(lower)}`;
    if (pushes.length) {
      sentence += `, mainly from ${pushes.slice(0, 2).map((item) => `${item.label} (+${formatNumber(item.delta, 2)})`).join(" and ")}`;
    }
    if (offsets.length) {
      sentence += `; partly offset by ${offsets.slice(0, 2).map((item) => `${item.label} (${formatNumber(item.delta, 2)})`).join(" and ")}`;
    }
    sentences.push(`${sentence}.`);
  }
  const most = [...valid].sort((a, b) => (b.top_k_cells ?? 0) - (a.top_k_cells ?? 0))[0];
  if (most && toNumber(most.top_k_cells) !== null) {
    sentences.push(`${zoneLabel(most)} holds the most cells in the campus top ${DEFAULT_TOP_K} (${most.top_k_cells}). A zone mean can hide a few very high-priority cells, so check both.`);
  }
  return sentences;
}
