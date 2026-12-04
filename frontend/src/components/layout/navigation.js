import {
  BrainCircuit,
  Columns3,
  FlaskConical,
  LayoutDashboard,
  Lightbulb,
  LineChart,
  Map,
  Sprout,
  TreeDeciduous,
  Wind,
} from "lucide-react";

/**
 * Primary navigation. Items with `children` are groups: the group itself is not a page, it opens a
 * menu, and its pages appear as the second navigation level while one of them is active.
 */
export const NAV_ITEMS = [
  { id: "overview", label: "Overview", icon: LayoutDashboard, hint: "Where greening is needed most, and why" },
  { id: "map", label: "Spatial Explorer", icon: Map, hint: "403 scored 50 m cells on the campus map" },
  { id: "trends", label: "Vegetation Trends", icon: LineChart, hint: "Annual and monthly NDVI, summer surface heat" },
  { id: "air-quality", label: "Air Quality", icon: Wind, hint: "Modelled regional PM2.5 and PM10 (context only)" },
  { id: "compare", label: "Zone Comparison", icon: Columns3, hint: "Up to three zones side by side" },
  {
    id: "planning",
    label: "Planning",
    icon: Sprout,
    hint: "Test weights and plan tree planting",
    children: [
      { id: "scenario", label: "Scenario Lab", icon: FlaskConical, hint: "Re-weight the four criteria and see what moves" },
      { id: "planting", label: "Planting Optimizer", icon: TreeDeciduous, hint: "Optimised sites for a tree budget, against baselines" },
    ],
  },
  { id: "models", label: "Models & Validation", icon: BrainCircuit, hint: "Every model, its baselines and its limits" },
  { id: "insights", label: "Insights", icon: Lightbulb, hint: "Findings, methodology and exports" },
];

/** Every page reachable from the navigation, groups flattened. */
export const NAV_PAGES = NAV_ITEMS.flatMap((item) => (item.children ? item.children.map((child) => ({ ...child, group: item.id })) : [item]));

export const VIEW_TITLES = {
  ...Object.fromEntries(NAV_PAGES.map((item) => [item.id, item.label])),
  report: "Printable report",
};

/** The page whose navigation entry is highlighted: the report is reached from Insights. */
export function navSection(view) {
  return view === "report" ? "insights" : view;
}

/** The top-level item that contains a view (a group id for grouped pages). */
export function navGroup(view) {
  const section = navSection(view);
  return NAV_PAGES.find((page) => page.id === section)?.group || section;
}

/** The group object whose pages form the second navigation level, if the view is inside one. */
export function subNavFor(view) {
  const group = navGroup(view);
  return NAV_ITEMS.find((item) => item.id === group && item.children) || null;
}
