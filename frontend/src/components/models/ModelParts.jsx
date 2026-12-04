import { AlertTriangle, CheckCircle2, CircleSlash, Info } from "lucide-react";
import { mlFigureUrl } from "../../api";

/** Numbered page section with an editorial head: index, title, lede and provenance line. */
export function AtlasSection({ id, index, title, lede, meta = [], children }) {
  return (
    <section className="atlas-section" id={`section-${id}`} data-section={id} aria-labelledby={`section-${id}-title`}>
      <header className="atlas-section__head">
        <span className="atlas-section__index">{index}</span>
        <h2 id={`section-${id}-title`}>{title}</h2>
        {lede && <p className="atlas-section__lede">{lede}</p>}
        {meta.length > 0 && (
          <p className="atlas-section__meta">
            {meta.filter(Boolean).map((item) => <span key={item}>{item}</span>)}
          </p>
        )}
      </header>
      {children}
    </section>
  );
}

const VERDICT_ICON = { positive: CheckCircle2, mixed: AlertTriangle, negative: CircleSlash, info: Info };

/** One-paragraph verdict. Tone is carried by an icon and the wording, not colour alone. */
export function Verdict({ tone = "positive", label, children }) {
  const Icon = VERDICT_ICON[tone] || Info;
  const toneLabel = label || { positive: "Holds up", mixed: "Mixed result", negative: "Does not hold up", info: "Note" }[tone];
  return (
    <div className={`verdict${tone === "mixed" ? " verdict--mixed" : tone === "negative" ? " verdict--negative" : tone === "info" ? " verdict--info" : ""}`}>
      <Icon size={18} aria-hidden="true" />
      <p><strong>{toneLabel}.</strong> {children}</p>
    </div>
  );
}

/** Row of headline numbers separated by hairlines. items: [{ label, value, unit, note }] */
export function KeyFigures({ items }) {
  const shown = items.filter((item) => item && item.value !== undefined && item.value !== null && item.value !== "");
  if (!shown.length) return null;
  return (
    <dl className="keyfigs">
      {shown.map((item) => (
        <div className="keyfig" key={item.label}>
          <dt>{item.label}</dt>
          <dd className="keyfig__value">{item.value}{item.unit && <small>{item.unit}</small>}</dd>
          {item.note && <dd className="keyfig__note">{item.note}</dd>}
        </div>
      ))}
    </dl>
  );
}

/** Collapsible evidence: saved figures, raw tables and caveats live here, not on the main path. */
export function Evidence({ title, meta, children, open = false }) {
  return (
    <details className="evidence" open={open}>
      <summary>
        <span>{title}</span>
        {meta && <small>{meta}</small>}
      </summary>
      <div className="evidence__body">{children}</div>
    </details>
  );
}

/** Saved pipeline figures whose file names start with one of `prefixes`. */
export function FigureEvidence({ figures = [], prefixes, title = "Saved figures" }) {
  const chosen = figures.filter((figure) => prefixes.some((prefix) => figure.name.startsWith(prefix)));
  if (!chosen.length) return null;
  return (
    <Evidence title={title} meta={`${chosen.length} PNG · from the pipeline run`}>
      <div className="figure-strip">
        {chosen.map((figure) => (
          <figure key={figure.name}>
            <a href={mlFigureUrl(figure.name)} target="_blank" rel="noreferrer" aria-label={`Open full size: ${figure.caption}`}>
              <img src={mlFigureUrl(figure.name)} alt={figure.caption} loading="lazy" />
            </a>
            <figcaption>{figure.caption}</figcaption>
          </figure>
        ))}
      </div>
    </Evidence>
  );
}

export function Caveats({ items }) {
  const list = items.filter(Boolean);
  if (!list.length) return null;
  return (
    <ul className="caveat-list">
      {list.map((item) => <li key={item}>{item}</li>)}
    </ul>
  );
}

export function SourceLine({ children }) {
  return children ? <p className="source-line">Source: {children}</p> : null;
}
