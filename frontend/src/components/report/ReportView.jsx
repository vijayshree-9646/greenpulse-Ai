import { ArrowLeft, Printer } from "lucide-react";
import { buildSeries, inlineLabel, summarizeSeries, zoneLabel } from "../../lib/analysis";
import { AIR_QUALITY_LABEL, CAMPUS, CRITERIA, DEFAULT_TOP_K, engineWeights } from "../../lib/constants";
import { EXPORT_DISCLAIMER } from "../../lib/csv";
import { formatNumber, formatPercent } from "../../lib/numbers";
import { topCriteria, zoneContributions } from "../../lib/priority";
import { formatDateTime } from "../../lib/time";

export default function ReportView({ summary, ranking, engine, environment, freshness, datasets, spatial, zoneHistory, onBack }) {
  const weights = engineWeights(engine);
  const method = engine?.method || {};
  const plan = engine?.plan || {};
  const topCells = (engine?.top_cells || []).slice(0, 10);
  const sentinel = datasets?.sentinel2_zone_history || {};
  const top = ranking[0];

  return (
    <article className="view report" aria-labelledby="report-title">
      <div className="report__toolbar no-print">
        <button type="button" className="button button--ghost" onClick={onBack}><ArrowLeft size={15} aria-hidden="true" /> Back to insights</button>
        <button type="button" className="button button--primary" onClick={() => window.print()}><Printer size={15} aria-hidden="true" /> Print or save as PDF</button>
      </div>

      <header className="report__header">
        <p className="eyebrow">GreenPulse AI · environmental decision-support summary</p>
        <h1 id="report-title" tabIndex={-1}>{CAMPUS.name} campus</h1>
        <p>{CAMPUS.city} · {CAMPUS.latitude}° N, {CAMPUS.longitude}° E · generated {formatDateTime(new Date())}</p>
        <p className="report__disclaimer">{EXPORT_DISCLAIMER}</p>
      </header>

      <section className="report__section">
        <h2>Key indicators</h2>
        <dl className="report__kpis">
          <div><dt>Campus area</dt><dd>{formatNumber(summary?.total_area_hectares, 1)} ha</dd></div>
          <div><dt>Green cover</dt><dd>{formatPercent(summary?.green_cover_percent)}</dd></div>
          <div><dt>Average NDVI</dt><dd>{formatNumber(summary?.average_ndvi, 3)}</dd></div>
          <div><dt>Zones / scored 50 m cells</dt><dd>{ranking.length} / {method.cells_scored ?? "N/A"} (of {spatial?.cell_count ?? "N/A"} mapped)</dd></div>
          <div><dt>Sentinel-2 series</dt><dd>{sentinel.baseline_year && sentinel.latest_year ? `${sentinel.baseline_year}–${sentinel.latest_year}${sentinel.season ? ` (${sentinel.season})` : ""}` : "Unavailable"}</dd></div>
          <div><dt>AHP consistency ratio</dt><dd>{formatNumber(method.ahp?.consistency_ratio, 4)}</dd></div>
        </dl>
      </section>

      <section className="report__section">
        <h2>Zone priority ranking</h2>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Zone ranking table">
          <table className="data-table report__table">
            <thead>
              <tr>
                <th scope="col" className="num">Rank</th>
                <th scope="col">Zone</th>
                <th scope="col" className="num">Priority</th>
                {CRITERIA.map((criterion) => <th scope="col" className="num" key={criterion.key}>{criterion.short} ({weights ? formatNumber(weights[criterion.key] * 100, 1) : "—"}%)</th>)}
                <th scope="col" className="num">Top-{DEFAULT_TOP_K} cells</th>
              </tr>
            </thead>
            <tbody>
              {ranking.map((zone) => {
                const points = new Map((zone.contributions || []).map((item) => [item.key, item.points]));
                return (
                  <tr key={zone.zone_id}>
                    <td className="num">{zone.rank ?? "—"}</td>
                    <th scope="row">{zoneLabel(zone)}</th>
                    <td className="num"><strong>{formatNumber(zone.mean_priority, 2)}</strong></td>
                    {CRITERIA.map((criterion) => <td className="num" key={criterion.key}>{formatNumber(points.get(criterion.key), 2)}</td>)}
                    <td className="num">{zone.top_k_cells ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="report__note">
          Criterion columns show weighted points; zone priority is the area-weighted mean of its cell priorities.{" "}
          {top ? `${zoneLabel(top)} ranks first, driven mainly by ${topCriteria(zoneContributions(top), 2).map((item) => inlineLabel(item.label)).join(" and ")}.` : ""}
        </p>
      </section>

      <section className="report__section">
        <h2>Highest-priority 50 m cells</h2>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Top cells table">
          <table className="data-table report__table">
            <thead>
              <tr><th scope="col" className="num">Rank</th><th scope="col">Cell</th><th scope="col">Zone</th><th scope="col" className="num">Priority</th><th scope="col" className="num">Robustness</th><th scope="col" className="num">Trees (default plan)</th></tr>
            </thead>
            <tbody>
              {topCells.map((cell) => (
                <tr key={cell.cell_id}>
                  <td className="num">{cell.priority_rank}</td>
                  <th scope="row">{cell.cell_id}</th>
                  <td>{cell.zone_name || cell.zone_id}</td>
                  <td className="num">{formatNumber(cell.priority_score, 1)}</td>
                  <td className="num">{formatNumber(cell.top_k_probability, 2)}</td>
                  <td className="num">{formatNumber(cell.planned_trees, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="report__note">Robustness = share of {method.robustness?.monte_carlo_runs ?? 2000} random weight draws in which the cell stays in the top {DEFAULT_TOP_K}.</p>
      </section>

      <section className="report__section">
        <h2>Default planting plan ({plan.default_budget ?? "—"} trees)</h2>
        <ul>
          <li>{plan.trees ?? "—"} trees at {plan.sites ?? "—"} sites; mean cooling in planted cells {formatNumber(plan.mean_cooling_in_planted_cells_c, 2, { suffix: " °C", signed: true })}.</li>
          <li>Trees by zone: {Object.entries(plan.trees_by_zone || {}).map(([zone, trees]) => `${zone} ${trees}`).join(", ") || "—"}.</li>
          <li>
            {formatNumber(plan.gain_over_greedy_pct, 1, { signed: true, suffix: "%" })} priority-weighted cooling compared with planting the highest-priority cells first under the same constraints
            {plan.gain_over_greedy_benefit_pct !== undefined ? `, ${formatNumber(plan.gain_over_greedy_benefit_pct, 1, { signed: true, suffix: "%" })} compared with greedy by benefit per tree` : ""}.
            {" "}The run's original greedy baseline ignored the 40% zone cap and is kept only as a reference.
          </li>
          <li>{plan.caveat || "Cooling is an association from satellite data."} Decision support for ground review, not verified planting sites.</li>
        </ul>
      </section>

      <section className="report__section">
        <h2>Vegetation change (Sentinel-2{sentinel.season ? `, ${sentinel.season}` : ""})</h2>
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Vegetation change table">
          <table className="data-table report__table">
            <thead>
              <tr><th scope="col">Zone</th><th scope="col" className="num">Baseline NDVI</th><th scope="col" className="num">Latest NDVI</th><th scope="col" className="num">Change</th><th scope="col">Status</th><th scope="col" className="num">Confirmed-decline cells</th></tr>
            </thead>
            <tbody>
              {ranking.map((zone) => {
                const trend = summarizeSeries(buildSeries(zoneHistory, { idField: "zone_id", id: zone.zone_id, field: "mean_ndvi" }), "ndvi");
                return (
                  <tr key={zone.zone_id}>
                    <th scope="row">{zoneLabel(zone)}</th>
                    <td className="num">{formatNumber(trend.baseline, 3)} ({trend.baselineYear})</td>
                    <td className="num">{formatNumber(trend.latest, 3)} ({trend.latestYear})</td>
                    <td className="num">{formatNumber(trend.change, 3, { signed: true })}</td>
                    <td>{trend.status}</td>
                    <td className="num">{zone.confirmed_decline_cells ?? "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="report__section">
        <h2>Modelled air quality (context)</h2>
        <p>{AIR_QUALITY_LABEL} It does not affect priority.</p>
        <ul>
          <li>Status: {freshness.label}. Model time: {freshness.modelTime || "unavailable"}. Last provider fetch: {freshness.fetched || "never"}.</li>
          <li>24-hour mean PM2.5 {formatNumber(environment?.averages_24h?.pm2_5, 1)} µg/m³ and PM10 {formatNumber(environment?.averages_24h?.pm10, 1)} µg/m³ ({environment?.averages_24h?.record_count ?? 0} records).</li>
        </ul>
      </section>

      <section className="report__section">
        <h2>Method and limitations</h2>
        <ul>
          <li>Cell priority = {weights ? CRITERIA.map((criterion) => `${formatNumber(weights[criterion.key], 4)} × ${criterion.label}`).join(" + ") : "unavailable"} (each criterion 0–100; AHP weights).</li>
          <li>Robustness: median Spearman {formatNumber(method.robustness?.median_spearman_vs_base, 3)} over random weights; TOPSIS cross-check {formatNumber(method.robustness?.topsis_spearman_vs_ahp, 3)}.</li>
          <li>Summer heat is Landsat land surface temperature (100 m, smoothed to 50 m), not air temperature. Cooling is an association, not a controlled experiment.</li>
          <li>Planting plans are decision support and need ground review. Grid fragments under 1,000 m² are not scored. No causal claims are made.</li>
        </ul>
      </section>
    </article>
  );
}
