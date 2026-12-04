/**
 * Chart colours. Every categorical set was checked with the data-viz palette validator
 * (lightness band, chroma floor, CVD separation, normal-vision floor, contrast) against the
 * app surfaces: light #fffefa and dark #121b16. The order is part of the CVD-safety guarantee.
 * `factors` colours the four decision criteria in CRITERIA order (heat, vegetation deficit,
 * confirmed decline, built-up); light amber is below 3:1 contrast, so criteria always carry
 * visible labels and a table view. `compare` colours up to three zones; `clusters` the M2 clusters.
 */
export const CHART_PALETTES = {
  light: {
    factors: ["#D9502E", "#E0A100", "#B83F7A", "#2F70CF"],
    compare: ["#257de0", "#f47230", "#00b894"],
    clusters: ["#257de0", "#f47230", "#00b894", "#f2a600"],
    sequential: ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"],
    pm25: "#257de0",
    pm10: "#f47230",
    primary: "#1b6a45",
    baseline: "#9a9a8c",
    context: "#b4b5a8",
    grid: "#e4dfd2",
    axis: "#c7c0ae",
    text: "#5b675f",
    surface: "#fffefa",
  },
  dark: {
    factors: ["#E0483D", "#C29608", "#D4589A", "#5584E3"],
    compare: ["#338ced", "#e76624", "#00a888"],
    clusters: ["#338ced", "#e76624", "#00a888", "#d28e05"],
    sequential: ["#0e3d7e", "#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7", "#cce3fd"],
    pm25: "#338ced",
    pm10: "#e76624",
    primary: "#5cc896",
    baseline: "#7d8c83",
    context: "#45544b",
    grid: "#1f2c25",
    axis: "#33463c",
    text: "#98a69d",
    surface: "#121b16",
  },
};

export const NO_DATA_COLOR = "#9aa29c";
