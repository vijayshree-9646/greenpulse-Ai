import { useId, useMemo, useState } from "react";
import { niceTicks } from "../../lib/ticks";

function fmt(value, digits) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  return Number(value).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/**
 * Horizontal bars for comparing models, zones or criteria.
 *
 * rows: [{ key, label, value, kind?: "model" | "baseline", tag?, highlight?, range?: [lo, hi], note? }]
 * Values are drawn from a zero baseline; negative values extend left of it. `reference` draws a
 * dashed line (for example the persistence baseline). Every chart has a table view.
 */
export default function HBarChart({
  title,
  subtitle,
  rows = [],
  unit = "",
  digits = 2,
  reference = null,
  labelWidth = 190,
  source,
  footnote,
  legend = true,
  format,
  emptyText = "No values to show.",
}) {
  const [mode, setMode] = useState("chart");
  const titleId = useId();
  const usable = rows.filter((row) => Number.isFinite(Number(row.value)));
  const formatter = format || ((value) => fmt(value, digits));

  const { ticks, lo, hi } = useMemo(() => {
    const values = usable.flatMap((row) => [Number(row.value), ...(row.range || []).map(Number)]).filter(Number.isFinite);
    if (reference && Number.isFinite(Number(reference.value))) values.push(Number(reference.value));
    const t = niceTicks(Math.min(...values, 0), Math.max(...values, 0));
    return { ticks: t, lo: t[0], hi: t[t.length - 1] };
  }, [usable, reference]);

  const pos = (value) => ((Number(value) - lo) / (hi - lo || 1)) * 100;
  const tickDigits = useMemo(() => {
    const step = ticks.length > 1 ? Math.abs(ticks[1] - ticks[0]) : 1;
    let d = 0;
    while (d < 6 && Math.abs(Math.round(step * 10 ** d) - step * 10 ** d) > 1e-9) d += 1;
    return d;
  }, [ticks]);
  const zero = pos(0);
  // Long labels on many ticks collide in narrow charts: then label every other tick, always including 0.
  const tickLabels = ticks.map((tick) => fmt(tick, tickDigits));
  const zeroIndex = Math.max(0, ticks.indexOf(0));
  // Four characters ("0.02") already collide on five ticks when the chart shares a row at tablet width.
  const sparse = ticks.length >= 5 && Math.max(...tickLabels.map((label) => label.length)) >= 4;
  const hasBaseline = usable.some((row) => row.kind === "baseline");
  const hasRange = usable.some((row) => row.range);

  return (
    <figure className="hbar" aria-labelledby={titleId} style={{ "--hbar-label": `${labelWidth}px` }}>
      <div className="hbar__head">
        <div>
          <figcaption className="hbar__title" id={titleId}>{title}</figcaption>
          {subtitle && <p className="hbar__subtitle">{subtitle}</p>}
        </div>
        <div className="view-toggle" role="group" aria-label={`${title}: display as`}>
          <button type="button" aria-pressed={mode === "chart"} onClick={() => setMode("chart")}>Chart</button>
          <button type="button" aria-pressed={mode === "table"} onClick={() => setMode("table")}>Table</button>
        </div>
      </div>

      {!usable.length ? (
        <p className="muted">{emptyText}</p>
      ) : mode === "table" ? (
        <div className="table-scroll">
          <table className="data-table">
            <caption className="sr-only">{title}</caption>
            <thead>
              <tr>
                <th scope="col">Item</th>
                <th scope="col" className="numeric">Value{unit ? ` (${unit})` : ""}</th>
                {hasRange && <th scope="col" className="numeric">Range</th>}
                <th scope="col">Type</th>
              </tr>
            </thead>
            <tbody>
              {usable.map((row) => (
                <tr key={row.key}>
                  <th scope="row">{row.label}</th>
                  <td className="numeric">{formatter(row.value)}</td>
                  {hasRange && <td className="numeric">{row.range ? `${formatter(row.range[0])} to ${formatter(row.range[1])}` : "—"}</td>}
                  <td>{row.tag || (row.kind === "baseline" ? "Baseline" : "Model")}{row.note ? ` · ${row.note}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <ul className="hbar__rows">
            {usable.map((row) => {
              const value = Number(row.value);
              const left = Math.min(pos(value), zero);
              const width = Math.abs(pos(value) - zero);
              const label = `${row.label}: ${formatter(value)}${unit ? ` ${unit}` : ""}${row.note ? `. ${row.note}` : ""}`;
              return (
                <li key={row.key} className={`hbar__row${row.highlight ? " is-highlight" : ""}`} title={label}>
                  <span className="hbar__label">
                    <span>{row.label}</span>
                    {row.tag && <span className="hbar__tag">{row.tag}</span>}
                  </span>
                  <span className="hbar__track" aria-hidden="true">
                    {row.range && (
                      <span className={`hbar__bar is-range${row.kind === "baseline" ? " is-baseline" : ""}`}
                        style={{ left: `${pos(Math.min(...row.range))}%`, width: `${Math.abs(pos(row.range[1]) - pos(row.range[0]))}%` }} />
                    )}
                    <span className={`hbar__bar${row.kind === "baseline" ? " is-baseline" : ""}${value < 0 ? " is-negative" : ""}`}
                      style={{ left: `${left}%`, width: `${Math.max(width, 0.4)}%` }} />
                    {lo < 0 && <span className="hbar__zero" style={{ left: `${zero}%` }} />}
                    {reference && Number.isFinite(Number(reference.value)) && (
                      <span className="hbar__ref" style={{ left: `${pos(reference.value)}%` }} />
                    )}
                  </span>
                  <span className="hbar__value">{formatter(value)}</span>
                  <span className="sr-only">{label}</span>
                </li>
              );
            })}
          </ul>
          <div className="hbar__axis" aria-hidden="true">
            <span />
            <span className="hbar__ticks">
              {ticks.map((tick, index) => (
                <span key={tick} className="hbar__tick" style={{ left: `${pos(tick)}%` }}>
                  {sparse && (index - zeroIndex) % 2 !== 0 ? "" : tickLabels[index]}
                </span>
              ))}
            </span>
            <span className="hbar__unit">{unit}</span>
          </div>
        </>
      )}

      {(legend && (hasBaseline || reference)) || source || footnote ? (
        <div className="hbar__foot">
          {legend && (hasBaseline || reference) ? (
            <ul className="hbar__legend">
              <li><span className="hbar__swatch" aria-hidden="true" />Model</li>
              {hasBaseline && <li><span className="hbar__swatch is-baseline" aria-hidden="true" />Baseline</li>}
              {reference && <li><span className="hbar__swatch is-ref" aria-hidden="true" />{reference.label}</li>}
            </ul>
          ) : <span />}
          {(source || footnote) && <span>{footnote}{footnote && source ? " · " : ""}{source && <span className="source-line">Source: {source}</span>}</span>}
        </div>
      ) : null}
    </figure>
  );
}
