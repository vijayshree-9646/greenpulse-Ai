import { MapPin } from "lucide-react";
import { formatNumber } from "../../lib/numbers";
import { useChartPalette } from "../../context/ThemeContext";
import HBarChart from "../charts/HBarChart";
import ScatterPlot from "../charts/ScatterPlot";
import { AtlasSection, Caveats, Evidence, FigureEvidence, KeyFigures, SourceLine, Verdict } from "./ModelParts";

const TREND_ORDER = [
  ["significant decline", "Significant decline"],
  ["significant increase", "Significant increase"],
  ["no significant trend", "No significant trend"],
];
const n = (value, digits = 0) => formatNumber(value, digits);

function trendRows(counts = {}) {
  return TREND_ORDER.map(([key, label]) => ({ key, label, value: counts[key] ?? null, highlight: key === "significant decline" }));
}

/* ------------------------------------------------------------- M0 + M1 + M1b */
export function TrendSection({ index, audit, trends, figures }) {
  if (!trends?.available) return null;
  const annual = trends.annual || {};
  const monthly = trends.monthly;
  const field = annual.field_significance?.decline || {};
  const robust = monthly?.robustness || {};
  return (
    <AtlasSection
      id="trends"
      index={index}
      title="Is the campus losing vegetation?"
      lede="Every 50 m cell gets a Mann-Kendall trend test on its yearly October–December Sentinel-2 NDVI (2018–2025), a seasonal Kendall test on its monthly NDVI (2019–2025), and a cross-check against Landsat. A significant trend is a statistical flag for ground review, not confirmed damage."
      meta={[`${audit?.cells_included ?? 403} scored cells`, `${audit?.fragments_excluded ?? "—"} fragments under ${audit?.min_area_m2 ?? 1000} m² excluded`, "M0 audit · M1 · M1b"]}
    >
      <KeyFigures items={[
        { label: "Annual declines", value: n(annual.counts?.["significant decline"]), unit: "cells", note: `p < 0.05; about ${n(field.expected_by_chance, 1)} expected by chance alone` },
        { label: "After FDR correction", value: n(annual.fdr_decline), unit: "cells", note: "No single cell's annual decline survives Benjamini–Hochberg" },
        { label: "Endpoint method", value: n(annual.endpoint_decline_cells), unit: "cells", note: `A 2018→2025 difference flags these; ${n(annual.endpoint_flags_confirmed_by_mk)} are confirmed by the trend test` },
        { label: "Landsat agreement", value: `r = ${formatNumber(annual.sensor_agreement?.pearson_r, 2)}`, note: `Per-cell trend slopes of two independent satellites; same sign in ${n((annual.sensor_agreement?.slope_sign_agreement ?? 0) * 100)}% of cells` },
      ]} />
      <div className="two-up">
        <HBarChart title="Annual trend, 2018–2025" subtitle="Mann-Kendall test on each cell's October–December Sentinel-2 NDVI" rows={trendRows(annual.counts)}
          unit="cells" digits={0} labelWidth={170} source="cell_trends.csv" legend={false} />
        {monthly && (
          <HBarChart title="Monthly trend, 2019–2025" subtitle="Seasonal Kendall test on 84 monthly composites per cell" rows={trendRows(monthly.counts)}
            unit="cells" digits={0} labelWidth={170} source="cell_monthly_trends.csv" legend={false} />
        )}
      </div>
      <Verdict tone="mixed">
        More cells decline than chance would produce (binomial p = {formatNumber(field.binomial_p, 7)}), so a campus-wide signal is real, but
        no individual cell passes the false-discovery correction on the annual series. The monthly test finds many more declines, yet only
        {" "}{n(robust.pre_2024_only_2019_2023?.decline)} remain when 2024 and 2025 are left out: the drop is concentrated in recent years.
      </Verdict>
      <Evidence title="Robustness of the monthly test" meta="M1b variants">
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Monthly trend robustness">
          <table className="data-table data-table--compact">
            <caption className="sr-only">Seasonal Kendall decline and increase counts under three variants</caption>
            <thead><tr><th scope="col">Variant</th><th scope="col" className="num">Declining cells</th><th scope="col" className="num">Increasing cells</th></tr></thead>
            <tbody>
              <tr><th scope="row">Monthly NDVI, 2019–2025</th><td className="num">{n(monthly?.counts?.["significant decline"])}</td><td className="num">{n(monthly?.counts?.["significant increase"])}</td></tr>
              <tr><th scope="row">Relative to the campus mean each month</th><td className="num">{n(robust.relative_to_campus_month_mean?.decline)}</td><td className="num">{n(robust.relative_to_campus_month_mean?.increase)}</td></tr>
              <tr><th scope="row">2019–2023 only (before 2024)</th><td className="num">{n(robust.pre_2024_only_2019_2023?.decline)}</td><td className="num">{n(robust.pre_2024_only_2019_2023?.increase)}</td></tr>
            </tbody>
          </table>
        </div>
        <Caveats items={[robust.note, "Months are treated as independent, so serial correlation can overstate significance.", "Trend tests describe change; they do not identify a cause."]} />
      </Evidence>
      <FigureEvidence figures={figures} prefixes={["01_", "02_", "03_", "04_", "12_"]} />
    </AtlasSection>
  );
}

/* ------------------------------------------------------------- M4 forecast */
function forecastRows(target, field) {
  const models = (target.models || []).map((m) => ({ key: m.key, label: m.name, value: m[field], highlight: m.key === target.best_model, tag: m.key === target.best_model ? "selected" : undefined }));
  const baselines = (target.baselines || []).map((b) => ({ key: b.key, label: b.name, value: b[field], kind: "baseline", tag: "baseline" }));
  return [...models, ...baselines];
}

export function ForecastSection({ index, forecast, figures, onOpenCell }) {
  const palette = useChartPalette();
  if (!forecast?.available) return null;
  const absolute = forecast.targets?.absolute;
  const relative = forecast.targets?.relative;
  if (!absolute) return null;
  const persistence = absolute.baselines?.find((b) => b.key === "persistence");
  const histMean = absolute.baselines?.find((b) => b.key === "historical_mean");
  const best = absolute.models?.find((m) => m.key === absolute.best_model);
  const ciRows = (absolute.models || []).map((m) => ({ key: m.key, label: m.name, value: m.mae_difference_vs_persistence, range: m.ci95?.length === 2 ? m.ci95 : undefined,
    highlight: m.key === absolute.best_model, note: m.beats_persistence_95 ? "better than persistence (95% CI excludes 0)" : "not distinguishable from persistence" }));
  const relBest = relative?.models?.find((m) => m.key === relative.best_model);
  const winners = (absolute.models || []).filter((m) => m.beats_persistence_95).length;
  const relWorse = (relative?.models || []).filter((m) => m.worse_than_persistence_95).length;
  const relCount = (relative?.models || []).length;
  const histBeatsAll = histMean && (absolute.models || []).every((m) => Number(m.validation_2024_mae) > Number(histMean.validation_2024_mae));
  const points = forecast.predictions_2025?.points || [];
  const strict = absolute.spatial_holdout_reselected;
  const spatial = strict || absolute.spatial_holdout || {};
  const relStrict = relative?.spatial_holdout_reselected;
  return (
    <AtlasSection
      id="forecast"
      index={index}
      title="Can next season's NDVI be predicted?"
      lede="Four regressors learn each cell's October–December Sentinel-2 NDVI from its own history (lags, trend, Landsat). The model is chosen on 2024 and scored once on 2025, which it never saw. These are hindcasts of an observed season, used to test skill; they are not forecasts of 2026."
      meta={[`${absolute.rows?.train_for_test ?? "—"} training rows`, `${absolute.rows?.test ?? "—"} test cells`, `selection year ${forecast.protocol?.model_selection_year}`, `test year ${forecast.protocol?.final_test_year}`, "M4"]}
    >
      <KeyFigures items={[
        { label: "Skill vs persistence", value: formatNumber((absolute.skill_vs_persistence ?? 0) * 100, 1, { signed: true }), unit: "%", note: `${absolute.best_model_name}: MAE reduction on 2025 against "same as last year"` },
        { label: "2025 test MAE", value: formatNumber(best?.test_mae, 4), unit: "NDVI", note: `Persistence ${formatNumber(persistence?.test_mae, 4)}; historical mean ${formatNumber(histMean?.test_mae, 4)}` },
        { label: "Held-out map blocks", value: formatNumber(spatial.model_mae, 4), unit: "NDVI", note: `${spatial.folds}-fold spatial blocks of ${spatial.block_size_m} m${strict ? ", model re-selected per fold" : ""}; persistence ${formatNumber(spatial.persistence_mae, 4)}` },
        { label: "Campus-relative NDVI", value: formatNumber((relative?.skill_vs_persistence ?? 0) * 100, 1, { signed: true }), unit: "%", note: `A cell's NDVI minus the campus mean of that year (not a year-on-year change): ${relWorse === relCount ? "every model is" : `${relWorse} of ${relCount} models are`} worse than persistence` },
      ]} />
      <div className="two-up">
        <HBarChart title="Error on the 2025 test year" subtitle="Mean absolute error of NDVI (lower is better); dashed line = persistence"
          rows={forecastRows(absolute, "test_mae")} unit="NDVI MAE" digits={4} labelWidth={200}
          reference={persistence ? { value: persistence.test_mae, label: "Persistence" } : null} source="forecast_summary.json" />
        <HBarChart title="Difference from persistence, with 95% CI" subtitle="Model MAE minus persistence MAE on 2025; left of zero = better. Paired bootstrap over cells."
          rows={ciRows} unit="NDVI" digits={4} labelWidth={170} legend={false} source="forecast_summary.json" />
      </div>
      <Verdict tone="mixed">
        For the NDVI level, {winners} of {(absolute.models || []).length} models beat persistence with 95% confidence (selected: {absolute.best_model_name}, {formatNumber((absolute.skill_vs_persistence ?? 0) * 100, 0)}% lower error).
        {strict ? (
          <> On held-out map blocks, with the model re-selected inside each fold from the training blocks only, the error is {formatNumber(strict.model_mae, 4)} vs {formatNumber(strict.persistence_mae, 4)} for persistence; the difference ({formatNumber(strict.mae_difference, 4)}, 95% CI {formatNumber(strict.ci95?.[0], 4)} to {formatNumber(strict.ci95?.[1], 4)}) {strict.better_than_persistence_95 ? "favours the model" : strict.worse_than_persistence_95 ? "favours persistence" : "is not significant, so skill on unseen areas is not established"}.</>
        ) : (
          <> On held-out map blocks the error is also lower ({formatNumber(spatial.model_mae, 4)} vs {formatNumber(spatial.persistence_mae, 4)}), but this run chose the model family using every block, so that check is optimistic.</>
        )}
        {relCount > 0 && <> For campus-relative NDVI (a cell relative to the campus mean) {relWorse === relCount ? "every model is worse than persistence" : `${relWorse} of ${relCount} models are worse than persistence`}
        {relBest ? ` (selected: ${relBest.name}, MAE ${formatNumber(relBest.test_mae, 4)} vs ${formatNumber(relative.baselines?.find((b) => b.key === "persistence")?.test_mae, 4)})` : ""}{relStrict?.worse_than_persistence_95 ? `, and on held-out map blocks persistence is also significantly better (${formatNumber(relStrict.model_mae, 4)} vs ${formatNumber(relStrict.persistence_mae, 4)})` : ""}.</>}
        {histBeatsAll && <> On the 2024 selection year the historical-mean baseline had lower error ({formatNumber(histMean?.validation_2024_mae, 4)}) than every model, a sign that 2024 was an unusual season.</>}
      </Verdict>
      {points.length > 0 && (
        <div className="panel panel--plain">
          <div className="section-title">
            <div>
              <h3>Predicted vs observed NDVI, 2025</h3>
              <p>{forecast.predictions_2025.model_name}, one point per scored cell. Points on the dashed line are perfect predictions.</p>
            </div>
          </div>
          <ScatterPlot groups={[{ key: "cells", label: "Cells", points: points.map((p) => ({ x: p.actual, y: p.predicted, cell_id: p.cell_id })), color: palette.primary }]}
            xLabel="Observed NDVI 2025" yLabel="Predicted NDVI" identity digits={3} height={340}
            ariaLabel={`Scatter of predicted against observed 2025 NDVI for ${points.length} cells`} describe={(p) => p.cell_id} />
          {onOpenCell && <p className="fine-print">Hover a point for its cell ID; open any cell from the Spatial Explorer search.</p>}
        </div>
      )}
      <div className="two-up">
        <HBarChart title="What drives the level model" subtitle="Permutation importance: increase in MAE when a feature is shuffled"
          rows={(absolute.permutation_importance || []).slice(0, 8).map((f) => ({ key: f.feature, label: f.feature.replace(/_/g, " "), value: f.value }))}
          unit="Δ MAE" digits={4} labelWidth={150} legend={false} source="forecast_summary.json" />
        <HBarChart title="Validation (2024) vs test (2025) error" subtitle="The same models on the selection year; lower is better"
          rows={forecastRows(absolute, "validation_2024_mae")} unit="NDVI MAE" digits={4} labelWidth={200} source="forecast_summary.json" />
      </div>
      <Evidence title="Protocol and leakage rule" meta="chronological split">
        <Caveats items={[
          forecast.protocol?.leakage_rule ? `Leakage rule: ${forecast.protocol.leakage_rule}.` : null,
          `Targets ${forecast.protocol?.target_years?.join(", ")}; hyper-parameters chosen on ${forecast.protocol?.model_selection_year}, then refitted and scored once on ${forecast.protocol?.final_test_year}.`,
          "Spatial check: whole 150 m blocks are held out, so neighbouring cells cannot leak into the test.",
          forecast.note,
        ]} />
      </Evidence>
      <FigureEvidence figures={figures} prefixes={["08_", "09_", "13_"]} />
    </AtlasSection>
  );
}

/* ------------------------------------------------------------- M2 clusters */
export function ClusterSection({ index, clusters, figures }) {
  const palette = useChartPalette();
  if (!clusters?.available) return null;
  const sel = clusters.selected_metrics || {};
  const groups = (clusters.profiles || []).map((profile, i) => ({
    key: `c${profile.cluster}`,
    label: `Cluster ${profile.cluster}: ${profile.description}`,
    color: palette.clusters[i % palette.clusters.length],
    points: (clusters.pca_points || []).filter((p) => p.cluster === profile.cluster).map((p) => ({ x: p.pc1, y: p.pc2, cell_id: p.cell_id })),
  }));
  return (
    <AtlasSection
      id="clusters"
      index={index}
      title="Which cells behave alike?"
      lede="K-Means groups cells by their NDVI level, trend and year-to-year volatility. The number of clusters is chosen by a stated rule, checked against a Gaussian mixture and bootstrap resampling, and compared with the drawn administrative zones."
      meta={[`k = ${clusters.selected_k}`, `${(clusters.features_used || []).length} features`, "M2"]}
    >
      <KeyFigures items={[
        { label: "Silhouette", value: formatNumber(sel.silhouette, 2), note: "0 = overlapping, 1 = well separated" },
        { label: "Bootstrap stability", value: formatNumber(sel.stability_ari, 2), unit: "ARI", note: "Same clusters on resampled data" },
        { label: "K-Means vs mixture", value: formatNumber(clusters.kmeans_vs_gmm_ari, 2), unit: "ARI", note: "Agreement with a Gaussian mixture model" },
        { label: "Vs drawn zones", value: formatNumber(clusters.clusters_vs_admin_zones_ari, 3), unit: "ARI", note: "Near 0: behaviour does not follow zone lines" },
      ]} />
      <div className="two-up">
        <HBarChart title="Silhouette by number of clusters" subtitle={clusters.selection_rule}
          rows={(clusters.selection || []).map((row) => ({ key: `k${row.k}`, label: `k = ${row.k}${row.eligible ? "" : " (ineligible)"}`, value: row.silhouette, highlight: row.selected, tag: row.selected ? "selected" : undefined }))}
          unit="silhouette" digits={3} labelWidth={150} legend={false} source="cluster_selection.csv" />
        {groups.length > 0 && (
          <div className="panel panel--plain">
            <div className="section-title"><div><h3>Cells in the first two principal components</h3><p>Each point is a cell, coloured by cluster.</p></div></div>
            <ScatterPlot groups={groups} xLabel="PC 1" yLabel="PC 2" digits={2} height={300} ariaLabel="Principal-component scatter of cells coloured by cluster" describe={(p) => p.cell_id} />
            <ul className="legend-row">
              {groups.map((g) => <li key={g.key}><i style={{ background: g.color }} aria-hidden="true" />{g.label} · {g.points.length} cells</li>)}
            </ul>
          </div>
        )}
      </div>
      <Verdict tone="mixed">
        The two clusters are stable under resampling (ARI {formatNumber(sel.stability_ari, 2)}) but only weakly separated (silhouette {formatNumber(sel.silhouette, 2)}),
        and a mixture model groups the cells differently (ARI {formatNumber(clusters.kmeans_vs_gmm_ari, 2)}). Read them as a description of two behaviours, not natural classes.
      </Verdict>
      <Evidence title="Cluster profiles" meta="cluster_profiles.csv">
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Cluster profiles">
          <table className="data-table data-table--compact">
            <caption className="sr-only">Mean feature values and zone membership per cluster</caption>
            <thead><tr><th scope="col">Cluster</th><th scope="col" className="num">Cells</th><th scope="col" className="num">Mean NDVI</th><th scope="col" className="num">Sen slope / yr</th><th scope="col" className="num">Volatility</th><th scope="col" className="num">Significant declines</th></tr></thead>
            <tbody>
              {(clusters.profiles || []).map((p) => (
                <tr key={p.cluster}>
                  <th scope="row">{p.cluster} · {p.description}</th>
                  <td className="num">{p.cells}</td>
                  <td className="num">{formatNumber(p.ndvi_mean_2018_2025, 3)}</td>
                  <td className="num">{formatNumber(p.s2_sen_slope, 4)}</td>
                  <td className="num">{formatNumber(p.ndvi_residual_std, 3)}</td>
                  <td className="num">{p.significant_decline_cells}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {clusters.note && <Caveats items={[clusters.note]} />}
      </Evidence>
      <FigureEvidence figures={figures} prefixes={["05_", "06_"]} />
    </AtlasSection>
  );
}

/* ------------------------------------------------------------- M3 anomalies */
export function AnomalySection({ index, anomalies, figures, zoneNames, onOpenCell }) {
  if (!anomalies?.available) return null;
  const byZone = Object.entries(anomalies.shortlist_by_zone || {}).map(([zone, count]) => ({ key: zone, label: `${zone} · ${zoneNames?.get?.(zone) || ""}`.replace(/ · $/, ""), value: count }));
  return (
    <AtlasSection
      id="anomalies"
      index={index}
      title="Which cells look unusual?"
      lede="An Isolation Forest scores how unlike the rest of the campus each cell's NDVI history is. The top of that list is a shortlist for a site visit. An anomaly is unusual, not necessarily damaged."
      meta={[`contamination ${anomalies.contamination}`, `${anomalies.cells_scored} cells scored`, "M3"]}
    >
      <KeyFigures items={[
        { label: "Flagged", value: n(anomalies.flagged), unit: "cells", note: `About ${n((anomalies.contamination ?? 0) * 100)}% of cells by design` },
        { label: "Review shortlist", value: n(anomalies.shortlist_size), unit: "cells", note: "Highest anomaly scores" },
        { label: "Seed stability", value: formatNumber(anomalies.shortlist_seed_stability_jaccard_mean, 2), unit: "Jaccard", note: "Same shortlist with other random seeds" },
      ]} />
      <div className="two-up">
        <HBarChart title="Shortlist by zone" subtitle="Where the 20 most unusual cells are" rows={byZone} unit="cells" digits={0} labelWidth={170} legend={false} source="cell_anomalies.csv" />
        <div className="table-scroll anomaly-table" tabIndex={0} role="region" aria-label="Anomaly review shortlist">
          <table className="data-table data-table--compact">
            <caption className="sr-only">Top anomaly cells with their main drivers</caption>
            <thead><tr><th scope="col" className="num">#</th><th scope="col">Cell</th><th scope="col">Why it stands out</th></tr></thead>
            <tbody>
              {(anomalies.shortlist || []).slice(0, 10).map((row) => (
                <tr key={row.cell_id}>
                  <td className="num">{row.rank}</td>
                  <th scope="row">
                    {onOpenCell ? (
                      <button type="button" className="button button--link" onClick={() => onOpenCell(row.zone_id, row.cell_id)}>
                        <MapPin size={13} aria-hidden="true" />{row.cell_id}
                      </button>
                    ) : row.cell_id}
                    <span className="muted"> · {row.zone_id}</span>
                  </th>
                  <td className="anomaly-drivers">{row.drivers}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <Verdict tone="info" label="How to use it">{anomalies.note} The shortlist is stable across seeds, so it is a reliable list of cells to look at first.</Verdict>
      <SourceLine>{anomalies.source}</SourceLine>
      <FigureEvidence figures={figures} prefixes={["07_"]} />
    </AtlasSection>
  );
}
