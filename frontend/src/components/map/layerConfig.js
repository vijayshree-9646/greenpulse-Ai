import { NO_DATA_COLOR } from "../../lib/palette";
import { formatNumber, toNumber } from "../../lib/numbers";

// Single-hue sequential ramps (ColorBrewer Greens / Oranges / Blues / Reds / Purples), a diverging
// brown-teal ramp (BrBG) with a neutral midpoint, and a blue-red ramp for temperature.
const GREENS = ["#edf8e9", "#bae4b3", "#74c476", "#31a354", "#006d2c"];
const ORANGES = ["#feedde", "#fdbe85", "#fd8d3c", "#e6550d", "#a63603"];
const BLUES = ["#eff3ff", "#bdd7e7", "#6baed6", "#3182bd", "#08519c"];
const REDS = ["#fff5eb", "#fdd0a2", "#fd8d3c", "#d94801", "#7f2704"];
const PURPLES = ["#f2f0f7", "#cbc9e2", "#9e9ac8", "#756bb1", "#54278f"];
const HEAT = ["#4575b4", "#91bfdb", "#fee090", "#fc8d59", "#d73027"];
const DIVERGING = ["#a6611a", "#dfc27d", "#d9d9d4", "#80cdc1", "#018571"];
export const CLUSTER_COLORS = ["#1b9e77", "#d95f02", "#7570b3", "#e7298a", "#66a61e", "#e6ab02"];

const bins = (ramp, edges, labels) => ramp.map((color, index) => ({ max: edges[index], label: labels[index], color }));

const percentBins = (ramp) => bins(ramp, [20, 40, 60, 80, Infinity], ["0–20%", "20–40%", "40–60%", "60–80%", "80–100%"]);
const sparsePercentBins = (ramp) => bins(ramp, [0, 25, 50, 75, Infinity], ["0%", "0–25%", "25–50%", "50–75%", "75–100%"]);

export const LAYER_GROUPS = [
  { id: "engine", label: "Decision engine" },
  { id: "models", label: "Model outputs" },
  { id: "vegetation", label: "Vegetation" },
  { id: "pressure", label: "Land pressure" },
  { id: "water", label: "Moisture" },
];

/**
 * Map layers. Descriptions are mirrored in backend/app/ai/methodology.py (LAYER_INFO) so the
 * Copilot explains a layer with the same words; a backend test keeps the two in sync.
 */
export const LAYER_CONFIGS = {
  priority: {
    id: "priority",
    label: "Cell priority",
    group: "engine",
    source: "cell",
    field: "priority_score",
    decimals: 1,
    unit: " / 100",
    legendUnit: " (0–100)",
    description: "AHP-weighted priority (0–100) of each 50 m cell from summer heat, vegetation deficit, confirmed NDVI decline and built-up index.",
    sourceLabel: "Decision engine · AHP weights",
    tooltipNote: "Cell priority (0–100); grey cells are fragments that are not scored",
    legend: bins(REDS, [20, 40, 60, 80, Infinity], ["0–20", "20–40", "40–60", "60–80", "80–100"]),
  },
  zone_priority: {
    id: "zone_priority",
    label: "Zone priority",
    group: "engine",
    source: "zone",
    field: "mean_priority",
    decimals: 2,
    unit: " / 100",
    legendUnit: " (mean of cells)",
    description: "Area-weighted mean of the cell priorities in each zone (0–100).",
    sourceLabel: "Decision engine · zone mean",
    legend: bins(REDS, [40, 43, 46, 49, Infinity], ["≤ 40", "40–43", "43–46", "46–49", "> 49"]),
  },
  robustness: {
    id: "robustness",
    label: "Robustness",
    group: "engine",
    source: "cell",
    field: "top_k_probability",
    decimals: 2,
    description: "Share of 2,000 random weight draws in which the cell stays in the top 40. High = a safe choice whatever the exact weights.",
    sourceLabel: "Monte Carlo weight test",
    tooltipNote: "Probability of staying in the top 40",
    legend: bins(PURPLES, [0.2, 0.4, 0.6, 0.8, Infinity], ["0–0.2", "0.2–0.4", "0.4–0.6", "0.6–0.8", "0.8–1"]),
  },
  plan: {
    id: "plan",
    label: "Planting plan",
    group: "engine",
    source: "cell",
    field: "planned_trees",
    decimals: 0,
    unit: " trees",
    legendUnit: "",
    description: "Trees allocated by the optimiser for the selected number of trees. Decision support for ground review, not verified planting sites.",
    sourceLabel: "Planting optimiser",
    tooltipNote: "Optimised allocation (decision support)",
    legend: [
      { max: 0, label: "Not planted", color: "#e7e7e0" },
      { max: 10, label: "10 trees", color: "#74c476" },
      { max: 20, label: "11–20 trees", color: "#31a354" },
      { max: Infinity, label: "> 20 trees", color: "#006d2c" },
    ],
  },
  heat: {
    id: "heat",
    label: "Summer heat",
    group: "models",
    source: "cell",
    field: "lst_mean",
    decimals: 1,
    unit: " °C",
    description: "Mean April–June land surface temperature 2014–2025 (Landsat 8/9 thermal; 100 m native, so smoothed at 50 m).",
    sourceLabel: "Landsat land surface temperature",
    tooltipNote: "Mean summer surface temperature",
    legend: bins(HEAT, [40.5, 41.3, 42, 42.8, Infinity], ["≤ 40.5 °C", "40.5–41.3 °C", "41.3–42.0 °C", "42.0–42.8 °C", "> 42.8 °C"]),
  },
  trend: {
    id: "trend",
    label: "Annual trend",
    group: "models",
    source: "cell",
    field: "trend_code",
    description: "Mann-Kendall test on 8 Oct–Dec Sentinel-2 composites (2018–2025): only statistically significant trends are coloured.",
    sourceLabel: "Mann-Kendall trend test",
    tooltipNote: "Statistical trend test (p < 0.05)",
    valueLabels: { "-1": "Significant decline", 0: "No significant trend", 1: "Significant increase" },
    legend: [
      { max: -1, label: "Significant decline", color: "#a6611a" },
      { max: 0, label: "No significant trend", color: "#d9d9d4" },
      { max: Infinity, label: "Significant increase", color: "#018571" },
    ],
  },
  monthly_trend: {
    id: "monthly_trend",
    label: "Monthly trend",
    group: "models",
    source: "cell",
    field: "monthly_trend_code",
    description: "Seasonal Kendall test on monthly Sentinel-2 NDVI (2019–2025), p < 0.05. Months are treated as independent, so significance can be overstated.",
    sourceLabel: "Seasonal Kendall test",
    tooltipNote: "Seasonal Kendall test on 84 monthly composites (p < 0.05)",
    valueLabels: { "-1": "Significant decline", 0: "No significant trend", 1: "Significant increase" },
    legend: [
      { max: -1, label: "Significant decline", color: "#a6611a" },
      { max: 0, label: "No significant trend", color: "#d9d9d4" },
      { max: Infinity, label: "Significant increase", color: "#018571" },
    ],
  },
  cluster: {
    id: "cluster",
    label: "Clusters",
    group: "models",
    source: "cell",
    field: "cluster",
    description: "K-Means clusters of NDVI level, trend and year-to-year volatility. Data-driven zones, independent of the five drawn zones.",
    sourceLabel: "K-Means clustering",
    tooltipNote: "Data-driven cluster",
    valueLabels: { 0: "Cluster 0", 1: "Cluster 1" },
    legend: [
      { max: 0, label: "Cluster 0", color: CLUSTER_COLORS[0] },
      { max: Infinity, label: "Cluster 1", color: CLUSTER_COLORS[1] },
    ],
  },
  anomaly: {
    id: "anomaly",
    label: "Anomalies",
    group: "models",
    source: "cell",
    field: "anomaly_score",
    decimals: 3,
    description: "Isolation Forest anomaly score. Higher = more unusual vegetation history; a shortlist for imagery or field review.",
    sourceLabel: "Isolation Forest",
    tooltipNote: "Anomaly score (review shortlist, not a diagnosis)",
    legend: bins(PURPLES, [0.42, 0.45, 0.5, 0.55, Infinity], ["≤ 0.42", "0.42–0.45", "0.45–0.50", "0.50–0.55", "> 0.55"]),
  },
  ndvi: {
    id: "ndvi",
    label: "NDVI",
    group: "vegetation",
    source: "cell",
    field: "mean_ndvi",
    decimals: 3,
    description: "Mean NDVI per 50 m cell. Higher values indicate denser green vegetation.",
    sourceLabel: "Sentinel-2 · current composite",
    legend: bins(GREENS, [0.2, 0.3, 0.4, 0.5, Infinity], ["≤ 0.20", "0.20–0.30", "0.30–0.40", "0.40–0.50", "> 0.50"]),
  },
  green_cover: {
    id: "green_cover",
    label: "Green cover",
    group: "vegetation",
    source: "cell",
    field: "green_cover_percent",
    unit: "%",
    decimals: 1,
    description: "Share of the cell above the project-calibrated NDVI green threshold.",
    sourceLabel: "Sentinel-2 · current composite",
    legend: percentBins(GREENS),
  },
  tree_cover: {
    id: "tree_cover",
    label: "Tree cover",
    group: "vegetation",
    source: "cell",
    field: "tree_percent",
    unit: "%",
    decimals: 1,
    description: "Dynamic World tree class share (supporting ~10 m indicator).",
    sourceLabel: "Dynamic World",
    legend: sparsePercentBins(GREENS),
  },
  decline: {
    id: "decline",
    label: "NDVI change",
    group: "vegetation",
    source: "cell",
    field: "ndvi_change",
    decimals: 3,
    signed: true,
    description: "Latest minus baseline Sentinel-2 seasonal NDVI. Brown = decline, teal = gain.",
    sourceLabel: "Sentinel-2 · seasonal composites",
    legend: bins(DIVERGING, [-0.1, -0.02, 0.02, 0.1, Infinity], ["≤ −0.10", "−0.10 to −0.02", "−0.02 to +0.02", "+0.02 to +0.10", "> +0.10"]),
  },
  built_up: {
    id: "built_up",
    label: "Built-up",
    group: "pressure",
    source: "cell",
    field: "built_up_percent",
    unit: "%",
    decimals: 1,
    description: "Dynamic World built-up class share (supporting indicator, not building footprints).",
    sourceLabel: "Dynamic World",
    legend: percentBins(ORANGES),
  },
  ndbi: {
    id: "ndbi",
    label: "NDBI",
    group: "pressure",
    source: "cell",
    field: "mean_ndbi",
    decimals: 3,
    signed: true,
    description: "Normalized difference built-up index. Higher values suggest more built surfaces.",
    sourceLabel: "Sentinel-2 · current composite",
    legend: bins(ORANGES, [-0.15, -0.05, 0.05, 0.1, Infinity], ["≤ −0.15", "−0.15 to −0.05", "−0.05 to 0.05", "0.05–0.10", "> 0.10"]),
  },
  plantable: {
    id: "plantable",
    label: "Plantable potential",
    group: "pressure",
    source: "cell",
    field: "potential_plantable_percent",
    unit: "%",
    decimals: 1,
    description: "Mapped potential-plantable land-cover share. Not a validated planting site; needs ground review.",
    sourceLabel: "Dynamic World-derived",
    legend: sparsePercentBins(GREENS),
  },
  ndwi: {
    id: "ndwi",
    label: "NDWI",
    group: "water",
    source: "cell",
    field: "mean_ndwi",
    decimals: 3,
    signed: true,
    description: "Normalized difference water index. Higher values indicate more surface moisture.",
    sourceLabel: "Sentinel-2 · current composite",
    legend: bins(BLUES, [-0.5, -0.4, -0.3, -0.2, Infinity], ["≤ −0.50", "−0.50 to −0.40", "−0.40 to −0.30", "−0.30 to −0.20", "> −0.20"]),
  },
};

export const LAYER_IDS = Object.keys(LAYER_CONFIGS);
export const DEFAULT_LAYER = "priority";
export const NO_DATA_LEGEND = { label: "No data / not scored", color: NO_DATA_COLOR };

/**
 * The layer set with the cluster names produced by the pipeline (e.g. "Moderate vegetation, stable").
 * Everything else is static.
 */
export function buildLayerConfigs(clusterLabels = {}) {
  const ids = Object.keys(clusterLabels || {}).map(Number).filter(Number.isFinite).sort((a, b) => a - b);
  if (!ids.length) return LAYER_CONFIGS;
  const name = (id) => clusterLabels[String(id)] || `Cluster ${id}`;
  return {
    ...LAYER_CONFIGS,
    cluster: {
      ...LAYER_CONFIGS.cluster,
      valueLabels: Object.fromEntries(ids.map((id) => [String(id), name(id)])),
      legend: ids.map((id, index) => ({
        max: index === ids.length - 1 ? Infinity : id,
        label: `${id}: ${name(id)}`,
        color: CLUSTER_COLORS[index % CLUSTER_COLORS.length],
      })),
    },
  };
}

export function layerColor(config, value) {
  if (!config) return NO_DATA_COLOR;
  const numeric = toNumber(value);
  if (numeric === null) return NO_DATA_COLOR;
  return config.legend.find((item) => numeric <= item.max)?.color || NO_DATA_COLOR;
}

export function formatLayerValue(config, value) {
  const numeric = toNumber(value);
  if (config?.valueLabels) {
    return numeric === null ? "No data" : config.valueLabels[String(numeric)] ?? formatNumber(numeric, config.decimals ?? 0);
  }
  if (numeric === null && config?.group === "engine") return "Not scored";
  return formatNumber(value, config?.decimals ?? 1, { suffix: config?.unit || "", signed: Boolean(config?.signed) });
}
