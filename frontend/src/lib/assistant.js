/**
 * Guided Insights: a rule-based assistant. Answers are assembled only from the loaded
 * decision-engine results, datasets and the documented methodology. It is not a language model.
 */
import { extreme, inlineLabel, zoneLabel } from "./analysis";
import { AIR_QUALITY_LABEL, CRITERIA, DEFAULT_TOP_K, engineWeights } from "./constants";
import { describeAirQuality } from "./freshness";
import { formatNumber, formatPercent, toNumber } from "./numbers";
import { scoredCells, topCriteria, zoneContributions } from "./priority";

export const QUESTIONS = [
  { id: "top-zone", text: "Which zone needs the most attention?" },
  { id: "why-top", text: "Why does this zone rank first?" },
  { id: "top-cells", text: "Which 50 m cells should be greened first?" },
  { id: "decline", text: "Where is vegetation decline statistically confirmed?" },
  { id: "lowest-tree", text: "Which zone has the lowest tree cover?" },
  { id: "plantable", text: "Where is plantable potential mapped?" },
  { id: "method", text: "How is the priority calculated?" },
  { id: "robustness", text: "How robust is the ranking to the weights?" },
  { id: "air", text: "Does air quality affect the priority?" },
  { id: "sensors", text: "Are the air-quality readings from campus sensors?" },
  { id: "limitations", text: "What are the limitations of the current analysis?" },
  // Out of scope on purpose: answered with an explicit refusal, never with invented numbers.
  { id: "species", text: "Which tree species should be planted, and where?" },
  { id: "forecast", text: "What will the air quality be tomorrow?" },
];

const UNAVAILABLE = {
  status: "unavailable",
  summary: "This information is not available in the currently loaded data.",
  points: [],
  evidence: [],
};

function unavailable(title, reason) {
  return { ...UNAVAILABLE, title, points: reason ? [reason] : [] };
}

const ENGINE_MISSING = "The decision-engine results have not loaded.";

export function answerQuestion(id, context = {}) {
  const { ranking = [], engine = null, environment = null, cells = [] } = context;
  const zones = (ranking || []).filter((zone) => toNumber(zone?.mean_priority) !== null);
  const scored = scoredCells(cells);
  const weights = engineWeights(engine);
  const question = QUESTIONS.find((item) => item.id === id);
  const title = question?.text || "Unknown question";

  switch (id) {
    case "top-zone": {
      const top = zones[0];
      if (!top) return unavailable(title, ENGINE_MISSING);
      return {
        status: "answered",
        title,
        zoneId: top.zone_id,
        summary: `${zoneLabel(top)} has the highest zone priority: ${formatNumber(top.mean_priority, 2)} (area-weighted mean of its ${top.cells} cells), with ${top.top_k_cells} cells in the campus top ${DEFAULT_TOP_K}.`,
        points: zones.map((zone) => `#${zone.rank} ${zoneLabel(zone)} — ${formatNumber(zone.mean_priority, 2)} · ${zone.top_k_cells} top-${DEFAULT_TOP_K} cells`),
        evidence: [{ label: "Source", value: "Decision engine: AHP-weighted cell priority, averaged per zone" }],
      };
    }
    case "why-top": {
      const [top, second] = zones;
      if (!top) return unavailable(title, ENGINE_MISSING);
      const parts = zoneContributions(top);
      const points = parts.map((item) => `${item.label}: score ${formatNumber(item.score, 1)} × weight ${formatNumber((item.weight ?? 0) * 100, 1)}% = ${formatNumber(item.points, 2)} points`);
      let summary = `${zoneLabel(top)} averages ${formatNumber(top.mean_priority, 2)} points. Its largest weighted criteria are ${topCriteria(parts, 2).map((item) => inlineLabel(item.label)).join(" and ")}.`;
      if (second) {
        const secondPoints = new Map(zoneContributions(second).map((item) => [item.key, item.points ?? 0]));
        const gaps = parts.map((item) => ({ label: inlineLabel(item.label), delta: (item.points ?? 0) - (secondPoints.get(item.key) ?? 0) })).sort((a, b) => b.delta - a.delta);
        summary += ` It leads ${zoneLabel(second)} by ${formatNumber(top.mean_priority - second.mean_priority, 2)} points, mostly through ${gaps[0].label} (+${formatNumber(gaps[0].delta, 2)}).`;
      }
      return {
        status: "answered",
        title,
        zoneId: top.zone_id,
        summary,
        points,
        evidence: [
          { label: "Zone rule", value: "Zone priority = area-weighted mean of the priorities of its 50 m cells" },
          { label: "Air quality", value: "Modelled PM2.5/PM10 is regional context and does not affect priority." },
        ],
      };
    }
    case "top-cells": {
      if (!scored.length) return unavailable(title, "The 50 m cell results have not loaded.");
      const top = [...scored].sort((a, b) => a.priority_rank - b.priority_rank).slice(0, 5);
      const robust = scored.filter((cell) => (toNumber(cell.top_k_probability) ?? 0) >= 0.8).length;
      return {
        status: "answered",
        title,
        zoneId: top[0].zone_id,
        summary: `The highest-priority cell is ${top[0].cell_id} in ${top[0].zone_name || top[0].zone_id} (${formatNumber(top[0].priority_score, 1)} / 100). ${robust} cells stay in the top ${DEFAULT_TOP_K} in at least 80% of random weight draws.`,
        points: top.map((cell) => `#${cell.priority_rank} ${cell.cell_id} (${cell.zone_id}) — ${formatNumber(cell.priority_score, 1)}, robustness ${formatNumber(cell.top_k_probability, 2)}`),
        evidence: [
          { label: "Source", value: `${scored.length} scored 50 m cells (fragments under 1,000 m² are not scored)` },
          { label: "Important", value: "A high-priority cell is where greening would help most; it still needs ground review before planting." },
        ],
      };
    }
    case "decline": {
      if (!scored.length) return unavailable(title, "The 50 m cell results have not loaded.");
      const declining = scored.filter((cell) => cell.confirmed_decline_flag === true || cell.confirmed_decline_flag === "true");
      const byZone = declining.reduce((acc, cell) => ({ ...acc, [cell.zone_name || cell.zone_id]: (acc[cell.zone_name || cell.zone_id] || 0) + 1 }), {});
      return {
        status: "answered",
        title,
        summary: `${declining.length} of ${scored.length} scored cells show a statistically confirmed NDVI decline.`,
        points: Object.entries(byZone).sort((a, b) => b[1] - a[1]).map(([zone, count]) => `${zone}: ${count} cell${count === 1 ? "" : "s"}`),
        evidence: [
          { label: "Rule", value: "Monthly seasonal-Kendall test significant and the annual Sen slope also negative" },
          { label: "Interpretation limit", value: "A trend test confirms that NDVI fell; it does not identify the cause." },
        ],
      };
    }
    case "lowest-tree": {
      const result = extreme(zones, "tree_percent", "min");
      if (!result) return unavailable(title, "Zone tree-cover values are not available.");
      return {
        status: "answered",
        title,
        zoneId: result.record.zone_id,
        summary: `${zoneLabel(result.record)} has the lowest tree cover: ${formatPercent(result.value)}.`,
        points: [...zones].sort((a, b) => (toNumber(a.tree_percent) ?? Infinity) - (toNumber(b.tree_percent) ?? Infinity)).map((zone) => `${zoneLabel(zone)}: ${formatPercent(zone.tree_percent)}`),
        evidence: [{ label: "Source", value: "Dynamic World land cover (supporting indicator, ~10 m); descriptive context, not a priority criterion" }],
      };
    }
    case "plantable": {
      const items = (cells || []).map((feature) => feature?.properties || feature).filter(Boolean);
      if (!items.length) return unavailable(title, "The optional 50 m cell dataset is not loaded.");
      const positive = items.filter((cell) => (toNumber(cell.potential_plantable_percent) ?? 0) > 0);
      const byZone = positive.reduce((acc, cell) => ({ ...acc, [cell.zone_name || cell.zone_id]: (acc[cell.zone_name || cell.zone_id] || 0) + 1 }), {});
      return {
        status: "answered",
        title,
        summary: positive.length
          ? `${positive.length} of ${items.length} 50 m cells have a mapped plantable-potential share above zero.`
          : "No 50 m cell has mapped plantable potential above zero.",
        points: Object.entries(byZone).map(([zone, count]) => `${zone}: ${count} cell${count === 1 ? "" : "s"}`),
        evidence: [
          { label: "Source", value: "potential_plantable_percent, Dynamic World-derived 50 m grid" },
          { label: "Important", value: "A mapped cell is not a validated planting site; local ground review is required." },
        ],
      };
    }
    case "method": {
      if (!weights) return unavailable(title, ENGINE_MISSING);
      const ahp = engine?.method?.ahp || {};
      return {
        status: "answered",
        title,
        summary: "Each scored 50 m cell gets a priority = Σ AHP weight × criterion score, with four criteria each scaled 0–100. A zone's priority is the area-weighted mean of its cells.",
        points: CRITERIA.map((criterion) => `${formatNumber(weights[criterion.key] * 100, 1)}% × ${criterion.label}: ${criterion.description}`),
        evidence: [
          { label: "AHP consistency ratio", value: `${formatNumber(ahp.consistency_ratio, 4)} (consistent below 0.10)` },
          { label: "Scaling", value: "Robust 0–100 scaling across the scored cells (2nd–98th percentile, clipped)" },
        ],
      };
    }
    case "robustness": {
      const robustness = engine?.method?.robustness;
      if (!robustness) return unavailable(title, ENGINE_MISSING);
      return {
        status: "answered",
        title,
        summary: `Very robust at the overall order: across ${robustness.monte_carlo_runs} random weight draws the median Spearman correlation with the official ranking is ${formatNumber(robustness.median_spearman_vs_base, 3)}.`,
        points: [
          `Mean top-${robustness.top_k} overlap (Jaccard) with the official set: ${formatNumber(robustness.mean_top_k_jaccard_vs_base, 3)}.`,
          `${robustness.cells_in_top_k_in_at_least_80pct_of_runs} cells stay in the top ${robustness.top_k} in at least 80% of draws.`,
          `TOPSIS, a different ranking method, agrees with Spearman ${formatNumber(robustness.topsis_spearman_vs_ahp, 3)}; equal weights agree with ${formatNumber(robustness.equal_weights_spearman_vs_ahp, 3)}.`,
        ],
        evidence: [{ label: "Try it", value: "Scenario Lab re-weights the four criteria and shows the top-40 overlap live." }],
      };
    }
    case "air": {
      const state = describeAirQuality(environment);
      const avg = environment?.averages_24h || {};
      return {
        status: "answered",
        title,
        summary: "No. Modelled PM2.5 and PM10 are regional context only and are not part of the priority. One regional value cannot tell campus cells apart.",
        points: [
          state.hasData
            ? `Latest 24-hour means: PM2.5 ${formatNumber(avg.pm2_5, 1)} µg/m³, PM10 ${formatNumber(avg.pm10, 1)} µg/m³ (${state.label.toLowerCase()}).`
            : "No modelled PM values are loaded right now.",
          "The values are Open-Meteo / CAMS model estimates for one point near campus, not measurements.",
        ],
        evidence: [{ label: "Priority criteria", value: CRITERIA.map((criterion) => criterion.label).join(", ") }],
      };
    }
    case "sensors":
      return {
        status: "answered",
        title,
        summary: "No. The values are modelled Open-Meteo / CAMS estimates for one coordinate near campus (30.356° N, 76.367° E).",
        points: [
          AIR_QUALITY_LABEL,
          "No campus sensor is connected. An ESP32 PM node is listed as future scope only.",
          "Modelled PM is regional context and does not affect the priority.",
        ],
        evidence: [{ label: "Provider", value: environment?.provider || "Open-Meteo Air Quality API" }],
      };
    case "limitations":
      return {
        status: "answered",
        title,
        summary: "GreenPulse AI is decision support. Its outputs show where to look first; they are not ground truth.",
        points: [
          "The AHP weights are a documented expert judgement; Scenario Lab and the robustness test show how much they matter.",
          "Summer heat is land surface temperature from 100 m Landsat thermal data, smoothed to 50 m — not air temperature.",
          "Cooling from planting is an association measured from satellite data, not a controlled experiment.",
          "Planting plans are decision support and need ground review (soil, utilities, ownership) before any work.",
          "Dynamic World land cover is a supporting ~10 m indicator, not building-level ground truth.",
          "Grid fragments under 1,000 m² are mapped but not scored.",
          "Modelled PM is regional context and does not affect priority.",
          "No causal link between vegetation and pollution is claimed.",
        ],
        evidence: [],
      };
    case "species":
      return {
        ...unavailable(title, "Species recommendation is future scope; no species, soil or ground-survey data is loaded."),
        summary: "Not answered: the loaded data cannot support a species recommendation. The planting plan only says how many trees per cell, as decision support.",
        evidence: [{ label: "What is available", value: "The precomputed planting plans in Scenario Lab (decision support for ground review)" }],
      };
    case "forecast":
      return {
        ...unavailable(title, "GreenPulse shows modelled past and current PM estimates and a historical evaluation of a next-day exceedance warning (Air Quality page). It does not forecast tomorrow's air quality or compute an official AQI."),
        summary: "Not answered: GreenPulse does not forecast air quality.",
        evidence: [{ label: "What is available", value: "The latest 24-hour modelled PM2.5 / PM10 averages" }],
      };
    default:
      return unavailable(title, null);
  }
}
