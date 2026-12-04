/**
 * Pure helpers for the Air Quality page (Part B results from /api/air/*).
 * Every number comes from the API; these functions only reshape and label it.
 */

export const STATIONS = ["Patiala", "Ludhiana", "Khanna", "Mandi Gobindgarh"];
export const DEFAULT_STATION = "Patiala";

/** In-page sections of the Air Quality page, in reading order (ids are shared with the Copilot context). */
export const AIR_SECTIONS = [
  { id: "now", n: "A", label: "Current conditions" },
  { id: "network", n: "B", label: "Monitoring network" },
  { id: "drivers", n: "C", label: "Drivers" },
  { id: "trend", n: "D", label: "Burning-season research" },
  { id: "station", n: "E", label: "Station evaluation" },
  { id: "warning", n: "F", label: "Historical warning" },
  { id: "trees", n: "G", label: "Trees and air" },
  { id: "validation", n: "H", label: "Validation" },
];
const AIR_SECTION_IDS = new Set(AIR_SECTIONS.map((section) => section.id));

const finite = (value) => (typeof value === "number" && Number.isFinite(value) ? value : null);

/** 0.262 -> "26%" (null-safe). */
export function shareText(share, digits = 0) {
  const value = finite(share);
  return value === null ? "N/A" : `${(value * 100).toFixed(digits)}%`;
}

/** Signed percent change: -58.17 -> "−58%". */
export function changeText(pct) {
  const value = finite(pct);
  if (value === null) return "N/A";
  const rounded = Math.round(value);
  return `${rounded > 0 ? "+" : rounded < 0 ? "−" : ""}${Math.abs(rounded)}%`;
}

/** Mann-Kendall p-value in plain words. */
export function pValueText(p) {
  const value = finite(p);
  if (value === null) return "p unavailable";
  const shown = value < 0.001 ? "< 0.001" : `= ${value.toFixed(value < 0.1 ? 3 : 2)}`;
  return `p ${shown} (${value < 0.05 ? "significant" : "not significant"})`;
}

/** Yearly Oct-Nov rows -> stacked bars: PM2.5 without fires + fire contribution, observed mean as a dot. */
export function burnSeasonRows(rows) {
  return (rows || [])
    .filter((row) => finite(row?.year) !== null)
    .map((row) => ({
      year: String(row.year),
      withoutFires: finite(row.without_fires),
      fireContribution: finite(row.fire_part),
      observed: finite(row.observed_pm25),
      firesPerDay: finite(row.fires_200km),
      otherPm25: finite(row.non_fire_pm25),
      unhealthyShare: finite(row.unhealthy_share),
    }));
}

/** Daily season series -> chart rows with a short date label. */
export function seasonRows(series) {
  return (series || []).map((row) => ({
    date: row.date,
    label: shortDate(row.date),
    observed: finite(row.observed),
    model: finite(row.model),
    withoutFires: finite(row.model_without_fires),
    cams: finite(row.cams),
    upwindFires: finite(row.upwind_fires),
  }));
}

export function shortDate(iso) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  if (!match) return String(iso || "");
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${Number(match[3])} ${months[Number(match[2]) - 1]}`;
}

/** Simple season facts for the chart caption: days above the threshold, mean observed and model. */
export function seasonFacts(rows, threshold = 60) {
  const observed = rows.map((row) => row.observed).filter((value) => value !== null);
  const model = rows.map((row) => row.model).filter((value) => value !== null);
  const mean = (values) => (values.length ? values.reduce((a, b) => a + b, 0) / values.length : null);
  return {
    days: rows.length,
    unhealthyDays: observed.filter((value) => value > threshold).length,
    observedMean: mean(observed),
    modelMean: mean(model),
  };
}

/** Badge for one historical exceedance probability (the evaluation is retrospective; outcomes are known). */
export function warningBadge(probability) {
  const value = finite(probability);
  if (value === null) return { label: "No estimate", tone: "neutral" };
  return value >= 0.5 ? { label: "Exceedance predicted", tone: "high" } : { label: "No exceedance predicted", tone: "low" };
}

/** Whether the next-day outcome matched the prediction, when the target day is in the data. */
export function warningOutcome(station) {
  if (station?.observed_unhealthy_next_day === null || station?.observed_unhealthy_next_day === undefined) return null;
  const said = station.likely_unhealthy;
  const was = station.observed_unhealthy_next_day;
  return { correct: said === was, text: `Observed on the target day: ${finite(station.observed_next_day)?.toFixed(1) ?? "N/A"} µg/m³ (${was ? "above" : "not above"} the threshold)` };
}

export const OUTCOME_LABELS = { hit: "Hit", miss: "Miss", "false alarm": "False alarm", "correct no": "Correct no" };

/** Outcome counts for one monitor's evaluation: { hit, miss, falseAlarm, correctNo, total }. */
export function outcomeCounts(counts) {
  const get = (key) => finite(counts?.[key]) ?? 0;
  const hit = get("hit");
  const miss = get("miss");
  const falseAlarm = get("false alarm");
  const correctNo = get("correct no");
  return { hit, miss, falseAlarm, correctNo, total: hit + miss + falseAlarm + correctNo };
}

/** The evaluation block of one monitor, matched by short name. */
export function stationEvaluation(evaluation, station) {
  return (evaluation || []).find((row) => row.station_short === station) || null;
}

/** Low / central / high range text, e.g. kg -> "0.9 t (0.2–5.9 t)". */
export function rangeText(range, { unit = "kg", toTonnes = false, digits = 1 } = {}) {
  const scale = toTonnes ? 1000 : 1;
  const suffix = toTonnes ? " t" : ` ${unit}`;
  const fmt = (value) => (finite(value) === null ? "N/A" : (value / scale).toFixed(digits));
  return `${fmt(range?.central)}${suffix} (${fmt(range?.low)}–${fmt(range?.high)}${suffix})`;
}

/** Low–high range only, e.g. {low: 212, high: 5889.4} -> "212–5889 kg/yr". */
export function lowHighText(range, digits = 1, unit = "kg/yr") {
  const fmt = (value) => (finite(value) === null ? "N/A" : value.toFixed(digits));
  return `${fmt(range?.low)}–${fmt(range?.high)} ${unit}`;
}

/** SHAP groups sorted by share, labelled for display. */
export function shapGroups(groups) {
  const labels = { weather: "Weather", "season and calendar": "Season and calendar", fires: "Fires", location: "Location" };
  return Object.entries(groups || {})
    .filter(([, value]) => finite(value) !== null)
    .map(([key, value]) => ({ key, label: labels[key] || key, share: value }))
    .sort((a, b) => b.share - a.share);
}

/** Headline tile by id from the summary. */
export function headline(summary, id) {
  return (summary?.headline || []).find((item) => item.id === id) || null;
}

/** Fixed-window observed PM2.5 by year ({"2018": 60.9, ...}) -> rows sorted by year. */
export function fixedWindowRows(observed) {
  return Object.entries(observed || {})
    .map(([year, value]) => ({ year: String(year), observed: finite(value) }))
    .filter((row) => row.observed !== null)
    .sort((a, b) => a.year.localeCompare(b.year));
}

/** Coverage table: {year: {station: days}} -> { stations, rows: [{ year, cells: [days|null], min }] }. */
export function coverageTable(coverage, stations = STATIONS) {
  const rows = Object.entries(coverage || {})
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([year, byStation]) => {
      const cells = stations.map((station) => {
        const key = Object.keys(byStation || {}).find((name) => name === station || name.includes(station));
        return key ? finite(byStation[key]) : null;
      });
      const present = cells.filter((value) => value !== null);
      return { year, cells, min: present.length ? Math.min(...present) : null };
    });
  return { stations, rows };
}

/** Trend tests for the B4 table, in a fixed order with plain labels. */
export function trendRows(trends, labels = {}) {
  const order = [
    ["unique_regional_fires_200km", "Unique regional fire detections within 200 km", "detections"],
    ["fires_200km", "Fires within 200 km of each monitor (per station-day)", "detections"],
    ["fire_part", "Fire-feature sensitivity (model)", "µg/m³"],
    ["observed_pm25", "Observed PM2.5", "µg/m³"],
    ["non_fire_pm25", "Observed minus fire part", "µg/m³"],
    ["unhealthy_share", "Share of days above 60 µg/m³", "share"],
  ];
  return order
    .filter(([key]) => trends?.[key])
    .map(([key, label, unit]) => ({
      key,
      label,
      unit,
      slope: finite(trends[key].sen_slope_per_year),
      p: finite(trends[key].mann_kendall_p),
      note: labels[key] || null,
    }));
}

/** Context the page shares with the Copilot: IDs and settings only; the server fetches the numbers. */
export function airViewContext({ range, station, section }) {
  const context = { range, station: STATIONS.includes(station) ? station : DEFAULT_STATION };
  if (AIR_SECTION_IDS.has(section)) context.section = section;
  return context;
}
