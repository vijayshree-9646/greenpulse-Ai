import { Activity, ArrowRight, CalendarRange, Compass, Grid3X3, LandPlot, Layers, Leaf, MapPin, Map as MapIcon, RefreshCw, Satellite, Target, Wind } from "lucide-react";
import { inlineLabel, zoneLabel } from "../../lib/analysis";
import { CAMPUS, CRITERIA, DEFAULT_TOP_K } from "../../lib/constants";
import { formatNumber, formatPercent } from "../../lib/numbers";
import { topCriteria, zoneContributions } from "../../lib/priority";
import Badge from "../common/Badge";
import { Alert, PageHeader, Panel, SectionTitle, Skeleton, StatTile } from "../common/Primitives";
import CriteriaBar, { CriteriaLegend } from "../charts/CriteriaBar";
import InsightCards from "../insights/InsightCards";
import AirPreview from "./AirPreview";

const CRITERION_LABELS = new Map(CRITERIA.map((criterion) => [criterion.key, criterion.label]));

function PrioritySnapshot({ ranking, loading, onOpenZone }) {
  if (loading) return <Skeleton className="skeleton--block" label="Loading zone ranking" />;
  if (!ranking.length) return <p className="muted">The zone ranking is unavailable.</p>;
  return (
    <ol className="snapshot-list">
      {ranking.map((zone) => (
        <li key={zone.zone_id}>
          <button type="button" className="snapshot-row" onClick={() => onOpenZone(zone.zone_id)}>
            <span className="snapshot-row__rank">{zone.rank ?? "—"}</span>
            <span className="snapshot-row__name">
              <strong>{zoneLabel(zone)}</strong>
              <small>{zone.zone_id}</small>
            </span>
            <span className="snapshot-row__bar"><CriteriaBar parts={zoneContributions(zone)} total={zone.mean_priority} height="sm" decorative /></span>
            <span className="snapshot-row__class"><Badge tone="neutral">{zone.top_k_cells ?? 0} top-{DEFAULT_TOP_K}</Badge></span>
            <span className="sr-only">Open criteria breakdown</span>
          </button>
        </li>
      ))}
    </ol>
  );
}

function TopCells({ cells, loading, onOpenCell }) {
  if (loading) return <Skeleton className="skeleton--block" label="Loading top cells" />;
  if (!cells.length) return <p className="muted">Cell priorities are unavailable.</p>;
  return (
    <ol className="snapshot-list">
      {cells.map((cell) => (
        <li key={cell.cell_id}>
          <button type="button" className="snapshot-row" onClick={() => onOpenCell(cell.zone_id, cell.cell_id)}>
            <span className="snapshot-row__rank">{cell.priority_rank}</span>
            <span className="snapshot-row__name">
              <strong>{cell.cell_id}</strong>
              <small>{cell.zone_name || cell.zone_id} · {(cell.drivers || []).map((key) => inlineLabel(CRITERION_LABELS.get(key) || key)).join(", ")}</small>
            </span>
            <span className="snapshot-row__value"><strong>{formatNumber(cell.priority_score, 1)}</strong></span>
            <span className="snapshot-row__class">
              <Badge tone={cell.top_k_probability >= 0.8 ? "low" : "neutral"}>robust {formatNumber(cell.top_k_probability, 2)}</Badge>
            </span>
            <span className="sr-only">Show this cell on the map</span>
          </button>
        </li>
      ))}
    </ol>
  );
}

export default function OverviewView({
  summary,
  ranking,
  engine,
  spatial,
  datasets,
  landsatMeta,
  environment,
  freshness,
  insights,
  loading,
  dashboardError,
  refreshing,
  onRefresh,
  onRetry,
  onNavigate,
  onOpenZone,
  onStartTour,
  tourCompleted = false,
}) {
  const top = ranking[0];
  const topParts = top ? zoneContributions(top) : [];
  const topCells = (engine?.top_cells || []).slice(0, 5);
  const method = engine?.method || {};
  const engineMissing = !loading && engine && engine.available === false;
  const sentinel = datasets?.sentinel2_zone_history || {};
  const latestYear = sentinel.latest_year ?? spatial?.latest_satellite_year;
  const season = sentinel.season || spatial?.season || "seasonal";
  const cellCount = spatial?.cell_count;

  return (
    <div className="view view--overview">
      <section className="hero contour-bg" aria-labelledby="overview-title">
        <div className="hero__copy">
          <PageHeader
            id="overview-title"
            eyebrow={`${CAMPUS.name} · ${CAMPUS.city}`}
            title="Where greening helps the campus most"
            description="Summer heat, vegetation deficit, confirmed NDVI decline and built-up surfaces, weighted with AHP, rank every 50 m cell of the TIET campus. Models tested against simple baselines, and a planting optimiser, turn the ranking into decision support for ground review."
          />
          <div className="hero__meta" aria-label="Study area">
            <span><MapPin size={14} aria-hidden="true" />{CAMPUS.latitude.toFixed(3)}° N, {CAMPUS.longitude.toFixed(3)}° E</span>
            <span><Satellite size={14} aria-hidden="true" />Sentinel-2 {season} {latestYear ?? ""} · Landsat heat</span>
            <span><Grid3X3 size={14} aria-hidden="true" />{method.cells_scored ? `${method.cells_scored} scored cells at 50 m` : "50 m grid"}</span>
          </div>
          <div className="hero__actions">
            <button type="button" className="button button--primary" onClick={() => onNavigate("map")}>
              <MapIcon size={16} aria-hidden="true" /> Explore the map
            </button>
            <button type="button" className="button button--secondary" onClick={() => document.getElementById("priority-snapshot")?.scrollIntoView({ block: "start" })}>
              <Layers size={16} aria-hidden="true" /> View priorities
            </button>
            <button type="button" className="button button--ghost" onClick={onStartTour}>
              <Compass size={16} aria-hidden="true" /> {tourCompleted ? "Replay guided demo" : "Guided demo"}
            </button>
          </div>
        </div>
        <aside className="hero__focus" aria-label="Highest-priority zone">
          <p className="eyebrow">Top priority zone</p>
          {loading ? (
            <Skeleton className="skeleton--block" />
          ) : top ? (
            <>
              <div className="hero__focus-head">
                <h2>{zoneLabel(top)}</h2>
                <Badge tone="neutral">Rank 1 of {ranking.length}</Badge>
              </div>
              <p className="hero__score"><strong>{formatNumber(top.mean_priority, 2)}</strong><span>/ 100 zone priority</span></p>
              <CriteriaBar parts={topParts} total={top.mean_priority} label={zoneLabel(top)} showTotal={false} />
              <p className="hero__reason">
                Mean of {top.cells} cell priorities; {top.top_k_cells} of its cells are in the campus top {DEFAULT_TOP_K}. Main drivers:{" "}
                {topCriteria(topParts, 2).map((item) => inlineLabel(item.label)).join(" and ")}.
              </p>
              <button type="button" className="button button--link" onClick={() => onOpenZone(top.zone_id)}>
                Explain this priority <ArrowRight size={15} aria-hidden="true" />
              </button>
            </>
          ) : (
            <p className="muted">{engineMissing ? engine.note || "Decision-engine results not found." : "No zone ranking is loaded."}</p>
          )}
        </aside>
      </section>

      {dashboardError && (
        <Alert tone="error" title="The dashboard could not load" action={<button type="button" className="button button--secondary" onClick={onRetry}>Retry</button>}>
          {dashboardError} Map layers and history that loaded independently remain available.
        </Alert>
      )}
      {engineMissing && (
        <Alert tone="warning" title="Decision-engine results not found">{engine.note}</Alert>
      )}

      <section className="stat-grid" aria-label="Key indicators" data-tour="kpis">
        <StatTile icon={LandPlot} label="Campus area" loading={loading} value={formatNumber(summary?.total_area_hectares, 1)} unit="ha" context="Mapped study boundary (GEE)" />
        <StatTile icon={Leaf} label="Green cover" loading={loading} value={formatPercent(summary?.green_cover_percent)} context="Campus share, current Sentinel-2 composite" />
        <StatTile icon={Activity} label="Average NDVI" loading={loading} value={formatNumber(summary?.average_ndvi, 3)} context="Campus mean, current composite" />
        <StatTile icon={Grid3X3} label="Scored 50 m cells" loading={loading} value={method.cells_scored ? String(method.cells_scored) : "N/A"} context={cellCount ? `of ${cellCount} mapped (fragments < 1,000 m² excluded)` : "Decision-engine grid"} />
        <StatTile icon={Target} label="Top priority zone" loading={loading} value={top ? top.zone_id : "N/A"} context={top ? `${zoneLabel(top)} · ${formatNumber(top.mean_priority, 2)}` : "Awaiting ranking"} />
        <StatTile
          icon={MapPin}
          label="Highest-priority cell"
          loading={loading}
          value={topCells[0] ? formatNumber(topCells[0].priority_score, 1) : "N/A"}
          unit={topCells[0] ? "/ 100" : undefined}
          context={topCells[0] ? `${topCells[0].cell_id} · ${topCells[0].zone_name || topCells[0].zone_id}` : "Awaiting ranking"}
        />
        <StatTile
          icon={Wind}
          label="24-h PM2.5 (context)"
          loading={loading}
          value={formatNumber(environment?.averages_24h?.pm2_5, 1)}
          unit="µg/m³"
          context={freshness.hasData ? `Modelled, regional · ${freshness.label.toLowerCase()} · not in the priority` : "No modelled data"}
        />
      </section>

      <div className="overview-grid">
        <Panel className="panel--snapshot" id="priority-snapshot" aria-labelledby="snapshot-title">
          <SectionTitle
            id="snapshot-title"
            title="Zone ranking"
            description="Zone priority = area-weighted mean of its cell priorities. Bar length is the priority; colours show each criterion's weighted points."
            actions={<button type="button" className="button button--ghost button--sm" onClick={() => onNavigate("map")}>Open map <ArrowRight size={14} aria-hidden="true" /></button>}
          />
          <CriteriaLegend compact weights={method.ahp?.weights} />
          <PrioritySnapshot ranking={ranking} loading={loading} onOpenZone={onOpenZone} />
          <SectionTitle id="top-cells-title" as="h3" title="Highest-priority 50 m cells" description={`Robustness = share of 2,000 random weight draws in which the cell stays in the top ${DEFAULT_TOP_K}.`} />
          <TopCells cells={topCells} loading={loading} onOpenCell={onOpenZone} />
        </Panel>

        <div className="status-stack">
          <Panel aria-labelledby="method-status-title">
            <SectionTitle id="method-status-title" as="h3" title="Decision engine" />
            <dl className="status-list">
              <div><dt>Weights</dt><dd>AHP, consistency ratio {formatNumber(method.ahp?.consistency_ratio, 3)}</dd></div>
              <div><dt>Robustness</dt><dd>median Spearman {formatNumber(method.robustness?.median_spearman_vs_base, 3)} over {method.robustness?.monte_carlo_runs ?? "—"} draws</dd></div>
              <div><dt>Cross-check</dt><dd>TOPSIS Spearman {formatNumber(method.robustness?.topsis_spearman_vs_ahp, 3)}</dd></div>
              <div><dt>Model run</dt><dd>{method.run_at_utc ? new Date(method.run_at_utc).toLocaleDateString() : "—"}</dd></div>
            </dl>
            <button type="button" className="button button--link" onClick={() => onNavigate("models")}>
              Models &amp; Validation <ArrowRight size={14} aria-hidden="true" />
            </button>
          </Panel>
          <Panel aria-labelledby="satellite-status-title">
            <SectionTitle id="satellite-status-title" as="h3" title="Satellite analysis" />
            <dl className="status-list">
              <div><dt>Sentinel-2 zone series</dt><dd>{sentinel.baseline_year && sentinel.latest_year ? `${sentinel.baseline_year}–${sentinel.latest_year}` : "Unavailable"} <Badge tone="neutral">{season}</Badge></dd></div>
              <div><dt>Latest satellite season</dt><dd><CalendarRange size={14} aria-hidden="true" /> {season} {latestYear ?? "—"}</dd></div>
              <div><dt>Landsat context</dt><dd>{landsatMeta?.baseline_year ? `${landsatMeta.baseline_year}–${landsatMeta.latest_year} (annual, separate)` : "Not loaded"}</dd></div>
              <div><dt>Spatial grid</dt><dd>{cellCount ? `${cellCount} mapped cells` : "Not loaded"}</dd></div>
            </dl>
          </Panel>
          <Panel aria-labelledby="air-status-title">
            <SectionTitle
              id="air-status-title"
              as="h3"
              title="Modelled air quality"
              actions={
                <button type="button" className="icon-button" onClick={onRefresh} disabled={refreshing || loading} aria-label="Refresh modelled air quality" title="Refresh">
                  <RefreshCw size={16} className={refreshing ? "is-spinning" : ""} aria-hidden="true" />
                </button>
              }
            />
            <dl className="status-list">
              <div><dt>Status</dt><dd><span className={`status-dot status-dot--${freshness.tone}`} aria-hidden="true" />{freshness.label}</dd></div>
              <div><dt>Model time</dt><dd>{freshness.modelTime || "Unavailable"}</dd></div>
              <div><dt>Last provider fetch</dt><dd>{freshness.fetchedRelative || "Never"}</dd></div>
              <div><dt>24-h PM2.5 / PM10</dt><dd>{formatNumber(environment?.averages_24h?.pm2_5, 1)} / {formatNumber(environment?.averages_24h?.pm10, 1)} µg/m³</dd></div>
            </dl>
            {freshness.refreshError && (
              <p className="inline-error" role="alert">Refresh failed: {freshness.refreshError} The values above are from the last successful load.</p>
            )}
            <p className="fine-print">Modelled estimates near TIET campus, not campus sensor readings. Regional context only: PM does not affect priority.</p>
            <AirPreview onNavigate={onNavigate} />
          </Panel>
        </div>
      </div>

      <Panel aria-labelledby="quick-insights-title">
        <SectionTitle
          id="quick-insights-title"
          title="Quick insights"
          description="Derived directly from the decision engine and loaded datasets; each card names its source fields."
          actions={<button type="button" className="button button--ghost button--sm" onClick={() => onNavigate("insights")}>All insights <ArrowRight size={14} aria-hidden="true" /></button>}
        />
        <InsightCards insights={insights.slice(0, 4)} loading={loading} onOpenZone={onOpenZone} />
      </Panel>
    </div>
  );
}
