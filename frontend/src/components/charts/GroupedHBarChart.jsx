import { useId, useState } from "react";
import { niceTicks } from "../../lib/ticks";

function fmt(value, digits) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) return "—";
  return Number(value).toLocaleString("en-IN", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/**
 * Horizontal grouped bars: one group per category (for example a criterion), one bar per series
 * (for example a zone). Bars start at zero. Series colour carries identity; the legend and the
 * bar labels repeat it in text, and a table view is always available.
 *
 * categories: [{ key, label }]; series: [{ key, label, color }]; value(categoryKey, seriesKey) -> number | null
 */
export default function GroupedHBarChart({ title, subtitle, categories, series, value, domain, unit = "", digits = 1, labelWidth = 150, source, footnote }) {
  const [mode, setMode] = useState("chart");
  const titleId = useId();
  const values = categories.flatMap((c) => series.map((s) => Number(value(c.key, s.key)))).filter(Number.isFinite);
  const ticks = domain ? niceTicks(domain[0], domain[1], 4) : niceTicks(Math.min(0, ...values), Math.max(0, ...values));
  const lo = ticks[0];
  const hi = ticks[ticks.length - 1];
  const pos = (v) => ((Number(v) - lo) / (hi - lo || 1)) * 100;
  const zero = pos(0);

  return (
    <figure className="hbar hbar--grouped" aria-labelledby={titleId} style={{ "--hbar-label": `${labelWidth}px` }}>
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
      <ul className="hbar__legend" aria-label="Series">
        {series.map((s) => <li key={s.key}><span className="hbar__swatch" style={{ background: s.color }} aria-hidden="true" />{s.label}</li>)}
      </ul>

      {mode === "table" ? (
        <div className="table-scroll">
          <table className="data-table">
            <caption className="sr-only">{title}</caption>
            <thead>
              <tr>
                <th scope="col">Item</th>
                {series.map((s) => <th key={s.key} scope="col" className="numeric">{s.label}{unit ? ` (${unit})` : ""}</th>)}
              </tr>
            </thead>
            <tbody>
              {categories.map((c) => (
                <tr key={c.key}>
                  <th scope="row">{c.label}</th>
                  {series.map((s) => <td key={s.key} className="numeric">{fmt(value(c.key, s.key), digits)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <>
          <ul className="hbar__groups">
            {categories.map((c) => (
              <li key={c.key} className="hbar__group">
                <span className="hbar__group-label">{c.label}</span>
                <ul className="hbar__rows">
                  {series.map((s) => {
                    const raw = value(c.key, s.key);
                    const v = Number(raw);
                    const ok = raw !== null && raw !== undefined && Number.isFinite(v);
                    const text = `${c.label}, ${s.label}: ${ok ? `${fmt(v, digits)}${unit ? ` ${unit}` : ""}` : "no data"}`;
                    return (
                      <li key={s.key} className="hbar__row" title={text}>
                        <span className="hbar__label"><span>{s.label}</span></span>
                        <span className="hbar__track" aria-hidden="true">
                          {ok && (
                            <span className={`hbar__bar${v < 0 ? " is-negative" : ""}`}
                              style={{ left: `${Math.min(pos(v), zero)}%`, width: `${Math.max(Math.abs(pos(v) - zero), 0.4)}%`, background: s.color }} />
                          )}
                        </span>
                        <span className="hbar__value">{ok ? fmt(v, digits) : "—"}</span>
                        <span className="sr-only">{text}</span>
                      </li>
                    );
                  })}
                </ul>
              </li>
            ))}
          </ul>
          <div className="hbar__axis" aria-hidden="true">
            <span />
            <span className="hbar__ticks">
              {ticks.map((tick) => <span key={tick} className="hbar__tick" style={{ left: `${pos(tick)}%` }}>{fmt(tick, 0)}</span>)}
            </span>
            <span className="hbar__unit">{unit}</span>
          </div>
        </>
      )}
      {(source || footnote) && (
        <div className="hbar__foot"><span>{footnote}{footnote && source ? " · " : ""}{source && <span className="source-line">Source: {source}</span>}</span></div>
      )}
    </figure>
  );
}
