import { useEffect, useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Info } from "lucide-react";
import { getTrendSeries, isAbortError } from "../../api";
import { useChartPalette } from "../../context/ThemeContext";
import { usePreferences } from "../../context/PreferencesContext";
import { formatNumber } from "../../lib/numbers";
import ChartTooltip from "../charts/ChartTooltip";
import TrendChart from "../charts/TrendChart";
import { Alert, Panel, SegmentedControl, Skeleton } from "../common/Primitives";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const TREND_TEXT = { "significant decline": "Significant decline", "significant increase": "Significant increase", "no significant trend": "No significant trend" };

function useSeries(kind, scope, id) {
  const [state, setState] = useState({ status: "loading", data: null, error: null, key: null });
  const key = `${kind}:${scope}:${id || ""}`;
  useEffect(() => {
    if (scope !== "campus" && !id) return undefined;
    const controller = new AbortController();
    getTrendSeries(kind, scope, scope === "campus" ? null : id, { signal: controller.signal })
      .then((data) => setState({ status: "ready", data, error: null, key }))
      .catch((error) => {
        if (!isAbortError(error)) setState({ status: "error", data: null, error: error.message, key });
      });
    return () => controller.abort();
  }, [kind, scope, id, key]);
  // A finished request for an older selection still shows as loading for the new one.
  return state.key === key ? state : { status: "loading", data: null, error: null, key };
}

function MonthlyChart({ points, ariaLabel }) {
  const palette = useChartPalette();
  const { reducedMotion } = usePreferences();
  const values = points.map((p) => p.ndvi).filter(Number.isFinite);
  // Even ticks (0.05 or 0.1 apart) with the axis ends on a tick; Recharts' own ticks come out uneven.
  const spread = Math.max(...values) - Math.min(...values) + 0.04;
  const step = spread > 0.25 ? 0.1 : 0.05;
  const lo = Math.max(-1, Math.floor((Math.min(...values) - 0.02) / step) * step);
  const hi = Math.min(1, Math.ceil((Math.max(...values) + 0.02) / step) * step);
  const januaries = points.filter((p) => p.month === 1).map((p) => p.date);
  const yTicks = Array.from({ length: Math.round((hi - lo) / step) + 1 }, (_, i) => Math.round((lo + i * step) * 100) / 100).filter((t) => t <= hi + 1e-9);
  return (
    <div className="chart-frame" style={{ height: 280 }} role="img" aria-label={ariaLabel}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 12, right: 16, left: 0, bottom: 4 }}>
          <CartesianGrid vertical={false} stroke={palette.grid} />
          <XAxis dataKey="date" ticks={januaries} tickFormatter={(value) => String(value).slice(0, 4)} tickLine={false}
            axisLine={{ stroke: palette.axis }} tick={{ fill: palette.text, fontSize: 12 }} />
          <YAxis domain={[lo, hi]} ticks={yTicks} interval={0} tickLine={false} axisLine={false} width={48} tick={{ fill: palette.text, fontSize: 12 }}
            tickFormatter={(value) => formatNumber(value, 2)} />
          <Tooltip cursor={{ stroke: palette.axis, strokeWidth: 1 }} isAnimationActive={false} wrapperStyle={{ zIndex: 5, pointerEvents: "none" }}
            content={<ChartTooltip formatLabel={(date) => { const [y, m] = String(date).split("-"); return `${MONTHS[Number(m) - 1]} ${y}`; }}
              formatValue={(value, item) => `${formatNumber(value, 3)} · ${item?.payload?.cells ?? "—"} cells`} />} />
          <Line type="linear" dataKey="ndvi" name="Monthly NDVI" stroke={palette.primary} strokeWidth={2} dot={false}
            activeDot={{ r: 4, strokeWidth: 2, stroke: palette.surface }} connectNulls={false} isAnimationActive={!reducedMotion} animationDuration={450} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function ClimatologyStrip({ climatology }) {
  if (!climatology?.length) return null;
  const max = Math.max(...climatology.map((c) => c.ndvi), 0.01);
  return (
    <figure className="climatology">
      <figcaption>Typical year: mean NDVI by calendar month, 2019–2025</figcaption>
      <ol>
        {climatology.map((c) => {
          const share = Math.max(0, c.ndvi) / max; // bars start at NDVI 0, never at the minimum
          return (
            <li key={c.month} title={`${MONTHS[c.month - 1]}: ${formatNumber(c.ndvi, 3)} (${c.years} years)`}>
              <span className="climatology__bar" style={{ height: `${Math.round(share * 64)}px` }} aria-hidden="true" />
              <span className="climatology__value num">{formatNumber(c.ndvi, 2)}</span>
              <span className="climatology__month">{MONTHS[c.month - 1]}</span>
            </li>
          );
        })}
      </ol>
    </figure>
  );
}

/**
 * Monthly Sentinel-2 NDVI (M1b input) and summer Landsat LST (M6 input) for the campus, the
 * selected zone or the selected cell. Observed values only; no model output is drawn here.
 */
export default function SeasonalPanels({ zoneId, zoneName, cellId }) {
  const [scope, setScope] = useState("campus");
  const effectiveScope = scope === "cell" && !cellId ? "zone" : scope;
  const id = effectiveScope === "zone" ? zoneId : effectiveScope === "cell" ? cellId : null;
  const monthly = useSeries("monthly", effectiveScope, id);
  const lst = useSeries("lst", effectiveScope, id);
  const lstSeries = useMemo(() => (lst.data?.series || []).map((row) => ({ year: row.year, value: row.lst_c })), [lst.data]);
  const trend = monthly.data?.trend;
  const options = [
    { value: "campus", label: "Campus" },
    { value: "zone", label: zoneName ? `Zone ${zoneId}` : "Zone", disabled: !zoneId },
    { value: "cell", label: "Cell", disabled: !cellId, title: cellId ? undefined : "Choose a cell in the 50 m cell view above" },
  ];

  return (
    <section className="seasonal" aria-labelledby="seasonal-title">
      <header className="seasonal__head">
        <div>
          <p className="eyebrow">Within the year</p>
          <h2 id="seasonal-title">Monthly greenness and summer surface heat</h2>
          <p>The annual composites above use one season. Here, every month from 2019 to 2025 and every April–June summer since 2014 for {monthly.data?.label || (effectiveScope === "campus" ? "the campus" : id)}.</p>
        </div>
        <SegmentedControl label="Area" value={effectiveScope} onChange={setScope} options={options} />
      </header>
      <div className="seasonal__grid">
        <Panel className="panel--plain">
          <div className="section-title">
            <div>
              <h3>Monthly NDVI, Sentinel-2</h3>
              <p>{effectiveScope === "campus" ? "Area-weighted mean of the 403 scored cells" : effectiveScope === "zone" ? "Area-weighted mean of the zone's scored cells" : "One 50 m cell"}; months under 50% clear sky are left out.</p>
            </div>
          </div>
          {monthly.status === "loading" && <Skeleton className="skeleton--chart" label="Loading monthly NDVI" />}
          {monthly.status === "error" && <Alert tone="error" title="Monthly NDVI unavailable">{monthly.error}</Alert>}
          {monthly.status === "ready" && !monthly.data?.available && <Alert tone="warning" title="Monthly NDVI unavailable">{monthly.data?.note}</Alert>}
          {monthly.status === "ready" && monthly.data?.available && (
            <>
              <MonthlyChart points={monthly.data.series} ariaLabel={`Monthly NDVI from ${monthly.data.series[0]?.date} to ${monthly.data.series.at(-1)?.date} for ${monthly.data.label}`} />
              {trend && (
                <p className="seasonal__trend">
                  <strong>{trend.test}:</strong>{" "}
                  {trend.trend
                    ? `${TREND_TEXT[trend.trend] || trend.trend} (Sen slope ${formatNumber(trend.sen_slope_per_year, 4, { signed: true })} NDVI per year, p = ${formatNumber(trend.p, 4)}, FDR q = ${formatNumber(trend.q_fdr, 4)}).`
                    : Object.entries(trend.counts || {}).map(([k, v]) => `${v} ${String(TREND_TEXT[k] || k).toLowerCase()}`).join(" · ")}
                </p>
              )}
              <ClimatologyStrip climatology={monthly.data.climatology} />
              <p className="source-note"><Info size={14} aria-hidden="true" />{monthly.data.caveat} Source: {monthly.data.source}.</p>
            </>
          )}
        </Panel>
        <Panel className="panel--plain">
          <div className="section-title">
            <div>
              <h3>Summer land surface temperature, Landsat</h3>
              <p>Mean April–June LST per year. Ground temperature seen from orbit, not air temperature.</p>
            </div>
          </div>
          {lst.status === "loading" && <Skeleton className="skeleton--chart" label="Loading surface temperature" />}
          {lst.status === "error" && <Alert tone="error" title="Surface temperature unavailable">{lst.error}</Alert>}
          {lst.status === "ready" && lst.data?.available && lstSeries.length > 0 && (
            <>
              <TrendChart series={[{ key: "lst", label: "Summer LST (°C)", emphasis: true, points: lstSeries }]} metric="lst" height={280}
                ariaLabel={`Summer land surface temperature by year, ${lstSeries[0].year} to ${lstSeries.at(-1).year}, for ${lst.data.label}`} />
              {lst.data.panel_association && (
                <p className="seasonal__trend">
                  <strong>Association (campus panel, M6):</strong> a summer with +0.1 NDVI in the same cell runs {formatNumber(lst.data.panel_association.lst_change_c_per_0_1_ndvi, 2, { signed: true })} °C
                  (95% CI {formatNumber(lst.data.panel_association.ci95?.[0], 2)} to {formatNumber(lst.data.panel_association.ci95?.[1], 2)}). An association, not proof that planting cools.
                </p>
              )}
              <p className="source-note"><Info size={14} aria-hidden="true" />{lst.data.caveat} Source: {lst.data.source}.</p>
            </>
          )}
          {lst.status === "ready" && !lst.data?.available && <Alert tone="warning" title="Surface temperature unavailable">{lst.data?.note}</Alert>}
        </Panel>
      </div>
    </section>
  );
}
