import { useId, useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Download, FlaskConical, Minus, RotateCcw } from "lucide-react";
import { useChartPalette } from "../../context/ThemeContext";
import { CRITERIA } from "../../lib/constants";
import { dateStamp, downloadText, safeFilename, toCsv } from "../../lib/csv";
import { formatNumber } from "../../lib/numbers";
import { MAX_WEIGHT, sanitizeWeight, scenarioCells, scenarioMatchesOfficial, simulateScenario, weightsToPercent } from "../../lib/scenario";
import { Alert, EmptyState, PageHeader, Panel, SectionTitle, StatTile } from "../common/Primitives";
import "../../styles/ml.css";

export const SCENARIO_LABEL = "Hypothetical scenario — not the official AHP ranking";

function WeightControl({ criterion, color, value, effective, official, onChange }) {
  const id = useId();
  const [draft, setDraft] = useState(null);
  const commit = (raw) => {
    const sanitized = sanitizeWeight(raw);
    setDraft(null);
    if (sanitized !== null) onChange(Math.round(sanitized * 10) / 10);
  };
  return (
    <div className="weight-control">
      <div className="weight-control__head">
        <label htmlFor={id}>
          <i style={{ backgroundColor: color }} aria-hidden="true" />
          {criterion.label}
        </label>
        <span className="weight-control__effective" title="Effective weight after normalisation">{effective === null ? "—" : `${formatNumber(effective * 100, 1)}%`}</span>
      </div>
      <div className="weight-control__inputs">
        <input
          id={id}
          type="range"
          min="0"
          max={MAX_WEIGHT}
          step="0.1"
          value={value}
          onChange={(event) => onChange(Number(event.target.value))}
          aria-describedby={`${id}-hint`}
          aria-valuetext={`raw weight ${value}${effective === null ? "" : `, ${formatNumber(effective * 100, 1)}% effective`}`}
        />
        <input
          className="input input--number"
          type="number"
          min="0"
          max={MAX_WEIGHT}
          step="0.1"
          inputMode="decimal"
          aria-label={`${criterion.label} raw weight`}
          value={draft ?? value}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={(event) => commit(event.target.value)}
          onKeyDown={(event) => event.key === "Enter" && commit(event.currentTarget.value)}
        />
      </div>
      <small id={`${id}-hint`} className="muted">
        {criterion.description} Official {official === null ? "—" : `${formatNumber(official * 100, 1)}%`}.
      </small>
    </div>
  );
}

function RankChange({ change }) {
  if (!change) return <span className="rank-change rank-change--same"><Minus size={13} aria-hidden="true" />No change</span>;
  const up = change > 0;
  const Icon = up ? ArrowUp : ArrowDown;
  return (
    <span className={`rank-change rank-change--${up ? "up" : "down"}`}>
      <Icon size={13} aria-hidden="true" />
      {up ? "Up" : "Down"} {Math.abs(change)}
    </span>
  );
}

export default function ScenarioLab({
  cellFeatures,
  officialWeights,
  method,
  weights,
  onWeightsChange,
  onOpenCell,
}) {
  const palette = useChartPalette();
  const rows = useMemo(() => scenarioCells(cellFeatures), [cellFeatures]);
  const topK = method?.top_k || 40;
  const result = useMemo(() => simulateScenario(rows, weights, officialWeights, { topK }), [rows, weights, officialWeights, topK]);
  const officialPercent = useMemo(() => (officialWeights ? weightsToPercent(officialWeights) : null), [officialWeights]);
  const isOfficial = scenarioMatchesOfficial(weights, officialWeights);
  const zoneMoves = result.zones.filter((zone) => zone.rankChange !== 0).length;
  const maxMean = Math.max(1, ...result.zones.map((zone) => Math.max(zone.officialMean, zone.scenarioMean)));

  const setWeight = (key, value) => onWeightsChange({ ...weights, [key]: value });
  const reset = () => officialPercent && onWeightsChange(officialPercent);
  const equal = () => onWeightsChange(Object.fromEntries(CRITERIA.map((criterion) => [criterion.key, 25])));

  const exportCsv = () => {
    const csv = toCsv({
      metadata: [
        ["GreenPulse AI", SCENARIO_LABEL],
        ["Raw weights", CRITERIA.map((criterion) => `${criterion.key}=${weights[criterion.key]}`).join("; ")],
        ["Effective weights", result.effective ? CRITERIA.map((criterion) => `${criterion.key}=${formatNumber(result.effective[criterion.key] * 100, 1)}%`).join("; ") : "invalid"],
        ["Official AHP weights", officialWeights ? CRITERIA.map((criterion) => `${criterion.key}=${formatNumber(officialWeights[criterion.key] * 100, 1)}%`).join("; ") : "unavailable"],
        [`Top-${result.topK} overlap with official`, `${result.overlap ?? "—"} of ${result.topK}`],
        ["Spearman vs official", formatNumber(result.spearman, 4)],
        ["Exported", new Date().toISOString()],
        ["Note", "Sensitivity analysis only. Priority = sum of weight x criterion score (0-100) per 50 m cell; zone value = area-weighted mean."],
      ],
      columns: [
        { key: "result_type", label: "result_type", value: () => "hypothetical scenario" },
        { key: "scenarioRank", label: "scenario_rank" },
        { key: "officialRank", label: "official_rank" },
        { key: "cell_id", label: "cell_id" },
        { key: "zone_id", label: "zone_id" },
        { key: "scenarioScore", label: "scenario_priority", value: (row) => Math.round(row.scenarioScore * 100) / 100 },
        { key: "officialScore", label: "official_priority", value: (row) => Math.round(row.officialScore * 100) / 100 },
        { key: "rankChange", label: "rank_change (positive = moved up)" },
        { key: "inScenarioTop", label: `in_scenario_top_${result.topK}` },
        { key: "inOfficialTop", label: `in_official_top_${result.topK}` },
      ],
      rows: result.cells,
    });
    downloadText(safeFilename(`greenpulse-hypothetical-scenario-${dateStamp()}`), csv);
  };

  const summary = !result.valid
    ? ""
    : isOfficial
      ? "These are the official AHP weights, so the scenario reproduces the official ranking."
      : `${result.overlap} of the official top ${result.topK} cells stay in the top ${result.topK}; ${zoneMoves ? `${zoneMoves} zone${zoneMoves > 1 ? "s" : ""} change rank` : "the zone order is unchanged"}.`;

  return (
    <div className="view view--scenario">
      <PageHeader
        id="view-title"
        eyebrow="Scenario Lab"
        title="What-if criterion weights"
        description="Change the four AHP criterion weights to see how sensitive the cell and zone ranking is. Tree budgets and planting sites are in the Planting Optimizer."
        actions={<button type="button" className="button button--secondary" onClick={exportCsv} disabled={!result.valid || !result.cells.length}><Download size={15} aria-hidden="true" /> Export scenario</button>}
      />

      <div className="experimental-banner" role="note">
        <FlaskConical size={18} aria-hidden="true" />
        <div>
          <strong>{SCENARIO_LABEL}</strong>
          <p>Your browser re-weights the 403 scored cells: priority = Σ weight × criterion score. The official ranking and planting plans never change. Scenarios are kept only for this session.</p>
        </div>
      </div>

      <div className="scenario-layout">
        <Panel aria-labelledby="weights-title" data-tour="scenario-weights">
          <SectionTitle id="weights-title" title="Criterion weights" description="Raw weights (0–100) are normalised so the effective weights always total 100%." />
          <div className="weight-presets" role="group" aria-label="Weight presets">
            <button type="button" className="button button--secondary button--sm" onClick={reset} disabled={isOfficial || !officialPercent}>
              <RotateCcw size={14} aria-hidden="true" /> Reset to official AHP weights
            </button>
            <button type="button" className="button button--ghost button--sm" onClick={equal}>Equal weights</button>
          </div>
          <div className="weight-list">
            {CRITERIA.map((criterion, index) => (
              <WeightControl
                key={criterion.key}
                criterion={criterion}
                color={palette.factors[index]}
                value={weights[criterion.key] ?? 0}
                effective={result.effective ? result.effective[criterion.key] : null}
                official={officialWeights ? officialWeights[criterion.key] : null}
                onChange={(value) => setWeight(criterion.key, value)}
              />
            ))}
          </div>
          <p className={`weight-total${result.valid ? "" : " is-invalid"}`} aria-live="polite">
            Raw total <strong>{formatNumber(result.total, 1)}</strong> → effective total <strong>{result.valid ? "100%" : "—"}</strong>
            {isOfficial && <span className="badge badge--low">Official weights</span>}
          </p>
          <p className="fine-print">
            Official AHP weights: {officialPercent ? CRITERIA.map((criterion) => `${criterion.label} ${formatNumber(officialPercent[criterion.key], 1)}%`).join(" · ") : "unavailable"}
            {method?.ahp?.consistency_ratio !== undefined ? ` (consistency ratio ${formatNumber(method.ahp.consistency_ratio, 4)}).` : "."}
          </p>
        </Panel>

        <Panel aria-labelledby="scenario-results-title" className="scenario-results">
          <SectionTitle id="scenario-results-title" title="Hypothetical vs official ranking" description={summary} />
          {!officialWeights ? (
            <EmptyState title="Official weights unavailable">The decision-engine results have not loaded.</EmptyState>
          ) : !result.valid ? (
            <Alert tone="error" title="No valid scenario">Set at least one weight above zero. Weights must be finite numbers between 0 and 100.</Alert>
          ) : !result.cells.length ? (
            <EmptyState title="No scored cells">Scenario analysis needs the 50 m cell priorities.</EmptyState>
          ) : (
            <>
              <div className="stat-grid stat-grid--3">
                <StatTile label={`Top-${result.topK} overlap`} value={`${result.overlap} / ${result.topK}`} context={`Jaccard ${formatNumber(result.jaccard, 2)}`} />
                <StatTile label="Rank agreement" value={formatNumber(result.spearman, 3)} context="Spearman, all cells vs official" />
                <StatTile label="Cells entering the top" value={String(result.entered.length)} context={`${result.left.length} official top-${result.topK} cells drop out`} />
              </div>
              <div className="table-scroll" tabIndex={0} role="region" aria-label="Scenario zone results">
                <table className="data-table scenario-table">
                  <caption className="sr-only">{SCENARIO_LABEL}. Official and scenario zone priority and rank.</caption>
                  <thead>
                    <tr>
                      <th scope="col" className="num">Rank</th>
                      <th scope="col">Zone</th>
                      <th scope="col" className="col-bar">Official → scenario priority</th>
                      <th scope="col" className="num">Top-{result.topK} cells</th>
                      <th scope="col">vs official</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.zones.map((zone) => (
                      <tr key={zone.zone_id} className={zone.rankChange ? "is-changed" : undefined}>
                        <td className="num"><span className="rank">{zone.scenarioRank}</span></td>
                        <th scope="row">{zone.zone_name}<small className="row-meta">Official #{zone.officialRank}</small></th>
                        <td className="col-bar">
                          <div className="dual-bar" aria-hidden="true">
                            <span className="dual-bar__official" style={{ width: `${(zone.officialMean / maxMean) * 100}%` }} />
                            <span className="dual-bar__scenario" style={{ width: `${(zone.scenarioMean / maxMean) * 100}%` }} />
                          </div>
                          <span className="dual-bar__values">{formatNumber(zone.officialMean, 2)} → <strong>{formatNumber(zone.scenarioMean, 2)}</strong></span>
                        </td>
                        <td className="num">{zone.officialTopK} → <strong>{zone.scenarioTopK}</strong></td>
                        <td><RankChange change={zone.rankChange} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ul className="chart-key" aria-label="Bar key">
                <li><i className="chart-key__swatch chart-key__swatch--official" aria-hidden="true" />Official priority</li>
                <li><i className="chart-key__swatch chart-key__swatch--scenario" aria-hidden="true" />Scenario priority</li>
              </ul>
              <SectionTitle as="h3" title="Top 10 cells under this scenario" />
              <ol className="scenario-cells">
                {result.topCells.map((cell) => (
                  <li key={cell.cell_id}>
                    <button type="button" className="link-button" onClick={() => onOpenCell(cell.zone_id, cell.cell_id)}>
                      #{cell.scenarioRank} {cell.cell_id}
                    </button>
                    <span className="muted"> {cell.zone_id} · {formatNumber(cell.scenarioScore, 1)} · official #{cell.officialRank}</span>
                    {" "}<RankChange change={cell.rankChange} />
                  </li>
                ))}
              </ol>
            </>
          )}
        </Panel>
      </div>

      <aside className="handoff" aria-label="Next step">
        <div>
          <p className="eyebrow">Planning · next step</p>
          <h2>Turn priorities into a planting plan</h2>
          <p>The Planting Optimizer places a tree budget on the official priorities, with a zone cap and a minimum site size, and compares the result with simpler ways of choosing sites.</p>
        </div>
        <a className="button button--primary" href="#/planting">Open the Planting Optimizer</a>
      </aside>
    </div>
  );
}
