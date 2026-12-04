import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { useChartPalette } from "../../context/ThemeContext";
import { formatNumber } from "../../lib/numbers";

function ScatterTip({ active, payload, xLabel, yLabel, digits, describe }) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload;
  return (
    <div className="chart-tooltip">
      {describe && <strong>{describe(point)}</strong>}
      <dl>
        <div><dt>{xLabel}</dt><dd>{formatNumber(point.x, digits)}</dd></div>
        <div><dt>{yLabel}</dt><dd>{formatNumber(point.y, digits)}</dd></div>
      </dl>
    </div>
  );
}

/**
 * Scatter plot of one or more groups. `groups`: [{ key, label, points: [{x, y, ...}], color? }].
 * `identity` draws the y = x line (for predicted vs observed).
 */
export default function ScatterPlot({ groups, xLabel, yLabel, digits = 3, identity = false, height = 320, domain, ariaLabel, describe }) {
  const palette = useChartPalette();
  const all = groups.flatMap((group) => group.points);
  const values = all.flatMap((point) => [point.x, point.y]).filter(Number.isFinite);
  const grain = identity ? 10 : 20; // identity plots get round 0.1 ticks
  const lo = domain ? domain[0] : Math.floor(Math.min(...values) * grain) / grain;
  const hi = domain ? domain[1] : Math.ceil(Math.max(...values) * grain) / grain;
  const xDomain = identity ? [lo, hi] : ["auto", "auto"];
  const identityTicks = identity ? Array.from({ length: Math.round((hi - lo) / 0.1) + 1 }, (_, i) => Math.round((lo + i * 0.1) * 100) / 100).filter((t) => t <= hi + 1e-9) : undefined;
  return (
    <div className="chart-frame" style={{ height }} role="img" aria-label={ariaLabel}>
      {/* Recharts marks every point role="img" without a name; the frame above names the chart. */}
      <div aria-hidden="true" style={{ height: "100%" }}>
      <ResponsiveContainer width="100%" height="100%">
        <ScatterChart margin={{ top: 10, right: 16, bottom: 28, left: 4 }}>
          <CartesianGrid stroke={palette.grid} />
          <XAxis type="number" dataKey="x" name={xLabel} domain={xDomain} ticks={identityTicks} tickLine={false} axisLine={{ stroke: palette.axis }}
            tick={{ fill: palette.text, fontSize: 11 }} tickFormatter={(v) => formatNumber(v, 2)}
            label={{ value: xLabel, position: "insideBottom", offset: -16, fill: palette.text, fontSize: 12 }} />
          <YAxis type="number" dataKey="y" name={yLabel} domain={identity ? [lo, hi] : ["auto", "auto"]} ticks={identityTicks} tickLine={false} axisLine={false} width={52}
            tick={{ fill: palette.text, fontSize: 11 }} tickFormatter={(v) => formatNumber(v, 2)}
            label={{ value: yLabel, angle: -90, position: "insideLeft", offset: 10, fill: palette.text, fontSize: 12, style: { textAnchor: "middle" } }} />
          <ZAxis range={[22, 22]} />
          {identity && <ReferenceLine segment={[{ x: lo, y: lo }, { x: hi, y: hi }]} stroke={palette.baseline} strokeDasharray="4 4" ifOverflow="hidden" />}
          <Tooltip cursor={{ strokeDasharray: "3 3", stroke: palette.axis }} isAnimationActive={false}
            content={<ScatterTip xLabel={xLabel} yLabel={yLabel} digits={digits} describe={describe} />} />
          {groups.map((group, index) => (
            <Scatter key={group.key} name={group.label} data={group.points} fill={group.color || palette.clusters[index] || palette.primary}
              fillOpacity={0.72} stroke={palette.surface} strokeWidth={0.6} isAnimationActive={false} />
          ))}
        </ScatterChart>
      </ResponsiveContainer>
      </div>
    </div>
  );
}
