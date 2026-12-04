import { Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useChartPalette } from "../../context/ThemeContext";
import { usePreferences } from "../../context/PreferencesContext";
import { formatNumber } from "../../lib/numbers";
import ChartTooltip from "./ChartTooltip";

/**
 * Part B charts for the Air Quality page. Data comes reshaped from lib/air.js; nothing is computed here.
 * Every chart has one y-axis: quantities with different units are drawn as small multiples that share
 * the x-axis (and hover, through `syncId`), never on a second scale.
 */

const ugm3 = (value) => (value === null || value === undefined ? "No data" : `${formatNumber(value, 1)} µg/m³`);
const count = (unit) => (value) => (value === null || value === undefined ? "No data" : `${formatNumber(value, 0)} ${unit}`);

function useAxes(palette) {
  return {
    grid: <CartesianGrid vertical={false} stroke={palette.grid} />,
    tick: { fill: palette.text, fontSize: 12 },
    legend: <Legend verticalAlign="top" align="right" wrapperStyle={{ fontSize: 12, color: palette.text, paddingBottom: 8 }} />,
    tooltipProps: { cursor: { fill: palette.grid, fillOpacity: 0.4 }, allowEscapeViewBox: { x: false, y: true }, wrapperStyle: { zIndex: 5, pointerEvents: "none" }, isAnimationActive: false },
  };
}

/** Oct-Nov mean PM2.5 by year: model "without fire features" + "fire-feature sensitivity" stacked, observed mean as a dot. */
export function BurnSeasonChart({ rows, height = 300 }) {
  const palette = useChartPalette();
  const { reducedMotion } = usePreferences();
  const axes = useAxes(palette);
  return (
    <div className="chart-frame" style={{ height }} role="img" aria-label="October-November mean PM2.5 by year, 2018 to 2026: model estimate without fire features plus the fire-feature sensitivity, with the observed mean">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
          {axes.grid}
          <XAxis dataKey="year" tickLine={false} axisLine={{ stroke: palette.axis }} tick={axes.tick} />
          <YAxis tickLine={false} axisLine={false} width={44} tick={axes.tick} tickFormatter={(value) => formatNumber(value, 0)} />
          <Tooltip {...axes.tooltipProps} content={<ChartTooltip formatLabel={(value) => `Oct–Nov ${value}`} formatValue={ugm3} />} />
          {axes.legend}
          <Bar dataKey="withoutFires" name="Model, fire features at zero" stackId="pm" fill={palette.factors[1]} stroke={palette.surface} strokeWidth={1} isAnimationActive={!reducedMotion} />
          <Bar dataKey="fireContribution" name="Fire-feature sensitivity" stackId="pm" fill={palette.pm10} stroke={palette.surface} strokeWidth={1} radius={[4, 4, 0, 0]} isAnimationActive={!reducedMotion} />
          {/* Dots only: a zero-width line (Recharts' Scatter marks each point role="img" without a name). The stroke
              colour gives the legend its marker; strokeWidth 0 keeps the line itself invisible. */}
          <Line
            type="linear"
            dataKey="observed"
            name="Observed mean"
            stroke={palette.pm25}
            strokeWidth={0}
            legendType="circle"
            dot={{ r: 5, fill: palette.pm25, stroke: palette.surface, strokeWidth: 2 }}
            activeDot={{ r: 6, fill: palette.pm25, stroke: palette.surface }}
            isAnimationActive={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

/**
 * B4 small multiples, one unit per panel: (1) fire detections, (2) PM2.5 in µg/m³ (observed, modelled
 * fire part, observed minus fire part). `fireKey` chooses station-local or unique regional counts.
 */
export function FireTrendSmallMultiples({ rows, fireKey = "firesPerDay", fireLabel = "Fires within 200 km of each monitor (mean per station-day)", fireUnit = "per station-day", height = 190 }) {
  const palette = useChartPalette();
  const { reducedMotion } = usePreferences();
  const axes = useAxes(palette);
  return (
    <div className="small-multiples">
      <figure className="small-multiple">
        <figcaption>{fireLabel}</figcaption>
        <div className="chart-frame" style={{ height }} role="img" aria-label={`${fireLabel}, October-November 2018 to 2026`}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} syncId="air-b4" margin={{ top: 6, right: 8, left: 0, bottom: 2 }}>
              {axes.grid}
              <XAxis dataKey="year" tickLine={false} axisLine={{ stroke: palette.axis }} tick={axes.tick} />
              <YAxis tickLine={false} axisLine={false} width={52} tick={axes.tick} tickFormatter={(value) => formatNumber(value, 0)} />
              <Tooltip {...axes.tooltipProps} content={<ChartTooltip formatLabel={(value) => `Oct–Nov ${value}`} formatValue={count(fireUnit)} />} />
              <Bar dataKey={fireKey} name="Fire detections" fill={palette.pm10} radius={[4, 4, 0, 0]} isAnimationActive={!reducedMotion} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </figure>
      <figure className="small-multiple">
        <figcaption>Oct–Nov PM2.5 at the four CPCB monitors, µg/m³</figcaption>
        <div className="chart-frame" style={{ height: height + 30 }} role="img" aria-label="Observed October-November PM2.5, the modelled fire-feature sensitivity and observed minus the fire part, 2018 to 2026">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={rows} syncId="air-b4" margin={{ top: 6, right: 8, left: 0, bottom: 2 }}>
              {axes.grid}
              <XAxis dataKey="year" tickLine={false} axisLine={{ stroke: palette.axis }} tick={axes.tick} />
              <YAxis tickLine={false} axisLine={false} width={52} tick={axes.tick} tickFormatter={(value) => formatNumber(value, 0)} />
              <Tooltip {...axes.tooltipProps} cursor={{ stroke: palette.axis }} content={<ChartTooltip formatLabel={(value) => `Oct–Nov ${value}`} formatValue={ugm3} />} />
              {axes.legend}
              <Line type="linear" dataKey="observed" name="Observed" stroke={palette.pm25} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, stroke: palette.surface, fill: palette.pm25 }} isAnimationActive={!reducedMotion} />
              <Line type="linear" dataKey="otherPm25" name="Observed minus fire part" stroke={palette.factors[2]} strokeWidth={2} strokeDasharray="5 3" dot={{ r: 4, strokeWidth: 2, stroke: palette.surface, fill: palette.factors[2] }} isAnimationActive={!reducedMotion} />
              <Line type="linear" dataKey="fireContribution" name="Fire-feature sensitivity (model)" stroke={palette.pm10} strokeWidth={2} dot={{ r: 4, strokeWidth: 2, stroke: palette.surface, fill: palette.pm10 }} isAnimationActive={!reducedMotion} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </figure>
    </div>
  );
}

/** One monitor, Oct-Nov 2026 holdout: PM2.5 lines on one axis, upwind fires in a separate strip below. */
export function AirSeasonChart({ rows, station, threshold = 60, height = 300 }) {
  const palette = useChartPalette();
  const { reducedMotion } = usePreferences();
  const axes = useAxes(palette);
  return (
    <div className="small-multiples small-multiples--stack">
      <div className="chart-frame" style={{ height }} role="img" aria-label={`${station}, October-November 2026 holdout: observed daily PM2.5, model estimate, model with fire features at zero and CAMS`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows} syncId="air-season" margin={{ top: 8, right: 8, left: 0, bottom: 2 }}>
            {axes.grid}
            <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: palette.axis }} tick={axes.tick} minTickGap={28} />
            <YAxis tickLine={false} axisLine={false} width={44} tick={axes.tick} tickFormatter={(value) => formatNumber(value, 0)} />
            <Tooltip {...axes.tooltipProps} cursor={{ stroke: palette.axis }} content={<ChartTooltip formatValue={ugm3} />} />
            {axes.legend}
            <ReferenceLine y={threshold} stroke={palette.text} strokeDasharray="2 4" label={{ value: `${threshold} µg/m³`, position: "insideTopLeft", fill: palette.text, fontSize: 11 }} />
            <Line type="linear" dataKey="observed" name="Observed" stroke={palette.pm25} strokeWidth={2.5} dot={false} connectNulls={false} isAnimationActive={!reducedMotion} />
            <Line type="linear" dataKey="model" name="Model" stroke={palette.primary} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={!reducedMotion} />
            <Line type="linear" dataKey="withoutFires" name="Model, fire features at zero" stroke={palette.factors[1]} strokeWidth={2} strokeDasharray="6 3" dot={false} connectNulls={false} isAnimationActive={!reducedMotion} />
            <Line type="linear" dataKey="cams" name="CAMS" stroke={palette.text} strokeWidth={1.5} strokeDasharray="2 3" dot={false} connectNulls={false} isAnimationActive={!reducedMotion} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figure className="small-multiple">
        <figcaption>Upwind fire detections that day (count)</figcaption>
        <div className="chart-frame" style={{ height: 110 }} role="img" aria-label={`${station}: upwind fire detections per day, October-November 2026`}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} syncId="air-season" margin={{ top: 4, right: 8, left: 0, bottom: 2 }}>
              <CartesianGrid vertical={false} stroke={palette.grid} />
              <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: palette.axis }} tick={axes.tick} minTickGap={28} />
              <YAxis tickLine={false} axisLine={false} width={44} tick={axes.tick} tickFormatter={(value) => formatNumber(value, 0)} />
              <Tooltip {...axes.tooltipProps} content={<ChartTooltip formatValue={count("fires")} />} />
              <Bar dataKey="upwindFires" name="Upwind fires" fill={palette.pm10} isAnimationActive={!reducedMotion} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </figure>
    </div>
  );
}
