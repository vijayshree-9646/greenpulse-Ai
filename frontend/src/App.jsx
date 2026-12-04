import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Copilot from "./components/copilot/Copilot";
import AppShell from "./components/layout/AppShell";
import { ErrorBoundary, Skeleton } from "./components/common/Primitives";
import { buildLayerConfigs, DEFAULT_LAYER, LAYER_CONFIGS } from "./components/map/layerConfig";
import OverviewView from "./components/overview/OverviewView";
import SettingsDialog from "./components/settings/SettingsDialog";
import ProductTour from "./components/tour/ProductTour";
import { CopilotProvider } from "./context/CopilotContext";
import { usePreferences } from "./context/PreferencesContext";
import { useDashboardData } from "./hooks/useDashboardData";
import { useHashRoute } from "./hooks/useHashRoute";
import { usePlan } from "./hooks/usePlan";
import { useNow, useOnlineStatus } from "./hooks/useUtilities";
import { CRITERIA, engineWeights } from "./lib/constants";
import { downloadCellPriorityCsv, downloadPlanCsv, downloadSnapshot, downloadZoneRankingCsv } from "./lib/exports";
import { describeAirQuality } from "./lib/freshness";
import { buildInsights } from "./lib/insights";
import { applyPlan } from "./lib/ml";
import { flattenZone } from "./lib/priority";
import { weightsToPercent } from "./lib/scenario";

const SpatialExplorer = lazy(() => import("./components/map/SpatialExplorer"));
const TrendsView = lazy(() => import("./components/trends/TrendsView"));
const AirQualityView = lazy(() => import("./components/air-quality/AirQualityView"));
const ComparisonView = lazy(() => import("./components/comparison/ComparisonView"));
const ScenarioLab = lazy(() => import("./components/scenario/ScenarioLab"));
const ModelsView = lazy(() => import("./components/models/ModelsView"));
const PlantingOptimizer = lazy(() => import("./components/planning/PlantingOptimizer"));
const InsightsView = lazy(() => import("./components/insights/InsightsView"));
const ReportView = lazy(() => import("./components/report/ReportView"));

const EQUAL_WEIGHTS = Object.fromEntries(CRITERIA.map((criterion) => [criterion.key, 25]));
const NO_ZONES = [];

function ViewFallback() {
  return (
    <div className="view">
      <Skeleton className="skeleton--title" label="Loading view" />
      <Skeleton className="skeleton--chart" />
    </div>
  );
}

export default function App() {
  const route = useHashRoute();
  const { view, params, navigate, replaceParams } = route;
  const { preferences, tourCompleted, markTourCompleted } = usePreferences();
  const { state, refresh, reload } = useDashboardData({ backgroundRefresh: preferences.backgroundRefresh });
  const online = useOnlineStatus();
  const now = useNow(30000);

  const [selection, setSelection] = useState(() => ({ zoneId: params.zone || null, cellId: params.cell || null, origin: "url", nonce: 0 }));
  const [activeLayer, setActiveLayer] = useState(() => (LAYER_CONFIGS[params.layer] ? params.layer : DEFAULT_LAYER));
  const [opacity, setOpacity] = useState(0.75);
  const [compareSelection, setCompareIds] = useState(null);
  const [scenarioWeights, setScenarioWeights] = useState(null);
  const [planBudget, setPlanBudget] = useState(null);
  const [modelSection, setModelSection] = useState(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [tourStep, setTourStep] = useState(null);
  const [seenRevision, setSeenRevision] = useState(route.revision);

  // A hash navigation (shared link pasted into this tab, back/forward) carries its own selection:
  // adopt it during render so the URL and the map never disagree.
  if (route.revision !== seenRevision) {
    setSeenRevision(route.revision);
    if (params.zone || params.cell) {
      const zoneId = params.zone ? String(params.zone) : null;
      const cellId = params.cell ? String(params.cell) : null;
      if (zoneId !== selection.zoneId || cellId !== selection.cellId) {
        setSelection((current) => ({ zoneId: zoneId ?? current.zoneId, cellId, origin: "url", nonce: current.nonce + 1 }));
      }
    }
    if (LAYER_CONFIGS[params.layer] && params.layer !== activeLayer) setActiveLayer(params.layer);
  }

  const { dashboard, live, cells, landsat, zones } = state;
  const engine = dashboard.engine;
  const environment = live.environment;
  const loading = dashboard.status === "loading";
  // The decision engine's zone ranking (rank 1 first), with each zone's indicators at the top level.
  const ranking = useMemo(() => (engine?.zones ? engine.zones.map(flattenZone) : NO_ZONES), [engine]);
  const cellFeatures = useMemo(() => cells.data?.geojson?.features || [], [cells.data]);
  const priorityByZone = useMemo(() => new Map(ranking.map((zone) => [String(zone.zone_id), zone])), [ranking]);
  const zoneNames = useMemo(() => new Map(ranking.map((zone) => [String(zone.zone_id), zone.zone_name || String(zone.zone_id)])), [ranking]);
  const insights = useMemo(() => buildInsights(ranking, cellFeatures), [ranking, cellFeatures]);
  const freshness = useMemo(() => describeAirQuality(environment, { refreshError: live.error, now }), [environment, live.error, now]);
  const official = engineWeights(engine);
  const weights = scenarioWeights ?? (official ? weightsToPercent(official) : EQUAL_WEIGHTS);
  const layerConfigs = useMemo(() => buildLayerConfigs(engine?.cluster_labels), [engine]);
  const scoredCount = cells.data?.scored_count ?? engine?.method?.cells_scored ?? null;

  // The planting plan shown in Scenario Lab and on the map's plan layer (precomputed per budget).
  const planBudgets = engine?.plan?.available_budgets || [];
  const activeBudget = planBudget ?? engine?.plan?.default_budget ?? null;
  const planState = usePlan(engine?.available ? activeBudget : null);
  const cellGeojson = useMemo(
    () => (planState.plan ? applyPlan(cells.data?.geojson, planState.plan.sites) : cells.data?.geojson || null),
    [cells.data, planState.plan]
  );

  const selectedZone = priorityByZone.get(String(selection.zoneId)) || ranking[0] || null;
  const selectedCell = useMemo(
    () => (selection.cellId ? cellGeojson?.features?.find((feature) => String(feature.properties?.cell_id) === String(selection.cellId))?.properties || null : null),
    [cellGeojson, selection.cellId]
  );

  // Until the user picks zones, compare the two highest-ranked zones.
  // Ignore IDs that are no longer in the ranking (e.g. after a data reload).
  const compareIds = (compareSelection ?? ranking.slice(0, 2).map((zone) => String(zone.zone_id))).filter((id) => priorityByZone.has(id));

  // Keep shareable map deep links in sync without adding history entries.
  useEffect(() => {
    if (view !== "map") return;
    replaceParams({ layer: activeLayer, zone: selectedZone?.zone_id, cell: selectedCell?.cell_id });
  }, [view, activeLayer, selectedZone?.zone_id, selectedCell?.cell_id, replaceParams]);

  // Move focus to the new view's heading for keyboard and screen-reader users.
  const firstView = useRef(true);
  useEffect(() => {
    if (firstView.current) {
      firstView.current = false;
      return;
    }
    window.scrollTo({ top: 0 });
    const timer = window.setTimeout(() => document.querySelector("main h1")?.focus({ preventScroll: true }), 60);
    return () => window.clearTimeout(timer);
  }, [view]);

  const selectZone = useCallback((zoneId, origin = "external") => {
    setSelection((current) => ({ zoneId: String(zoneId), cellId: null, origin, nonce: current.nonce + 1 }));
  }, []);

  const selectCell = useCallback((cellId, zoneId, origin = "external") => {
    setSelection((current) => ({ zoneId: zoneId ? String(zoneId) : current.zoneId, cellId: String(cellId), origin, nonce: current.nonce + 1 }));
  }, []);

  const openZone = useCallback(
    (zoneId, cellId) => {
      if (cellId) {
        selectCell(cellId, zoneId, "external");
        if (LAYER_CONFIGS[activeLayer]?.source !== "cell") setActiveLayer(DEFAULT_LAYER);
      } else {
        selectZone(zoneId, "external");
      }
      navigate("map");
    },
    [activeLayer, navigate, selectCell, selectZone]
  );

  const changeLayer = useCallback(
    (layerId) => {
      setActiveLayer(layerId);
      if (LAYER_CONFIGS[layerId]?.source === "zone" && selection.cellId) {
        setSelection((current) => ({ ...current, cellId: null, origin: "panel" }));
      }
    },
    [selection.cellId]
  );

  // A new object only when the selection itself changes, so the map re-centres at most once per selection.
  const focusRequest = useMemo(
    () => ({ zoneId: selection.zoneId, cellId: selection.cellId, origin: selection.origin, nonce: selection.nonce }),
    [selection]
  );

  const showPlanOnMap = useCallback(() => {
    setActiveLayer("plan");
    navigate("map");
  }, [navigate]);

  const exportContext = {
    summary: dashboard.summary,
    ranking,
    engine,
    cells: cellFeatures,
    environment,
    datasets: dashboard.datasets,
    spatial: dashboard.spatial,
    landsatMeta: landsat.metadata,
    notes: dashboard.notes,
  };
  const exportZones = () => downloadZoneRankingCsv(exportContext);
  const exportCells = () => downloadCellPriorityCsv(exportContext);
  const exportPlan = () => downloadPlanCsv(planState.plan);
  const exportActions = [
    { id: "ranking", label: "Zone ranking", description: "CSV with zone priority, criteria and weights", disabled: !ranking.length, onSelect: exportZones },
    { id: "cells", label: "Cell priority", description: "CSV of the scored 50 m cells", disabled: !scoredCount, onSelect: exportCells },
    { id: "plan", label: "Planting plan", description: `CSV of the ${activeBudget ?? ""}-tree plan`, disabled: !planState.plan, onSelect: exportPlan },
    { id: "snapshot", label: "Analysis snapshot", description: "JSON of the current loaded analysis", disabled: loading, onSelect: () => downloadSnapshot(exportContext) },
    { id: "report", label: "Printable report", description: "Print-friendly summary page", disabled: !ranking.length, onSelect: () => navigate("report") },
  ];

  const assistantContext = useMemo(() => ({ ranking, engine, environment, cells: cellFeatures }), [ranking, engine, environment, cellFeatures]);

  // What the AI Copilot may describe as the user's current view. IDs only; the backend validates
  // them and recomputes every number itself.
  const copilotAppContext = {
    view,
    activeLayer,
    displayedZoneId: selectedZone?.zone_id ?? null,
    selectedZoneId: selection.zoneId && priorityByZone.has(String(selection.zoneId)) ? String(selection.zoneId) : null,
    selectedCellId: selectedCell?.cell_id ?? null,
    compareIds,
    scenarioWeights,
    officialWeights: official,
    plantingBudget: activeBudget,
    modelSection,
  };

  const startTour = () => {
    setSelection((current) => ({ ...current, cellId: null, origin: "panel" }));
    setTourStep(0);
  };
  const closeTour = useCallback(() => {
    setTourStep(null);
    markTourCompleted(true);
  }, [markTourCompleted]);

  // Announced politely to screen readers; empty until the user (or the scheduler) refreshes.
  const announcement = live.refreshing
    ? "Updating modelled air quality."
    : live.error
      ? `Refresh failed. ${live.error} Previously loaded values remain visible.`
      : live.lastAttemptAt && live.lastSuccessAt >= live.lastAttemptAt
        ? `Air quality updated. PM data: ${freshness.label}.`
        : "";

  const sentinel = dashboard.datasets?.sentinel2_zone_history;
  const satelliteLabel = sentinel?.latest_year
    ? `Sentinel-2 ${sentinel.season || ""} ${sentinel.latest_year} · ${dashboard.spatial?.cell_count ?? "—"} cells`
    : loading ? "Loading datasets…" : "Satellite data unavailable";

  let content;
  switch (view) {
    case "map":
      content = (
        <SpatialExplorer
          ranking={ranking}
          priorityByZone={priorityByZone}
          zones={zones}
          cells={cells}
          cellGeojson={cellGeojson}
          layerConfigs={layerConfigs}
          weights={official}
          clusterLabels={engine?.cluster_labels}
          scoredCount={scoredCount}
          planBudget={activeBudget}
          activeLayer={activeLayer}
          onLayerChange={changeLayer}
          opacity={opacity}
          onOpacityChange={setOpacity}
          selectedZone={selectedZone}
          selectedCell={selectedCell}
          focusRequest={focusRequest}
          onSelectZone={selectZone}
          onSelectCell={selectCell}
          onViewCellHistory={() => navigate("trends", { unit: "cell" })}
          onExportRanking={exportZones}
          onExportCells={exportCells}
        />
      );
      break;
    case "trends":
      content = (
        <TrendsView
          zoneHistory={dashboard.historical}
          landsat={landsat}
          cells={cells}
          ranking={ranking}
          selectedZoneId={selectedZone?.zone_id}
          selectedCellId={selectedCell?.cell_id}
          initialUnit={params.unit}
          onSelectZone={selectZone}
          onSelectCell={selectCell}
        />
      );
      break;
    case "air-quality":
      content = (
        <AirQualityView
          environment={environment}
          freshness={freshness}
          loading={loading}
          refreshing={live.refreshing}
          refreshError={live.error}
          online={online}
          onRefresh={() => refresh(true)}
          plan={planState.plan}
          planStatus={planState.status}
          budgets={planBudgets}
          budget={activeBudget}
          onBudgetChange={setPlanBudget}
          onNavigate={navigate}
        />
      );
      break;
    case "compare":
      content = <ComparisonView ranking={ranking} weights={official} compareIds={compareIds} onCompareChange={setCompareIds} zoneHistory={dashboard.historical} onFocusZone={openZone} />;
      break;
    case "scenario":
      content = (
        <ScenarioLab
          cellFeatures={cellFeatures}
          officialWeights={official}
          method={engine?.method}
          weights={weights}
          onWeightsChange={setScenarioWeights}
          onOpenCell={openZone}
        />
      );
      break;
    case "planting":
      content = (
        <PlantingOptimizer
          budgets={planBudgets}
          budget={activeBudget}
          onBudgetChange={setPlanBudget}
          planState={planState}
          zoneNames={zoneNames}
          onShowOnMap={showPlanOnMap}
          onShowCell={openZone}
          onNavigate={navigate}
          engineAvailable={engine ? engine.available !== false : true}
        />
      );
      break;
    case "models":
      content = <ModelsView method={engine?.method} onSectionChange={setModelSection} onNavigate={navigate} onOpenCell={openZone} zoneNames={zoneNames} />;
      break;
    case "insights":
      content = (
        <InsightsView
          insights={insights}
          assistantContext={assistantContext}
          engine={engine}
          datasets={dashboard.datasets}
          landsatMeta={landsat.metadata}
          spatial={dashboard.spatial}
          notes={dashboard.notes}
          loading={loading}
          onOpenZone={openZone}
          onExportRanking={exportZones}
          onExportCells={exportCells}
          onExportPlan={exportPlan}
          onExportSnapshot={() => downloadSnapshot(exportContext)}
          onNavigate={navigate}
        />
      );
      break;
    case "report":
      content = (
        <ReportView
          summary={dashboard.summary}
          ranking={ranking}
          engine={engine}
          environment={environment}
          freshness={freshness}
          datasets={dashboard.datasets}
          spatial={dashboard.spatial}
          zoneHistory={dashboard.historical}
          onBack={() => navigate("insights")}
        />
      );
      break;
    default:
      content = (
        <OverviewView
          summary={dashboard.summary}
          ranking={ranking}
          engine={engine}
          spatial={dashboard.spatial}
          datasets={dashboard.datasets}
          landsatMeta={landsat.metadata}
          environment={environment}
          freshness={freshness}
          insights={insights}
          loading={loading}
          dashboardError={dashboard.error}
          refreshing={live.refreshing}
          onRefresh={() => refresh(true)}
          onRetry={reload}
          onNavigate={navigate}
          onOpenZone={openZone}
          onStartTour={startTour}
          tourCompleted={tourCompleted}
        />
      );
  }

  return (
    <CopilotProvider appContext={copilotAppContext} zoneNames={zoneNames}>
      <AppShell
        view={view}
        freshness={freshness}
        refreshing={live.refreshing}
        online={online}
        onOpenSettings={() => setSettingsOpen(true)}
        onStartTour={startTour}
        exportActions={exportActions}
        satelliteLabel={satelliteLabel}
        announcement={announcement}
      >
        <ErrorBoundary label="This view" resetKey={view}>
          <Suspense fallback={<ViewFallback />}>{content}</Suspense>
        </ErrorBoundary>
        <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} onStartTour={startTour} />
        {tourStep !== null && (
          <ProductTour step={tourStep} onStepChange={setTourStep} onClose={closeTour} onNavigate={navigate} currentView={view} />
        )}
        <ErrorBoundary label="The AI Copilot">
          <Copilot />
        </ErrorBoundary>
      </AppShell>
    </CopilotProvider>
  );
}
