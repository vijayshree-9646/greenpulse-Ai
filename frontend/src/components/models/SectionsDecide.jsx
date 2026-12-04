import { ArrowRight } from "lucide-react";
import { CRITERIA } from "../../lib/constants";
import { formatNumber } from "../../lib/numbers";
import HBarChart from "../charts/HBarChart";
import MatrixGrid from "../charts/MatrixGrid";
import TrendChart from "../charts/TrendChart";
import { AtlasSection, Caveats, Evidence, FigureEvidence, KeyFigures, SourceLine, Verdict } from "./ModelParts";

const pct = (value, digits = 1) => formatNumber((Number(value) || 0) * 100, digits);
const CRITERION_LABEL = new Map(CRITERIA.map((c) => [c.key, c.label]));

/* ------------------------------------------------------------- M5 land cover */
export function LandcoverSection({ index, landcover, figures }) {
  if (!landcover?.available) return null;
  const local = landcover.local_models || [];
  const external = landcover.earth_engine || [];
  const selected = local.find((m) => m.selected) || {};
  const baseline = local.find((m) => m.family === "baseline") || {};
  const dw = external.find((m) => m.key === "DynamicWorld_merged6");
  const esa = external.find((m) => m.key === "ESA_WorldCover_merged6");
  const campusCells = landcover.campus_cells;
  const classShares = Object.entries(campusCells?.mean_class_pct || {})
    .map(([key, value]) => ({ key, label: key.replace(/_pct$/, "").replace(/^built$/, "building"), value: Number(value) }))
    .sort((a, b) => b.value - a.value);
  const rows6 = [
    ...local.map((m) => ({ key: m.key, label: m.name, value: (m.accuracy_6 ?? 0) * 100, kind: m.family === "baseline" ? "baseline" : "model",
      tag: m.selected ? "selected" : m.family === "baseline" ? "baseline" : undefined, highlight: m.selected })),
    ...external.filter((m) => m.classes === 6).map((m) => ({ key: m.key, label: `${m.name} (${m.where === "Google Earth Engine" && m.family !== "external product" ? "Earth Engine" : "product"})`,
      value: (m.accuracy ?? 0) * 100, kind: m.family === "external product" ? "baseline" : "model", tag: m.family === "external product" ? "external" : "GEE" })),
  ];
  const cvRows = local.map((m) => ({ key: m.key, label: m.name, value: (m.cv_accuracy_mean ?? 0) * 100,
    range: Number.isFinite(m.cv_accuracy_std) ? [(m.cv_accuracy_mean - m.cv_accuracy_std) * 100, (m.cv_accuracy_mean + m.cv_accuracy_std) * 100] : undefined,
    kind: m.family === "baseline" ? "baseline" : "model", tag: m.selected ? "selected" : m.family === "baseline" ? "baseline" : undefined, note: "mean ± 1 SD over spatial folds" }));
  const f1 = Object.entries(selected.f1_per_class || {}).map(([cls, value]) => ({ key: cls, label: cls, value }));
  const baselineWins = Number(baseline.accuracy_6) > Number(selected.accuracy_6);
  const weakest = [...f1].sort((a, b) => a.value - b.value).slice(0, 2).map((row) => row.label);
  const cvOverlap = Math.abs((baseline.cv_accuracy_mean ?? 0) - (selected.cv_accuracy_mean ?? 0)) <= Math.max(baseline.cv_accuracy_std ?? 0, selected.cv_accuracy_std ?? 0);
  const products = external.filter((m) => m.family === "external product" && m.classes === 6);
  const allBeatProducts = products.length > 0 && local.every((m) => products.every((x) => Number(m.accuracy_6) > Number(x.accuracy)));
  return (
    <AtlasSection
      id="landcover"
      index={index}
      title="What covers each cell?"
      lede={`A classifier trained on ${landcover.samples} hand-labelled points maps seven land-cover classes from Sentinel-2. It is compared with a logistic-regression baseline, with Earth Engine's own classifiers and with two global products, all on the same ${landcover.test} held-out points.`}
      meta={[`${landcover.train} train / ${landcover.test} test points`, `${landcover.feature_count} features`, `${(landcover.class_order || []).length} classes`, "M5"]}
    >
      <KeyFigures items={[
        { label: "Selected model, 6 classes", value: pct(selected.accuracy_6), unit: "%", note: `${selected.name}; κ = ${formatNumber(selected.kappa_6, 2)}` },
        { label: "Logistic baseline, 6 classes", value: pct(baseline.accuracy_6), unit: "%", note: baselineWins ? "Higher than the selected tree model" : "The simple reference model" },
        { label: "Dynamic World", value: pct(dw?.accuracy), unit: "%", note: `ESA WorldCover ${pct(esa?.accuracy)}% on the same points` },
        { label: "Spatial-block CV", value: pct(selected.cv_accuracy_mean), unit: "%", note: `± ${pct(selected.cv_accuracy_std)} points across folds (7 classes)` },
      ]} />
      <HBarChart title="Overall accuracy on the held-out points, 6 classes" subtitle="Road merged into built, so the global products can be compared. All rows use the same 243 test points."
        rows={rows6} unit="% correct" digits={1} labelWidth={240} source="landcover_summary.json" />
      <Verdict tone="mixed">
        {baselineWins
          ? <>The simplest model scores highest: logistic regression reaches {pct(baseline.accuracy_6)}% against {pct(selected.accuracy_6)}% for the selected {selected.name?.toLowerCase()}. </>
          : <>The selected {selected.name?.toLowerCase()} reaches {pct(selected.accuracy_6)}% against {pct(baseline.accuracy_6)}% for the logistic-regression baseline. </>}
        {landcover.selection_on_test === true
          ? "The tree model was picked by macro-F1 on the same test points it is reported on, so its score is optimistic"
          : landcover.selection_on_test === false
            ? `The ${selected.name?.toLowerCase()} was chosen by spatial cross-validation on the training points only, so the test points played no part in the choice`
            : "Both are scored on the same test points"}
        {cvOverlap ? "; the spatial-block CV accuracies of the two overlap within one standard deviation" : ""}.
        {allBeatProducts ? " Every local model beats Dynamic World and ESA WorldCover on these campus points." : ""}
      </Verdict>
      <div className="two-up">
        <HBarChart title="Spatial-block cross-validation, 7 classes" subtitle="Mean accuracy with ±1 SD band over folds of whole map blocks"
          rows={cvRows} unit="% correct" digits={1} labelWidth={190} source="landcover_summary.json" />
        <HBarChart title={`F1 by class, ${selected.name}`} subtitle={`Test points, 7 classes; weakest: ${weakest.join(" and ")}`}
          rows={f1} unit="F1" digits={2} labelWidth={110} legend={false} source="landcover_summary.json" />
      </div>
      {campusCells?.mean_class_pct && (
        <div className="atlas-subsection">
          <h3>Applied to the campus cells</h3>
          <p>The selected classifier was run over every scored 50 m cell. Its picture differs sharply from Dynamic World, the land-cover layer behind the map's tree-cover and built-up indicators.</p>
          <div className="two-up">
            <HBarChart title="Mean share of each scored cell, by class" subtitle={`Selected classifier, mean over the scored cells`}
              rows={classShares} unit="% of cell area" digits={1} labelWidth={110} legend={false} source="landcover_summary.json (campus_cells)" />
            <KeyFigures items={[
              { label: "Dynamic World: cells 100% built", value: formatNumber(campusCells.dynamic_world_cells_exactly_100_built, 0), note: "Scored cells the global product labels entirely built" },
              { label: "Classifier: cells over 90% built or road", value: formatNumber(campusCells.classifier_cells_over_90_built_or_road, 0), note: "Same scored cells, project classifier" },
              { label: "Classifier: cells over 10% grass or bare", value: formatNumber(campusCells.cells_with_plantable_area_over_10pct, 0), note: "Open ground worth a field visit, not confirmed planting space" },
            ]} />
          </div>
        </div>
      )}
      {selected.confusion_matrix && (
        <Evidence title={`Confusion matrix, ${selected.name} (7 classes)`} meta="rows: labelled class · columns: predicted">
          <MatrixGrid labels={landcover.class_order} matrix={selected.confusion_matrix} caption={`Test-point confusion matrix of the ${selected.name}`} />
        </Evidence>
      )}
      <Evidence title="All models, 7 and 6 classes" meta="accuracy, kappa, macro-F1">
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Land-cover model comparison">
          <table className="data-table data-table--compact">
            <caption className="sr-only">Accuracy and agreement of every land-cover model on the test points</caption>
            <thead><tr><th scope="col">Model</th><th scope="col">Where</th><th scope="col" className="num">Accuracy 7</th><th scope="col" className="num">Accuracy 6</th><th scope="col" className="num">κ 6</th><th scope="col" className="num">Macro-F1 7</th></tr></thead>
            <tbody>
              {local.map((m) => (
                <tr key={m.key}><th scope="row">{m.name}{m.selected ? " (selected)" : ""}</th><td>{m.where}</td><td className="num">{pct(m.accuracy_7)}%</td><td className="num">{pct(m.accuracy_6)}%</td><td className="num">{formatNumber(m.kappa_6, 3)}</td><td className="num">{formatNumber(m.macro_f1_7, 3)}</td></tr>
              ))}
              {external.map((m) => (
                <tr key={m.key}><th scope="row">{m.name}</th><td>{m.family === "external product" ? "Global product" : m.where}</td><td className="num">{m.classes === 7 ? `${pct(m.accuracy)}%` : "—"}</td><td className="num">{m.classes === 6 ? `${pct(m.accuracy)}%` : "—"}</td><td className="num">{m.classes === 6 ? formatNumber(m.kappa, 3) : "—"}</td><td className="num">—</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <Caveats items={[landcover.selection_note, landcover.merge_note, "Labels were drawn by the team from imagery, not surveyed on the ground."]} />
      </Evidence>
      <FigureEvidence figures={figures} prefixes={["19_"]} />
    </AtlasSection>
  );
}

/* ------------------------------------------------------------- M6 heat */
export function HeatSection({ index, heat, figures }) {
  if (!heat?.available) return null;
  const city = heat.city || {};
  const campus = heat.campus || {};
  const cv = (city.cv || []).map((m) => ({ key: m.key, label: m.name, value: m.r2, kind: m.family === "baseline" ? "baseline" : "model",
    tag: m.key === city.best_model ? "selected" : m.family === "baseline" ? "baseline" : undefined, highlight: m.key === city.best_model }));
  const mae = (city.cv || []).map((m) => ({ key: m.key, label: m.name, value: m.mae, kind: m.family === "baseline" ? "baseline" : "model", tag: m.family === "baseline" ? "baseline" : undefined }));
  const reg = city.regression || {};
  const simple = city.simple_regression || {};
  const lstSeries = Object.entries(campus.mean_lst_by_year || {}).map(([year, value]) => ({ year: Number(year), value }));
  const campusMean = lstSeries.length ? lstSeries.reduce((sum, row) => sum + row.value, 0) / lstSeries.length : null;
  const zoneLst = campusMean === null ? [] : Object.entries(campus.zone_mean_lst || {}).map(([zone, value]) => ({ key: zone, label: zone, value: value - campusMean }));
  const effects = [
    { key: "simple", label: "NDVI alone (city)", value: simple.cooling_c_per_0_1_ndvi, range: simple.cooling_ci95_c_per_0_1_ndvi, note: "includes the built-up effect" },
    { key: "partial", label: "NDVI, built-up held fixed (city)", value: reg.cooling_c_per_0_1_ndvi, range: reg.cooling_ci95_c_per_0_1_ndvi, highlight: true },
    { key: "panel", label: "Within-cell, year effects removed (campus)", value: campus.panel_change_c_per_0_1_ndvi, range: campus.panel_ci95, highlight: true },
    { key: "model", label: `${city.best_model_name} partial effect (city)`, value: city.model_based_change_c_per_0_1_ndvi, note: "model-based; no interval" },
  ];
  return (
    <AtlasSection
      id="heat"
      index={index}
      title="Are greener places cooler?"
      lede={`Landsat land surface temperature (LST) in April–June: ${city.points?.toLocaleString?.("en-IN") ?? city.points} sample points across Patiala to learn the relation, and the ${campus.cells} campus cells over ${campus.years?.length ?? 12} summers to test it locally. LST is how hot the ground is, not the air temperature people feel.`}
      meta={["Landsat 8/9 thermal, 100 m resampled to 50 m", `${city.spatial_blocks ?? "—"} spatial blocks`, "M6"]}
    >
      <KeyFigures items={[
        { label: "Campus, per +0.1 NDVI", value: formatNumber(campus.panel_change_c_per_0_1_ndvi, 2, { signed: true }), unit: "°C LST", note: `95% CI ${formatNumber(campus.panel_ci95?.[0], 2)} to ${formatNumber(campus.panel_ci95?.[1], 2)}; same cell across years` },
        { label: "City model, unseen areas", value: `R² ${formatNumber(cv.find((m) => m.key === city.best_model)?.value, 2)}`, note: `NDVI-only baseline R² ${formatNumber(cv.find((m) => m.key === "ndvi_only_linear")?.value, 2)}` },
        { label: "NDVI–LST correlation", value: `r = ${formatNumber(city.ndvi_lst_r, 2)}`, note: `Campus cells: r = ${formatNumber(campus.cross_section_r, 2)}` },
        { label: "Campus LST trend", value: formatNumber(campus.lst_sen_slope_c_per_year, 2, { signed: true }), unit: "°C / yr", note: "Sen slope of the campus summer mean, 2014–2025" },
      ]} />
      <div className="two-up">
        <HBarChart title="How much a +0.1 NDVI change goes with" subtitle="Change in summer LST, °C, with 95% CI where one exists. Left of zero = cooler."
          rows={effects} unit="°C LST" digits={2} labelWidth={240} legend={false} source="heat_summary.json" />
        <HBarChart title="Heat model, spatial-block cross-validation" subtitle="R² on held-out blocks of the city (higher is better)"
          rows={cv} unit="R²" digits={2} labelWidth={210} source="heat_summary.json" />
      </div>
      <Verdict tone="mixed" label="Association, not proof">
        Greener cells are consistently associated with cooler surfaces: within the same campus cell, a summer with +0.1 NDVI runs about
        {" "}{formatNumber(Math.abs(campus.panel_change_c_per_0_1_ndvi ?? 0), 2)} °C cooler. The size depends on the method: the city regression with built-up held fixed
        gives {formatNumber(reg.cooling_c_per_0_1_ndvi, 2)} °C{Number(reg.cooling_ci95_c_per_0_1_ndvi?.[1]) > -0.05 ? " with an interval that nearly reaches zero" : ""}, and the {city.best_model_name} model's own NDVI effect is
        {" "}{formatNumber(city.model_based_change_c_per_0_1_ndvi, 2, { signed: true })} °C because NDVI and the built-up index move together (r = {formatNumber(city.ndvi_ndbi_r, 2)}).
        None of these is a controlled experiment, so planting is not proven to cause cooling.
      </Verdict>
      {lstSeries.length > 0 && (
        <div className="panel panel--plain">
          <div className="section-title"><div><h3>Campus mean summer LST by year</h3><p>Area-weighted mean of the scored cells, April–June. Year-to-year swings are mostly weather.</p></div></div>
          <TrendChart series={[{ key: "lst", label: "Campus LST (°C)", emphasis: true, points: lstSeries }]} metric="lst" height={260}
            ariaLabel="Line chart of campus mean summer land surface temperature by year, 2014 to 2025" />
        </div>
      )}
      <div className="two-up">
        <HBarChart title="Heat model error" subtitle="Mean absolute error on held-out blocks (lower is better)" rows={mae} unit="°C" digits={2} labelWidth={210} source="heat_summary.json" />
        <HBarChart title="Summer LST by zone, relative to the campus" subtitle={`Zone mean minus the campus mean of ${formatNumber(campusMean, 1)} °C (2014–2025). Right of zero = hotter.`}
          unit="°C" digits={2} labelWidth={90} legend={false} source="cells_heat.csv" rows={zoneLst} />
      </div>
      <Evidence title="Caveats" meta="read before quoting">
        <Caveats items={[heat.interpretation, city.caveat, campus.caveat, campus.panel_note, simple.note]} />
      </Evidence>
      <FigureEvidence figures={figures} prefixes={["10_", "11_", "14_"]} />
    </AtlasSection>
  );
}

/* ------------------------------------------------------------- M8 decision engine */
export function DecisionSection({ index, decision, method, figures, onNavigate }) {
  if (!decision?.available) return null;
  const ahp = method?.ahp || decision.ahp || {};
  const weights = ahp.weights || decision.ahp?.weights || {};
  const robust = decision.robustness || {};
  const judgements = Object.entries(ahp.judgements || {});
  const weightRows = CRITERIA.map((c) => ({ key: c.key, label: c.label, value: (weights[c.key] ?? 0) * 100 }));
  const k = robust.top_k ?? 40;
  return (
    <AtlasSection
      id="decision"
      index={index}
      title="How the priority is decided"
      lede={`Four criteria per cell (summer heat, vegetation deficit, confirmed decline, built-up), each scaled 0–100, combined with weights from an AHP pairwise comparison. Zones are ranked by the area-weighted mean of their cells. ${method?.formula || ""}`}
      meta={[`${decision.cells_scored} cells scored`, `CR ${formatNumber(ahp.consistency_ratio, 3)}`, ahp.status === "team draft" ? "weights: team draft" : null, "M8"]}
    >
      <div className="two-up">
        <HBarChart title="AHP weights" subtitle="Principal eigenvector of the pairwise matrix; read from the saved run, never recomputed in the browser"
          rows={weightRows} unit="% of priority" digits={1} labelWidth={170} legend={false} source="decision_summary.json" />
        <div className="panel panel--plain">
          <h3 className="ml-subhead">Pairwise judgements (Saaty 1–9)</h3>
          {judgements.length ? (
            <ul className="judgement-list">
              {judgements.map(([pair, value]) => {
                const [a, b] = pair.split(" vs ");
                return (
                  <li key={pair}>
                    <span>{CRITERION_LABEL.get(a) || a}</span>
                    <span className="judgement-list__value num">{Number(value) >= 1 ? `${formatNumber(value, 0)} : 1` : `1 : ${formatNumber(1 / Number(value), 0)}`}</span>
                    <span>{CRITERION_LABEL.get(b) || b}</span>
                  </li>
                );
              })}
            </ul>
          ) : <p className="muted">The judgements behind these weights are not available in this run.</p>}
          <p className="fine-print">
            Consistency ratio {formatNumber(ahp.consistency_ratio, 4)} (acceptable below 0.10). {ahp.judgements_source ? `Judgements: ${ahp.judgements_source}.` : ""}
            {ahp.status === "team draft" ? " These weights are the team's draft and have not been agreed with campus stakeholders." : ""}
          </p>
        </div>
      </div>
      <KeyFigures items={[
        { label: "Rank stability", value: formatNumber(robust.median_spearman_vs_base, 3), unit: "ρ", note: `Median Spearman over ${robust.monte_carlo_runs?.toLocaleString?.("en-IN")} random weight draws` },
        { label: `Top-${k} overlap`, value: formatNumber(robust.mean_top_k_jaccard_vs_base, 2), unit: "Jaccard", note: "Mean overlap of the top set under perturbed weights" },
        { label: "Robust top cells", value: robust.cells_in_top_k_in_at_least_80pct_of_runs, unit: `of ${k}`, note: "In the top set in at least 80% of draws" },
        { label: "TOPSIS agreement", value: formatNumber(robust.topsis_spearman_vs_ahp, 3), unit: "ρ", note: `Top-${k} Jaccard ${formatNumber(robust.topsis_top_k_jaccard, 2)}` },
      ]} />
      <Verdict tone="positive">
        The order of the cells barely moves when the weights are perturbed (ρ = {formatNumber(robust.median_spearman_vs_base, 3)}), but the exact membership of the top {k} does
        (overlap {formatNumber(robust.mean_top_k_jaccard_vs_base, 2)}). Treat the {robust.cells_in_top_k_in_at_least_80pct_of_runs} robust cells as the safe shortlist and the rest of the top {k} as weight-dependent.
      </Verdict>
      <div className="section-cta">
        <button type="button" className="button button--secondary" onClick={() => onNavigate?.("scenario")}>Try other weights in the Scenario Lab <ArrowRight size={15} aria-hidden="true" /></button>
        <button type="button" className="button button--secondary" onClick={() => onNavigate?.("planting")}>See the planting optimiser <ArrowRight size={15} aria-hidden="true" /></button>
      </div>
      <Evidence title="Scaling and aggregation rules" meta="method">
        <Caveats items={[method?.scaling, method?.zone_rule, "PM2.5 and PM10 are regional modelled context and never enter the priority."]} />
        <SourceLine>{decision.source}</SourceLine>
      </Evidence>
      <FigureEvidence figures={figures} prefixes={["15_", "16_"]} />
    </AtlasSection>
  );
}
