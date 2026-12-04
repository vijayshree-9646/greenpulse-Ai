import { useRef, useState } from "react";
import { Clock3, Info, RefreshCw, WifiOff, Wind } from "lucide-react";
import { useCopilotViewContext } from "../../context/CopilotContext";
import { useAirModels } from "../../hooks/useAirModels";
import { useSectionTracking } from "../../hooks/useSectionTracking";
import { AIR_SECTIONS, DEFAULT_STATION, airViewContext } from "../../lib/air";
import { AIR_QUALITY_LABEL } from "../../lib/constants";
import { formatNumber } from "../../lib/numbers";
import { formatDateTime } from "../../lib/time";
import { Alert, EmptyState, PageHeader, Panel, SegmentedControl, Skeleton, StatTile } from "../common/Primitives";
import SectionIndex from "../common/SectionIndex";
import AirQualityChart from "../charts/AirQualityChart";
import { AtlasSection } from "../models/ModelParts";
import { DriversSection, NetworkSection, ResearchSection } from "./AirResearchSections";
import { StationSection, TreesSection, ValidationSection, WarningSection } from "./AirEvaluationSections";
import "../../styles/ml.css";
import "../../styles/air.css";

const RANGES = [
  { value: 24, label: "24H" },
  { value: 48, label: "48H" },
  { value: 168, label: "7D" },
];

/**
 * Air Quality: the flagship context page. Section A is the live modelled estimate; B–H are the saved
 * Part B research results (B1–B4). Nothing here changes the campus priority.
 */
export default function AirQualityView({
  environment,
  freshness,
  loading,
  refreshing,
  refreshError,
  online,
  onRefresh,
  plan = null,
  planStatus = "idle",
  budgets = [],
  budget = null,
  onBudgetChange,
  onNavigate,
}) {
  const [range, setRange] = useState(24);
  const [station, setStation] = useState(DEFAULT_STATION);
  const rootRef = useRef(null);
  const models = useAirModels(station);
  const { active, jump } = useSectionTracking(rootRef, models.status, "now");
  useCopilotViewContext("air", airViewContext({ range, station, section: active }));

  return (
    <div className="view view--air view--ml" ref={rootRef}>
      <PageHeader
        id="view-title"
        eyebrow="Air quality · regional context"
        title="Air quality and crop fires in Punjab"
        description="Why October and November air is bad around the campus, what the models say about crop fires, how a next-day exceedance warning performed in the past, and what new trees could deposit. Air quality never changes the campus priority."
      />

      <div className="disclaimer" role="note">
        <Info size={17} aria-hidden="true" />
        <p>
          <strong>Context, not a criterion.</strong> PM2.5 is measured and modelled for the whole region, so it cannot tell campus cells apart. Fire
          shares are model sensitivities and tree deposition is a conditional estimate; neither is a measurement of cause.
        </p>
      </div>

      <div className="models-layout">
        <SectionIndex sections={AIR_SECTIONS} active={active} onJump={jump} route="air-quality" label="Air Quality sections" />
        <div className="models-content">
          <NowSection
            environment={environment}
            freshness={freshness}
            loading={loading}
            refreshing={refreshing}
            refreshError={refreshError}
            online={online}
            onRefresh={onRefresh}
            range={range}
            setRange={setRange}
          />

          {models.status === "loading" && <Skeleton className="skeleton--chart" label="Loading the air-quality models" />}
          {models.status === "error" && (
            <Alert tone="error" title="Air-quality models unavailable">{models.error} The live estimate above still works, and the rest of GreenPulse is unaffected.</Alert>
          )}
          {models.status === "not_run" && (
            <EmptyState title="Air-quality models are not available">{models.error || "Run python -m ml.air_models in backend/."}</EmptyState>
          )}
          {models.status === "ready" && (
            <>
              <NetworkSection network={models.network} summary={models.summary} burn={models.burn} />
              <DriversSection summary={models.summary} burn={models.burn} />
              <ResearchSection trend={models.summary.fire_trend} burn={models.burn} />
              <StationSection season={models.season} station={station} setStation={setStation} />
              <WarningSection warning={models.warning} station={station} setStation={setStation} />
              <TreesSection
                fallback={models.summary.trees}
                plan={plan}
                planStatus={planStatus}
                budgets={budgets}
                budget={budget}
                onBudgetChange={onBudgetChange}
                onNavigate={onNavigate}
              />
              <ValidationSection summary={models.summary} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function NowSection({ environment, freshness, loading, refreshing, refreshError, online, onRefresh, range, setRange }) {
  const records = environment?.records || [];
  const visible = records.slice(-range);
  // When the model's PM2.5 is almost all of its PM10 the two lines overlap; say so instead of hiding it.
  const ratios = visible.map((r) => Number(r.pm2_5) / Number(r.pm10)).filter((v) => Number.isFinite(v) && v > 0).sort((a, b) => a - b);
  const medianRatio = ratios.length ? ratios[Math.floor(ratios.length / 2)] : null;
  const current = environment?.current || {};
  const averages = environment?.averages_24h || {};
  const quality = environment?.data_quality || {};
  const currentSource = current.source === "provider_current" ? "Provider current estimate" : current.source === "latest_hourly" ? "Latest hourly value" : "Unavailable";

  return (
    <AtlasSection
      id="now"
      index="A"
      title="Current regional conditions"
      lede="Modelled hourly PM2.5 and PM10 near the campus from the Open-Meteo / CAMS service. A regional model estimate, not a campus measurement and not an official AQI."
      meta={[AIR_QUALITY_LABEL, freshness.label]}
    >
      <div className="chart-toolbar">
        <p className="fine-print">Refreshes in the background; values keep their original timestamps.</p>
        <button type="button" className="button button--primary" onClick={onRefresh} disabled={refreshing || loading}>
          <RefreshCw size={16} className={refreshing ? "is-spinning" : ""} aria-hidden="true" />
          {refreshing ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      {!online && <Alert tone="warning" title="You are offline">Background refresh is paused. The last loaded values remain visible.</Alert>}
      {refreshError && (
        <Alert tone="error" title="Refresh failed">
          {refreshError} The previously loaded values are still shown with their original timestamps.
        </Alert>
      )}
      {freshness.providerError && (
        <Alert tone="warning" title={freshness.tone === "stale" ? "Provider unavailable — showing last good data" : "Provider issue"}>
          {freshness.providerError}
        </Alert>
      )}

      <Panel className="freshness-panel" aria-label="Data freshness">
        <div className={`freshness-badge freshness-badge--${freshness.tone}`}>
          {freshness.tone === "unavailable" ? <WifiOff size={16} aria-hidden="true" /> : <Clock3 size={16} aria-hidden="true" />}
          <div>
            <strong>{freshness.label}</strong>
            <span>{freshness.summary}</span>
          </div>
        </div>
        <dl className="freshness-panel__facts">
          <div><dt>Model time (latest value)</dt><dd>{freshness.modelTime || "Unavailable"}</dd></div>
          <div><dt>Last successful provider fetch</dt><dd>{freshness.fetched || "Never"}</dd></div>
          <div><dt>Checked by API</dt><dd>{formatDateTime(environment?.checked_at)}</dd></div>
          <div><dt>Effect on priority</dt><dd>None — regional context only</dd></div>
        </dl>
      </Panel>

      <section className="stat-grid stat-grid--5" aria-label="Particulate summary">
        <StatTile icon={Wind} label="Current PM2.5" loading={loading} value={formatNumber(current.pm2_5, 1)} unit="µg/m³" context={`${currentSource}${current.time ? ` · ${formatDateTime(current.time, { year: false })}` : ""}`} />
        <StatTile icon={Wind} label="Current PM10" loading={loading} value={formatNumber(current.pm10, 1)} unit="µg/m³" context={currentSource} />
        <StatTile label="24-h mean PM2.5" loading={loading} value={formatNumber(averages.pm2_5, 1)} unit="µg/m³" context={`${averages.record_count ?? 0} complete hourly records${averages.complete === false && averages.record_count ? " (partial)" : ""}`} />
        <StatTile label="24-h mean PM10" loading={loading} value={formatNumber(averages.pm10, 1)} unit="µg/m³" context={averages.window_start ? `${formatDateTime(averages.window_start, { year: false })} – ${formatDateTime(averages.window_end, { year: false })}` : "No averaging window"} />
        <StatTile label="Hourly records" loading={loading} value={String(records.length)} context={`${quality.forecast_records_excluded ?? 0} future hours excluded · ${quality.invalid_values ?? 0} invalid values`} />
      </section>

      <Panel aria-labelledby="pm-chart-title">
        <div className="chart-head">
          <div>
            <h3 id="pm-chart-title">PM2.5 and PM10 history</h3>
            <p>Hourly modelled concentrations, Asia/Kolkata time · forecast hours are excluded</p>
          </div>
          <SegmentedControl label="Chart range" value={range} onChange={setRange} options={RANGES} size="sm" />
        </div>
        {loading ? (
          <Skeleton className="skeleton--chart" label="Loading air-quality history" />
        ) : visible.length ? (
          <>
            <AirQualityChart records={visible} rangeHours={range} />
            {medianRatio !== null && medianRatio > 0.9 && (
              <p className="source-note"><Info size={14} aria-hidden="true" />The two lines nearly overlap (PM10 is dashed): in this model output PM2.5 is about {formatNumber(medianRatio * 100, 0)}% of PM10 over these hours. That is a property of the CAMS estimate, not a campus measurement.</p>
            )}
          </>
        ) : (
          <EmptyState title="No modelled history">The provider is unavailable and no cached response exists. The priority is unaffected: it does not use air quality.</EmptyState>
        )}
      </Panel>
    </AtlasSection>
  );
}
