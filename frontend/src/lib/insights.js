/**
 * Deterministic insights from the decision engine and the loaded datasets. Every item lists the
 * exact source fields it was derived from; no causes are inferred.
 */
import { extreme, inlineLabel, zoneLabel } from "./analysis";
import { DEFAULT_TOP_K } from "./constants";
import { formatNumber, formatPercent, toNumber } from "./numbers";
import { scoredCells, topCriteria, zoneContributions } from "./priority";

const ENGINE_SOURCE = "Decision engine (cell_priority.csv, AHP weights)";

export function buildInsights(ranking = [], cellFeatures = []) {
  const zones = (ranking || []).filter((zone) => toNumber(zone?.mean_priority) !== null);
  const allCells = (cellFeatures || []).map((feature) => feature?.properties || feature).filter(Boolean);
  const cells = scoredCells(allCells);
  const insights = [];

  const top = zones[0];
  if (top) {
    const drivers = topCriteria(zoneContributions(top), 2);
    insights.push({
      id: "highest-priority",
      title: "Highest zone priority",
      value: formatNumber(top.mean_priority, 2),
      unit: "/ 100",
      zoneId: top.zone_id,
      location: zoneLabel(top),
      tone: "urgent",
      detail: `Area-weighted mean of ${top.cells} cell priorities; ${top.top_k_cells} of its cells are in the campus top ${DEFAULT_TOP_K}. Largest weighted criteria: ${drivers.map((driver) => `${inlineLabel(driver.label)} (${formatNumber(driver.points, 2)} pts)`).join(" and ")}.`,
      evidence: [`mean_priority = ${formatNumber(top.mean_priority, 2)}`, `rank = ${top.rank}`, ENGINE_SOURCE],
    });
  }

  const best = [...cells].sort((a, b) => (toNumber(a.priority_rank) ?? Infinity) - (toNumber(b.priority_rank) ?? Infinity))[0];
  if (best) {
    insights.push({
      id: "top-cell",
      title: "Highest-priority cell",
      value: formatNumber(best.priority_score, 1),
      unit: "/ 100",
      zoneId: best.zone_id,
      cellId: best.cell_id,
      location: `${best.cell_id} · ${best.zone_name || best.zone_id}`,
      tone: "high",
      detail: `Rank 1 of ${cells.length} scored cells. It stays in the top ${DEFAULT_TOP_K} in ${formatPercent((toNumber(best.top_k_probability) ?? 0) * 100, 0)} of 2,000 random weight draws.`,
      evidence: ["priority_rank = 1", "top_k_probability", ENGINE_SOURCE],
    });
  }

  const robust = cells.filter((cell) => (toNumber(cell.top_k_probability) ?? 0) >= 0.8);
  if (cells.length) {
    const byZone = robust.reduce((acc, cell) => ({ ...acc, [cell.zone_name || cell.zone_id]: (acc[cell.zone_name || cell.zone_id] || 0) + 1 }), {});
    const lead = Object.entries(byZone).sort((a, b) => b[1] - a[1])[0];
    insights.push({
      id: "robust-cells",
      title: "Robust top cells",
      value: String(robust.length),
      unit: `of ${DEFAULT_TOP_K}`,
      zoneId: robust[0]?.zone_id ?? null,
      location: lead ? `Most in ${lead[0]} (${lead[1]})` : "None",
      tone: "low",
      detail: `Cells that stay in the top ${DEFAULT_TOP_K} in at least 80% of 2,000 random AHP weight draws: a safe shortlist whatever the exact weights.`,
      evidence: ["top_k_probability ≥ 0.8", "Monte Carlo weight test"],
    });
  }

  const declining = cells.filter((cell) => cell.confirmed_decline_flag === true || cell.confirmed_decline_flag === "true");
  if (cells.length) {
    const byZone = declining.reduce((acc, cell) => ({ ...acc, [cell.zone_id]: (acc[cell.zone_id] || 0) + 1 }), {});
    const leadId = Object.entries(byZone).sort((a, b) => b[1] - a[1])[0]?.[0];
    const leadZone = zones.find((zone) => String(zone.zone_id) === String(leadId));
    insights.push({
      id: "confirmed-decline",
      title: "Confirmed vegetation decline",
      value: String(declining.length),
      unit: `of ${cells.length} cells`,
      zoneId: leadId ?? null,
      location: leadZone ? `Most in ${zoneLabel(leadZone)} (${byZone[leadId]})` : "No confirmed decline",
      tone: "high",
      detail: "Decline counts only where the monthly seasonal-Kendall test is significant and the annual Sen slope is also negative. The count leans on the campus-wide low of 2024: with 2019–2023 alone far fewer cells decline (Models & Validation · Trends). The test does not identify a cause.",
      evidence: ["confirmed_decline_flag", "cell_monthly_trends.csv", "cell_trends.csv"],
    });
  }

  const hottest = extreme(cells, "lst_mean", "max");
  if (hottest) {
    insights.push({
      id: "hottest-cell",
      title: "Hottest cell in summer",
      value: formatNumber(hottest.value, 1),
      unit: "°C",
      zoneId: hottest.record.zone_id,
      cellId: hottest.record.cell_id,
      location: `${hottest.record.cell_id} · ${hottest.record.zone_name || hottest.record.zone_id}`,
      tone: "moderate",
      detail: "Mean April–June land surface temperature 2014–2025 (Landsat). Surface temperature, not air temperature; 100 m thermal data smoothed to 50 m.",
      evidence: ["lst_mean", "cells_heat.csv"],
    });
  }

  const lowestGreen = extreme(zones, "green_cover_percent", "min");
  if (lowestGreen) {
    insights.push({
      id: "lowest-green",
      title: "Lowest green cover",
      value: formatPercent(lowestGreen.value),
      zoneId: lowestGreen.record.zone_id,
      location: zoneLabel(lowestGreen.record),
      tone: "moderate",
      detail: `Smallest mapped green-cover share among the ${zones.length} zones (campus-calibrated NDVI threshold). Descriptive context; the priority uses the vegetation-deficit criterion.`,
      evidence: ["green_cover_percent", "thapar_zone_ndvi_green_cover.csv"],
    });
  }

  const plantableCells = allCells.filter((cell) => (toNumber(cell.potential_plantable_percent) ?? 0) > 0);
  if (allCells.length) {
    const bestPlantable = extreme(plantableCells, "potential_plantable_percent", "max");
    const zonesWithPotential = [...new Set(plantableCells.map((cell) => cell.zone_name || cell.zone_id))];
    insights.push({
      id: "plantable-potential",
      title: "Mapped plantable potential",
      value: String(plantableCells.length),
      unit: `of ${allCells.length} cells`,
      zoneId: bestPlantable?.record?.zone_id ?? null,
      cellId: bestPlantable?.record?.cell_id ?? null,
      location: zonesWithPotential.length ? zonesWithPotential.join(", ") : "No cells with mapped potential",
      tone: "low",
      detail: bestPlantable
        ? `Highest share: ${bestPlantable.record.cell_id} (${formatPercent(bestPlantable.value)}). Dynamic World labels most campus cells as entirely built, so this count is small; the project's own land-cover classifier finds much more open ground (Models & Validation · Land cover). Both are screening indicators, not validated planting sites: field review is required.`
        : "No 50 m cell has a mapped potential-plantable share above zero.",
      evidence: ["potential_plantable_percent > 0", "thapar_50m_master_current_2025.csv"],
    });
  }

  return insights;
}
