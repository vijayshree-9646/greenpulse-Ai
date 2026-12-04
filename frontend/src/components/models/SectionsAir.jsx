import { useFairComparison } from "../../hooks/useFairComparison";
import { lowHighText, pValueText, shareText } from "../../lib/air";
import { formatCount, formatNumber } from "../../lib/numbers";
import { fairRows, gainText } from "../../lib/planting";
import { Alert, Skeleton } from "../common/Primitives";
import HBarChart from "../charts/HBarChart";
import { AtlasSection, Caveats, FigureEvidence, KeyFigures, SourceLine, Verdict } from "./ModelParts";

function Link({ to, onNavigate, children }) {
  if (!onNavigate) return null;
  return (
    <a href={`#/${to}`} onClick={(event) => { event.preventDefault(); onNavigate(to); }}>{children}</a>
  );
}

/** M8 planting: does the optimiser beat simple rules that obey the same constraints? */
export function PlantingFairSection({ index, onNavigate }) {
  const fair = useFairComparison(true);
  const rows = fairRows(fair.data?.budgets);
  return (
    <AtlasSection
      id="planting"
      index={index}
      title="Does the planting optimiser beat simple rules?"
      lede="The question only makes sense against baselines that obey the same constraints: space per cell, at least 10 trees per site and no zone above 40% of the trees. The API re-validates every saved plan and re-scores it against such baselines."
      meta={["M8 planting optimiser", "GET /api/plan/fair-comparison", fair.data?.all_milp_plans_feasible ? "all plans feasible" : null]}
    >
      {fair.status === "loading" && <Skeleton className="skeleton--chart" label="Loading the fair comparison" />}
      {(fair.status === "error" || fair.status === "unavailable") && <Alert tone="warning" title="Comparison unavailable">{fair.error}</Alert>}
      {rows.length > 0 && (
        <>
          <div className="two-up">
            <HBarChart title="Optimiser vs greedy by priority (same constraints)" subtitle="% difference in priority-weighted cooling"
              rows={rows.map((row) => ({ key: `p${row.trees}`, label: `${row.trees} trees`, value: row.gainPriority }))} unit="%" digits={1} labelWidth={100} legend={false} source="/api/plan/fair-comparison" />
            <HBarChart title="Optimiser vs greedy by benefit per tree" subtitle="0% = both find the same plan"
              rows={rows.map((row) => ({ key: `b${row.trees}`, label: `${row.trees} trees`, value: row.gainBenefit }))} unit="%" digits={1} labelWidth={100} legend={false} source="/api/plan/fair-comparison" />
          </div>
          <Verdict tone={fair.data?.milp_never_below_a_feasible_heuristic ? "positive" : "negative"} label={fair.data?.milp_never_below_a_feasible_heuristic ? "Holds up, modestly" : "Check the comparison"}>
            Against greedy by priority the optimiser scores {rows.map((row) => gainText(row.gainPriority)).join(", ")} across budgets; greedy by benefit per tree
            ties it at {rows.filter((row) => row.gainBenefit !== null && Math.abs(row.gainBenefit) < 0.05).map((row) => row.trees).join(" and ") || "no"} trees.
            The run's earlier claim that greedy beat the optimiser at small budgets came from a greedy baseline that broke the zone cap; that baseline is kept only as a labelled reference.
          </Verdict>
          <p className="fine-print"><Link to="planting" onNavigate={onNavigate}>Open the Planting Optimizer</Link> for each plan's sites, solver status and allocated trees.</p>
        </>
      )}
    </AtlasSection>
  );
}

function AirUnavailable({ air }) {
  if (air.status === "loading") return <Skeleton className="skeleton--chart" label="Loading the air-quality models" />;
  return <Alert tone="warning" title="Air-quality results unavailable">{air.error || "Part B results are not available."} The campus analysis above is unaffected.</Alert>;
}

/** B1–B4 answered one research question at a time. */
export function AirModelSections({ air, figures = [], startIndex = 10, onNavigate }) {
  const n = (offset) => String(startIndex + offset).padStart(2, "0");
  if (air.status !== "ready") {
    return (
      <AtlasSection id="air-drivers" index={n(0)} title="Air-quality models (B1–B4)" lede="Regional context models trained offline on reference-monitor PM2.5, satellite fire detections and reanalysis weather.">
        <AirUnavailable air={air} />
      </AtlasSection>
    );
  }
  const s = air.data;
  const drivers = s.drivers || {};
  const fire = drivers.fire_contribution || {};
  const baselines = drivers.baselines || [];
  const trend = s.fire_trend || {};
  const skill = s.warning_skill || {};
  const trees = s.trees || {};
  const run = s.run || {};
  const holdout = (skill.oct_nov_2026 || []).filter((row) => ["gradient_boosting", "logistic_regression", "persistence_today_over_60"].includes(row.key));
  return (
    <>
      <AtlasSection
        id="air-drivers"
        index={n(0)}
        title="B1 · What drives daily PM2.5, and how much does the model lean on fires?"
        lede={drivers.validation}
        meta={[`${formatCount(drivers.data?.station_days)} station-days, ${drivers.data?.stations} monitors`, `air run integrity: ${run.integrity_status || "—"}`]}
      >
        <KeyFigures items={[
          { label: "Holdout error (MAE)", value: formatNumber(baselines.find((b) => b.key === "gradient_boosting")?.mae_2026_holdout, 1), unit: "µg/m³", note: `Station-month average ${formatNumber(baselines.find((b) => b.key === "station_month_climatology")?.mae_2026_holdout, 1)}; CAMS ${formatNumber(baselines.find((b) => b.key === "cams_global_model")?.mae_2026_holdout, 1)}` },
          { label: "Without fire features", value: formatNumber(baselines.find((b) => b.key === "gradient_boosting_without_fires")?.mae_2026_holdout, 1), unit: "µg/m³", note: "Same model, holdout: fire features add little accuracy" },
          { label: "Fire-feature sensitivity", value: shareText(fire.share_of_oct_nov_pm25), note: "Oct–Nov, leave-one-year-out; a sensitivity, not apportionment" },
          { label: "Seasons beating the average", value: drivers.years_model_beats_average, note: "Oct–Nov, each year left out" },
        ]} />
        <Verdict tone="mixed" label="Useful, with a narrow claim">{fire.interpretation}</Verdict>
        <Caveats items={[drivers.leave_one_year_out_note, drivers.leave_stations_out_issue]} />
        <FigureEvidence figures={figures} prefixes={["20", "21", "22"]} title="Saved B1 figures" />
        <p className="fine-print"><Link to="air-quality" onNavigate={onNavigate}>See sections C, E and H on the Air Quality page</Link> for the station series and the full baseline table.</p>
      </AtlasSection>

      <AtlasSection
        id="air-trend"
        index={n(1)}
        title="B4 · Have fewer crop fires meant cleaner October–November air?"
        lede={trend.finding_detail}
        meta={["Mann-Kendall + Sen slope", "nine seasons, 2018–2026"]}
      >
        <KeyFigures items={[
          { label: "Fires near the monitors", value: `${formatNumber(trend.change_pct?.fires_200km, 0, { signed: true })}%`, note: pValueText(trend.trends?.fires_200km?.mann_kendall_p) },
          { label: "Fire-feature sensitivity", value: `${formatNumber(trend.change_pct?.fire_part, 0, { signed: true })}%`, note: pValueText(trend.trends?.fire_part?.mann_kendall_p) },
          { label: "Observed PM2.5", value: `${formatNumber(trend.change_pct?.observed_pm25, 0, { signed: true })}%`, note: pValueText(trend.trends?.observed_pm25?.mann_kendall_p) },
        ]} />
        <Verdict tone="negative" label={(trend.finding || "Finding").replace(/\.$/, "")}>A non-significant trend is not proof of no effect: nine seasons give little statistical power, and weather varies from year to year.</Verdict>
        <FigureEvidence figures={figures} prefixes={["24"]} title="Saved B4 figure" />
      </AtlasSection>

      <AtlasSection
        id="air-warning"
        index={n(2)}
        title="B2 · Could next-day exceedances have been anticipated?"
        lede={`A historical evaluation: for each past issue day, the probability that the next day's mean exceeds ${formatNumber(skill.threshold_ugm3, 0)} µg/m³, scored against the known outcome. It uses observed next-day weather, so live skill is untested.`}
        meta={[`${skill.pairs_holdout} holdout pairs`, `${formatCount(skill.pairs_total)} pairs in all years`, `holdout prevalence ${shareText(skill.prevalence_holdout)}`]}
      >
        <HBarChart title="F1 on the Oct–Nov 2026 holdout" subtitle="Higher is better; the models and persistence are within a few points"
          rows={holdout.map((row) => ({ key: row.key, label: row.label, value: row.f1, kind: row.probabilistic ? "model" : "baseline" }))} digits={3} labelWidth={170} source="/api/air/summary" />
        <Verdict tone="mixed" label="No model is clearly superior">{skill.selection?.note}</Verdict>
        <Caveats items={[skill.event_definition, skill.split_rule ? `Split: ${skill.split_rule}.` : null]} />
        <FigureEvidence figures={figures} prefixes={["23"]} title="Saved B2 figure" />
      </AtlasSection>

      <AtlasSection
        id="air-trees"
        index={n(3)}
        title="B3 · How much PM2.5 could trees deposit?"
        lede={trees.interpretation}
        meta={["dry deposition (i-Tree style)", `${formatNumber(trees.campus_canopy_ha, 0)} ha existing canopy`]}
      >
        <KeyFigures items={[
          { label: "Existing campus canopy", value: formatNumber(trees.campus_kg_per_year?.central, 0), unit: "kg/yr", note: `range ${lowHighText(trees.campus_kg_per_year, 0)}` },
          { label: "Default 200-tree plan", value: formatNumber(trees.plan_kg_per_year?.central, 1), unit: "kg/yr", note: `range ${lowHighText(trees.plan_kg_per_year, 1)}` },
        ]} />
        <Verdict tone="info" label="Conditional estimate">Driven by each plan's allocated trees and the assumptions shown on the Air Quality page; not a measured or guaranteed fall in ambient PM2.5.</Verdict>
        <SourceLine>{s.disclaimer}</SourceLine>
      </AtlasSection>
    </>
  );
}
