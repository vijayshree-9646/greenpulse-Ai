import { useMemo } from "react";
import { BellRing, CircleAlert, CircleX, Info, ShieldCheck, Trees } from "lucide-react";
import {
  OUTCOME_LABELS,
  STATIONS,
  lowHighText,
  outcomeCounts,
  seasonFacts,
  seasonRows,
  shareText,
  shortDate,
  stationEvaluation,
  warningBadge,
  warningOutcome,
} from "../../lib/air";
import { formatCount, formatNumber } from "../../lib/numbers";
import { Alert, EmptyState, Panel, SegmentedControl, Skeleton } from "../common/Primitives";
import { AirSeasonChart } from "../charts/AirModelCharts";
import { AtlasSection, Caveats, Evidence, KeyFigures, SourceLine, Verdict } from "../models/ModelParts";

const STATION_OPTIONS = STATIONS.map((value) => ({ value, label: value }));

function StationPicker({ station, setStation }) {
  return <SegmentedControl label="Monitor" value={station} onChange={setStation} options={STATION_OPTIONS} size="sm" />;
}

/** E. One CPCB monitor through the Oct-Nov 2026 holdout: observed against the model, CAMS and the average. */
export function StationSection({ season, station, setStation }) {
  const rows = useMemo(() => seasonRows(season.data?.series), [season.data]);
  const threshold = season.data?.threshold_ugm3 ?? 60;
  const facts = seasonFacts(rows, threshold);
  const errors = season.data?.errors || {};
  const coverage = season.data?.coverage || {};
  const train = season.data?.train_period;
  return (
    <AtlasSection
      id="station"
      index="E"
      title="Station-level evaluation, Oct–Nov 2026 holdout"
      lede={`Days the model had not seen. It was trained on every day ${train ? `from ${train[0]} to ${train[1]}` : "before 1 Oct 2026"}, including January–September 2026, and predicts each holdout day from that day's weather, fires and calendar.`}
      meta={[season.data?.station || station, coverage.observed_days ? `${coverage.observed_days} observed days` : null, coverage.last_observed ? `to ${coverage.last_observed}` : null]}
    >
      <div className="chart-toolbar">
        <p className="fine-print">Choose one of the four CPCB monitors in the holdout.</p>
        <StationPicker station={station} setStation={setStation} />
      </div>
      {season.status === "loading" ? (
        <Skeleton className="skeleton--chart" label="Loading the season" />
      ) : season.status === "error" ? (
        <Alert tone="error" title="Season unavailable">{season.error}</Alert>
      ) : rows.length ? (
        <>
          <KeyFigures
            items={[
              { label: "Model error (MAE)", value: formatNumber(errors.model?.mae, 1), unit: "µg/m³", note: `${errors.model?.days ?? facts.days} days` },
              { label: "Station-month average", value: formatNumber(errors.station_month_average?.mae, 1), unit: "µg/m³", note: "Baseline: same monitor, same month, training years" },
              { label: "CAMS (global model)", value: formatNumber(errors.cams?.mae, 1), unit: "µg/m³", note: errors.cams?.days ? `${errors.cams.days} days with CAMS` : "No CAMS values" },
              { label: `Days above ${formatNumber(threshold, 0)} µg/m³`, value: `${facts.unhealthyDays} / ${facts.days}`, note: `Observed mean ${formatNumber(facts.observedMean, 1)}, model mean ${formatNumber(facts.modelMean, 1)} µg/m³` },
            ]}
          />
          <figure className="chart-block">
            <figcaption>
              <strong>Daily PM2.5 at {season.data?.station || station}</strong>
              <span>Observed, the model, the model with fire features at zero and CAMS, µg/m³. The strip below counts upwind fire detections on the same days.</span>
            </figcaption>
            <AirSeasonChart rows={rows} station={station} threshold={threshold} />
          </figure>
          {coverage.missing_dates?.length > 0 && <p className="fine-print">Missing days: {coverage.missing_dates.map(shortDate).join(", ")}.</p>}
          <SourceLine>{season.data?.note}</SourceLine>
        </>
      ) : (
        <EmptyState title="No season data for this monitor" />
      )}
    </AtlasSection>
  );
}

function SkillTable({ caption, rows, prevalence }) {
  if (!rows?.length) return null;
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label={caption}>
      <table className="data-table data-table--compact">
        <caption>{caption}{prevalence !== null && prevalence !== undefined ? ` · ${shareText(prevalence)} of target days exceeded the threshold` : ""}</caption>
        <thead>
          <tr>
            <th scope="col">Method</th>
            <th scope="col" className="num">Precision</th>
            <th scope="col" className="num">Recall (hit rate)</th>
            <th scope="col" className="num">False-alarm ratio</th>
            <th scope="col" className="num">F1</th>
            <th scope="col" className="num">ROC-AUC</th>
            <th scope="col" className="num">Brier</th>
            <th scope="col" className="num">Pairs</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <th scope="row">{row.label}</th>
              <td className="num">{formatNumber(row.precision, 2)}</td>
              <td className="num">{formatNumber(row.recall ?? row.hit_rate, 2)}</td>
              <td className="num">{formatNumber(row.false_alarm_ratio, 2)}</td>
              <td className="num">{formatNumber(row.f1, 3)}</td>
              <td className="num">{row.probabilistic ? formatNumber(row.auc, 3) : "—"}</td>
              <td className="num">{row.probabilistic ? formatNumber(row.brier, 3) : "—"}</td>
              <td className="num">{formatCount(row.days)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** F. B2 as what it is: a historical evaluation of next-day exceedance probabilities with known outcomes. */
export function WarningSection({ warning, station, setStation }) {
  const skill = warning?.skill || {};
  const threshold = formatNumber(warning?.threshold_ugm3 ?? 60, 0);
  const evaluation = stationEvaluation(warning?.evaluation, station);
  const counts = outcomeCounts(evaluation?.counts);
  const allCounts = (warning?.evaluation || []).map((row) => ({ station: row.station_short, ...outcomeCounts(row.counts) }));
  return (
    <AtlasSection
      id="warning"
      index="F"
      title="Historical next-day warning evaluation"
      lede={`For each issue day t the classifier gives the probability that the daily mean on target day t+1 exceeds ${threshold} µg/m³. Every target day below is in the past and its outcome is known, so this measures skill; it is not a forecast for tomorrow.`}
      meta={[warning?.issue_dates ? `issued ${shortDate(warning.issue_dates[0])} – ${shortDate(warning.issue_dates[1])} 2026` : null, skill.pairs_holdout ? `${skill.pairs_holdout} holdout pairs` : null, warning?.probability_model ? `probabilities: ${warning.probability_model}` : null]}
    >
      <Alert tone="warning" title="Not a live forecast">{(warning?.note || "").replace(/^Not a live forecast:\s*(.)/i, (_, first) => first.toUpperCase())}</Alert>
      <p className="fine-print">{warning?.event_definition}</p>

      <div className="air-warning-grid">
        {(warning?.stations || []).map((row) => {
          const badge = warningBadge(row.probability_unhealthy_next_day);
          const outcome = warningOutcome(row);
          return (
            <Panel as="article" key={row.station} className="air-warning" aria-label={`${row.station_short}: latest historical pair`}>
              <div className="air-warning__head">
                <h3>{row.station_short}</h3>
                <span className={`badge badge--${badge.tone}`}>
                  <BellRing size={13} aria-hidden="true" />
                  {badge.label}
                </span>
              </div>
              <p className="air-warning__value">
                {shareText(row.probability_unhealthy_next_day)}
                <span> probability of exceedance</span>
              </p>
              <p className="air-small">{row.date_label} · issue-day PM2.5 {formatNumber(row.pm25_today, 1)} µg/m³</p>
              {outcome && <p className="air-small">{outcome.text}: {OUTCOME_LABELS[row.outcome] || (outcome.correct ? "correct" : "wrong")}</p>}
            </Panel>
          );
        })}
      </div>

      {allCounts.length > 0 && (
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Outcome counts by monitor">
          <table className="data-table data-table--compact">
            <caption>Outcomes on the holdout by monitor (probability ≥ 0.5 counts as a warning)</caption>
            <thead><tr><th scope="col">Monitor</th><th scope="col" className="num">Hits</th><th scope="col" className="num">Misses</th><th scope="col" className="num">False alarms</th><th scope="col" className="num">Correct no</th><th scope="col" className="num">Pairs</th></tr></thead>
            <tbody>
              {allCounts.map((row) => (
                <tr key={row.station}>
                  <th scope="row">{row.station}</th>
                  <td className="num">{row.hit}</td><td className="num">{row.miss}</td><td className="num">{row.falseAlarm}</td><td className="num">{row.correctNo}</td><td className="num">{row.total}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <SkillTable caption={`Oct–Nov 2026 holdout (${skill.pairs_holdout ?? "—"} pairs)`} rows={skill.oct_nov_2026} prevalence={skill.prevalence_holdout} />
      <Verdict tone="mixed" label="No clear winner">{skill.selection?.note || skill.note}</Verdict>

      <Evidence title={`Every holdout pair at ${station}`} meta={evaluation ? `${counts.total} pairs · ${counts.hit} hits, ${counts.miss} misses, ${counts.falseAlarm} false alarms` : "select a monitor"}>
        <div className="chart-toolbar">
          <p className="fine-print">Issue date, target date, probability and the observed outcome.</p>
          <StationPicker station={station} setStation={setStation} />
        </div>
        {evaluation ? (
          <div className="table-scroll table-scroll--tall" tabIndex={0} role="region" aria-label={`Holdout pairs at ${station}`}>
            <table className="data-table data-table--compact">
              <thead>
                <tr><th scope="col">Issue date</th><th scope="col">Target date</th><th scope="col" className="num">Issue-day PM2.5</th><th scope="col" className="num">Probability</th><th scope="col" className="num">Observed target-day PM2.5</th><th scope="col">Outcome</th></tr>
              </thead>
              <tbody>
                {evaluation.days.map((day) => (
                  <tr key={day.issue_date}>
                    <td>{day.issue_date}</td>
                    <td>{day.target_date}</td>
                    <td className="num">{formatNumber(day.pm25_issue_day, 1)}</td>
                    <td className="num">{formatNumber(day.probability, 2)}</td>
                    <td className="num">{formatNumber(day.observed_target_pm25, 1)}</td>
                    <td><span className={`outcome outcome--${String(day.outcome).replace(/\s+/g, "-")}`}>{OUTCOME_LABELS[day.outcome] || day.outcome}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="fine-print">No holdout pairs for this monitor.</p>
        )}
      </Evidence>
      <Evidence title="All years (leave one year out)" meta={`${formatCount(skill.pairs_total)} pairs`}>
        <SkillTable caption="Each target year predicted by a model trained on the other years" rows={skill.all_years} prevalence={skill.prevalence_all} />
        <Caveats items={[skill.split_rule ? `Train/holdout split: ${skill.split_rule}.` : null, "Recall = hit rate: the share of exceedance days that were warned. False-alarm ratio: the share of warnings that were wrong. Brier: mean squared error of the probability (lower is better)."]} />
      </Evidence>
    </AtlasSection>
  );
}

/** G. B3 for the plan selected anywhere in the app: requested vs allocated trees drive the estimate. */
export function TreesSection({ fallback, plan, planStatus, budgets = [], budget, onBudgetChange, onNavigate }) {
  const benefit = plan?.air_benefit && plan.air_benefit.status === "done" ? plan.air_benefit : null;
  const options = budgets.map((value) => ({ value, label: String(value) }));
  const existing = benefit?.existing_removal_kg_per_year || fallback?.campus_kg_per_year;
  return (
    <AtlasSection
      id="trees"
      index="G"
      title="Trees and air, for the selected planting plan"
      lede="How much PM2.5 the new canopy could deposit on its leaves each year once mature, under low, central and high assumptions. The plan is the same one shown on the Planting Optimizer and the map."
      meta={[benefit ? `${benefit.allocated_trees} of ${benefit.requested_trees} trees allocated` : null, benefit?.solver_status ? `solver: ${benefit.solver_status}` : null, "dry deposition (i-Tree style)"]}
    >
      {options.length > 0 && (
        <div className="chart-toolbar">
          <p className="fine-print">Tree budget (shared with the Planting Optimizer)</p>
          <SegmentedControl label="Tree budget" value={budget} onChange={onBudgetChange} options={options} size="sm" />
        </div>
      )}
      {planStatus === "loading" && !benefit ? (
        <Skeleton className="skeleton--chart" label="Loading the planting plan" />
      ) : benefit ? (
        <>
          <KeyFigures
            items={[
              { label: "Allocated trees", value: `${benefit.allocated_trees}`, note: `requested ${benefit.requested_trees} · ${benefit.sites} sites` },
              { label: "New canopy", value: formatCount(benefit.new_canopy_m2), unit: "m²", note: `${benefit.canopy_m2_per_tree} m² per mature tree` },
              { label: "PM2.5 deposited (central)", value: formatNumber(benefit.removal_kg_per_year?.central, 1), unit: "kg/yr", note: `range ${lowHighText(benefit.removal_kg_per_year, 1)}` },
              { label: "Relative to existing canopy", value: `${formatNumber(benefit.share_of_existing_central_pct, 2)}%`, note: `existing ${formatCount(benefit.existing_canopy_m2)} m² ≈ ${formatNumber(existing?.central, 0)} kg/yr (central)` },
            ]}
          />
          {benefit.zero_trees_note && <p className="fine-print">{benefit.zero_trees_note}</p>}
          <Verdict tone="info" label="How to read it">{benefit.interpretation}</Verdict>
          <Evidence title="Assumptions" meta="deposition velocity, leaf area, resuspension">
            <ul className="caveat-list">
              <li>Deposition velocity {benefit.assumptions?.deposition_velocity_cm_s?.join(" / ")} cm/s and leaf area index {benefit.assumptions?.leaf_area_index?.join(" / ")} (low / central / high); {shareText(benefit.assumptions?.resuspension_share)} resuspended.</li>
              <li>Concentration {formatNumber(benefit.concentration_ugm3, 1)} µg/m³: {benefit.concentration_source}.</li>
              <li>{benefit.assumptions?.scenarios}.</li>
              <li>Runs: decision engine {benefit.decision_run_at_utc || "—"}; air-quality models {benefit.air_run_generated_at || "—"}.</li>
            </ul>
          </Evidence>
        </>
      ) : plan?.air_benefit?.status === "unavailable" || fallback?.status === "unavailable" ? (
        <Alert tone="warning" title="Tree estimate unavailable">{plan?.air_benefit?.note || fallback?.note}</Alert>
      ) : fallback ? (
        <>
          <Alert tone="warning" title="Plan-linked estimate unavailable">The planting plan could not be loaded, so the saved 200-tree estimate is shown.</Alert>
          <KeyFigures
            items={[
              { label: "200-tree plan (central)", value: formatNumber(fallback.plan_kg_per_year?.central, 1), unit: "kg/yr", note: `range ${lowHighText(fallback.plan_kg_per_year, 1)}` },
              { label: "Existing canopy", value: formatNumber(fallback.campus_kg_per_year?.central, 0), unit: "kg/yr", note: `${formatNumber(fallback.campus_canopy_ha, 0)} ha · range ${lowHighText(fallback.campus_kg_per_year, 0)}` },
            ]}
          />
          <Verdict tone="info" label="How to read it">{fallback.interpretation}</Verdict>
        </>
      ) : (
        <EmptyState title="No tree estimate" icon={Trees} />
      )}
      {onNavigate && (
        <p className="fine-print">
          <a href="#/planting" onClick={(event) => { event.preventDefault(); onNavigate("planting"); }}>Open this plan in the Planting Optimizer</a> to see its sites, the solver status and the fair baseline comparison.
        </p>
      )}
    </AtlasSection>
  );
}

const RUN_ICON = { ok: ShieldCheck, warning: CircleAlert, error: CircleX, info: Info };

/** H. How B1 was tested, the run's integrity, the limits and the data sources. */
export function ValidationSection({ summary }) {
  const drivers = summary.drivers || {};
  const baselines = drivers.baselines || [];
  const loso = drivers.leave_stations_out || {};
  const forward = drivers.forward_chaining;
  const run = summary.run || {};
  const RunIcon = RUN_ICON[run.integrity_status] || Info;
  const train = drivers.train_period_for_holdout;
  return (
    <AtlasSection
      id="validation"
      index="H"
      title="Validation and methodology"
      lede={drivers.validation}
      meta={[run.generated_at ? `air run ${run.generated_at.slice(0, 16).replace("T", " ")} UTC` : null, train ? `holdout model trained ${train[0]} – ${train[1]}` : null, `beats the average in ${drivers.years_model_beats_average || "—"} seasons`]}
    >
      <div className={`integrity-banner integrity-banner--${run.integrity_status || "info"}`} role="status">
        <RunIcon size={22} aria-hidden="true" />
        <div>
          <strong>Air-quality run integrity: {run.integrity_status || "unknown"}</strong>
          <p>{(run.known_issues || []).length ? "Known issues in this saved run:" : "No known issues recorded."}</p>
          {(run.known_issues || []).length > 0 && (
            <ul className="caveat-list">
              {run.known_issues.map((issue) => <li key={issue.id}><strong>{issue.label}</strong> ({issue.status}): {issue.detail}</li>)}
            </ul>
          )}
        </div>
      </div>

      <div className="table-scroll" tabIndex={0} role="region" aria-label="Daily PM2.5 model against baselines">
        <table className="data-table data-table--compact">
          <caption>Mean absolute error, µg/m³ (lower is better). Columns are different tests; do not compare across them.</caption>
          <thead>
            <tr>
              <th scope="col">Method</th>
              <th scope="col" className="num">All days (LOYO)</th>
              <th scope="col" className="num">Oct–Nov (LOYO)</th>
              <th scope="col" className="num">Oct–Nov, days with CAMS</th>
              <th scope="col" className="num">Oct–Nov 2026 holdout</th>
            </tr>
          </thead>
          <tbody>
            {baselines.map((row) => (
              <tr key={row.key}>
                <th scope="row">{row.label}</th>
                <td className="num">{formatNumber(row.mae_all, 1)}</td>
                <td className="num">{formatNumber(row.mae_oct_nov, 1)}</td>
                <td className="num">{formatNumber(row.mae_oct_nov_same_days_as_cams, 1)}</td>
                <td className="num">{formatNumber(row.mae_2026_holdout ?? row.mae_2026_unseen, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine-print">{drivers.leave_one_year_out_note} {drivers.data?.cams_note}</p>

      <div className="two-up">
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Leave stations out">
          <table className="data-table data-table--compact">
            <caption>Leave monitors out (5 folds): can the model predict a monitor it never saw?</caption>
            <thead><tr><th scope="col">Method</th><th scope="col" className="num">MAE</th><th scope="col" className="num">R²</th></tr></thead>
            <tbody>
              {Object.entries(loso).filter(([, value]) => value && typeof value === "object").map(([key, value]) => (
                <tr key={key}>
                  <th scope="row">{{ gradient_boosting: "Gradient boosting", linear_ridge: "Linear model (ridge)", monthly_climatology: "Monthly average" }[key] || key}</th>
                  <td className="num">{formatNumber(value.mae, 2)}</td>
                  <td className="num">{formatNumber(value.r2, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {drivers.leave_stations_out_issue && <p className="fine-print">{drivers.leave_stations_out_issue}</p>}
        </div>
        {forward?.pooled ? (
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Forward chaining">
            <table className="data-table data-table--compact">
              <caption>Forward chaining: each year predicted only from earlier years</caption>
              <thead><tr><th scope="col">Method</th><th scope="col" className="num">MAE, all days</th><th scope="col" className="num">MAE, Oct–Nov</th></tr></thead>
              <tbody>
                {Object.entries(forward.pooled).map(([key, value]) => (
                  <tr key={key}>
                    <th scope="row">{key.replace(/_/g, " ")}</th>
                    <td className="num">{formatNumber(value?.all?.mae, 2)}</td>
                    <td className="num">{formatNumber(value?.burn_season?.mae, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="fine-print">Forward chaining (training only on earlier years) is not part of this saved run. Runs of the air pipeline from 4 Dec 2026 onward include it.</p>
        )}
      </div>

      <Evidence title="Limits" meta={`${(summary.limits || []).length} items`} open>
        <Caveats items={summary.limits || []} />
      </Evidence>
      <Evidence title="Data sources" meta={`${(summary.sources || []).length} sources`}>
        <ul className="caveat-list">
          {(summary.sources || []).map((source) => (
            <li key={source.name}><strong>{source.name}</strong> ({source.kind}; {source.period}): {source.detail}</li>
          ))}
        </ul>
      </Evidence>
      <SourceLine>Model cards B1–B4 and figures 20–24 are also on the Models &amp; Validation page. {summary.disclaimer}</SourceLine>
    </AtlasSection>
  );
}
