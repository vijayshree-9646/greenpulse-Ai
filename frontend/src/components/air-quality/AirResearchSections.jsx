import { useMemo, useState } from "react";
import {
  burnSeasonRows,
  changeText,
  coverageTable,
  fixedWindowRows,
  pValueText,
  shapGroups,
  shareText,
  trendRows,
} from "../../lib/air";
import { formatCount, formatNumber } from "../../lib/numbers";
import { EmptyState, SegmentedControl } from "../common/Primitives";
import HBarChart from "../charts/HBarChart";
import { BurnSeasonChart, FireTrendSmallMultiples } from "../charts/AirModelCharts";
import { AtlasSection, Caveats, Evidence, KeyFigures, SourceLine, Verdict } from "../models/ModelParts";

/** B. Which monitors exist, what each contributes, and how the assembled data became the modelling data. */
export function NetworkSection({ network, summary, burn }) {
  const audit = network?.audit || summary?.data_audit || null;
  const monitors = useMemo(
    () => [...(network?.monitors || [])].sort((a, b) => Number(b.in_2026_holdout) - Number(a.in_2026_holdout) || (b.station_days || 0) - (a.station_days || 0)),
    [network]
  );
  const coverage = useMemo(() => coverageTable(burn?.coverage_days_by_station_year), [burn]);
  const dropped = audit?.dropped || {};
  const excluded = Object.entries(dropped.excluded_monitors || {});
  return (
    <AtlasSection
      id="network"
      index="B"
      title="Monitoring network and coverage"
      lede="Every number below comes from reference monitors that measure regional air. None is on the campus, so PM2.5 cannot rank campus cells; it stays context."
      meta={[
        audit ? `${formatNumber(audit.modelling?.monitors, 0)} monitors modelled` : null,
        audit?.modelling?.dates ? `${audit.modelling.dates[0]} to ${audit.modelling.dates[1]}` : null,
      ]}
    >
      {audit && (
        <KeyFigures
          items={[
            { label: "Assembled station-days", value: formatCount(audit.assembled?.station_days), note: `${audit.assembled?.monitors} monitors · CPCB ${formatCount(audit.assembled?.by_source?.cpcb)}, OpenAQ ${formatCount(audit.assembled?.by_source?.openaq)}` },
            { label: "Used for modelling", value: formatCount(audit.modelling?.station_days), note: `${audit.modelling?.monitors} monitors · to ${audit.modelling?.dates?.[1] || "—"}` },
            { label: "Excluded monitor", value: excluded.length ? formatNumber(excluded[0][1], 0) : "0", unit: "days", note: excluded.length ? `${excluded.map(([name]) => name).join(", ")}: outside the Punjab / Haryana context` : "None" },
            { label: "Dropped without weather", value: formatNumber(dropped.without_weather, 0), unit: "days", note: dropped.without_weather_dates?.length ? `${dropped.without_weather_dates[0]} to ${dropped.without_weather_dates.at(-1)} (ERA5 trails real time)` : null },
          ]}
        />
      )}

      {coverage.rows.length > 0 && (
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Burning-season coverage of the four CPCB monitors">
          <table className="data-table data-table--compact coverage-table">
            <caption>Days with a valid daily mean in October–November, by year (61 possible; 2026 ends on 28 Nov)</caption>
            <thead>
              <tr>
                <th scope="col">Year</th>
                {coverage.stations.map((station) => <th scope="col" className="num" key={station}>{station}</th>)}
              </tr>
            </thead>
            <tbody>
              {coverage.rows.map((row) => (
                <tr key={row.year}>
                  <th scope="row">{row.year}</th>
                  {row.cells.map((days, i) => (
                    <td className={`num${days !== null && days < 50 ? " is-low" : ""}`} key={coverage.stations[i]}>{days ?? "—"}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {monitors.length > 0 ? (
        <Evidence title="All monitors" meta={`${monitors.length} monitors · source, coverage, holdout`}>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Monitors used by the air-quality models">
            <table className="data-table data-table--compact">
              <thead>
                <tr>
                  <th scope="col">Monitor</th>
                  <th scope="col">Source</th>
                  <th scope="col" className="num">Station-days</th>
                  <th scope="col">Period</th>
                  <th scope="col" className="num">Oct–Nov days</th>
                  <th scope="col">2026 holdout</th>
                </tr>
              </thead>
              <tbody>
                {monitors.map((row) => (
                  <tr key={row.location_id ?? row.name}>
                    <th scope="row">{row.name}</th>
                    <td>{row.source === "cpcb" ? "CPCB CAAQMS" : "OpenAQ"}</td>
                    <td className="num">{formatCount(row.station_days)}</td>
                    <td>{row.first_date} – {row.last_date}</td>
                    <td className="num">{formatNumber(row.oct_nov_days, 0)}</td>
                    <td>{row.in_2026_holdout ? "Yes" : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <SourceLine>{network?.note}</SourceLine>
        </Evidence>
      ) : (
        <p className="fine-print">The monitor list is unavailable from this API; the audit above still applies.</p>
      )}
      {audit?.rules?.length > 0 && <Caveats items={audit.rules} />}
    </AtlasSection>
  );
}

/** C. B1 drivers: the fire-feature sensitivity, what the model relies on, and the yearly picture. */
export function DriversSection({ summary, burn }) {
  const drivers = summary.drivers || {};
  const fire = drivers.fire_contribution || {};
  const fire2026 = drivers.fire_contribution_2026 || {};
  const shap = shapGroups(drivers.shap_groups_oct_nov);
  const rows = useMemo(() => burnSeasonRows(burn?.rows), [burn]);
  const diagnostics = fire.diagnostics || {};
  return (
    <AtlasSection
      id="drivers"
      index="C"
      title="What drives October–November PM2.5"
      lede="A gradient-boosting model of daily PM2.5 at 24 monitors (B1) is asked a what-if: predict the same days again with every fire feature set to zero. The gap is a model sensitivity, not a measured share of the smoke."
      meta={[`${formatCount(drivers.data?.station_days)} station-days`, `${formatCount(fire.burn_days)} Oct–Nov days`, "leave-one-year-out"]}
    >
      <KeyFigures
        items={[
          { label: "Fire-feature sensitivity", value: shareText(fire.share_of_oct_nov_pm25), note: `${formatNumber(fire.ugm3_all_stations, 1)} µg/m³ of modelled Oct–Nov PM2.5, all monitors` },
          { label: "Patiala", value: formatNumber(fire.ugm3_patiala, 1), unit: "µg/m³", note: "Nearest monitor to the campus" },
          { label: "Smoky days", value: formatNumber(fire.ugm3_smoky_days, 1), unit: "µg/m³", note: fire.smoky_day_definition },
          { label: "2026 holdout", value: shareText(fire2026.share_of_predicted_pm25), note: `${formatNumber(fire2026.mean_ugm3_all_stations, 1)} µg/m³ on days the model had not seen` },
        ]}
      />
      <Verdict tone="mixed" label="How to read it">{fire.interpretation}</Verdict>

      <div className="two-up">
        <figure className="chart-block">
          <figcaption>
            <strong>October–November PM2.5 by year</strong>
            <span>Bars: the model with fire features at zero, plus the fire-feature sensitivity. Dots: the observed mean at the four CPCB monitors. Each year is predicted by a model trained on the other years.</span>
          </figcaption>
          {rows.length ? <BurnSeasonChart rows={rows} /> : <EmptyState title="No yearly results" />}
        </figure>
        <HBarChart
          title="What the model relies on (SHAP)"
          subtitle="Share of mean |SHAP| by feature group, Oct–Nov days"
          rows={shap.map((group) => ({ key: group.key, label: group.label, value: group.share * 100, highlight: group.key === "fires" }))}
          unit="%"
          digits={0}
          labelWidth={150}
          footnote={drivers.shap_definition}
        />
      </div>

      <Evidence title="Diagnostics of the zero-fire scenario" meta="support, sign, uncertainty">
        <ul className="caveat-list">
          <li>Only {shareText(fire.support_days_with_all_fire_features_zero, 1)} of burning-season days have every fire feature at zero, so "no fires" lies outside most of the conditions the model learned from.</li>
          {fire.negative_contribution_day_share_2026_holdout !== null && fire.negative_contribution_day_share_2026_holdout !== undefined && (
            <li>On {shareText(fire.negative_contribution_day_share_2026_holdout, 1)} of 2026 holdout days the model predicts more PM2.5 with fire features at zero: a reminder that this is a model response, not a physical subtraction.</li>
          )}
          {diagnostics.share_year_bootstrap_ci95 && (
            <li>Year-block bootstrap 95% interval for the share: {shareText(diagnostics.share_year_bootstrap_ci95[0], 1)}–{shareText(diagnostics.share_year_bootstrap_ci95[1], 1)}.</li>
          )}
          <li>{fire.method}.</li>
        </ul>
      </Evidence>
    </AtlasSection>
  );
}

/** D. B4: fixed windows, station balancing and separate fire and PM2.5 panels. */
export function ResearchSection({ trend, burn }) {
  const rows = useMemo(() => burnSeasonRows(burn?.rows), [burn]);
  const regional = burn?.fixed_window?.station_balanced_yearly || trend?.fixed_window?.station_balanced_yearly || null;
  const [fireBasis, setFireBasis] = useState("station");
  const fixedRows = useMemo(() => fixedWindowRows(burn?.fixed_window_observed?.station_balanced_observed_pm25), [burn]);
  const regionalRows = useMemo(
    () => (regional || []).map((row) => ({ year: String(row.year), regionalFires: row.unique_regional_fires_200km ?? null, observed: row.observed_pm25, fireContribution: row.fire_part, otherPm25: row.non_fire_pm25 })),
    [regional]
  );
  const change = trend?.change_pct || burn?.change_pct || {};
  const tests = trendRows(burn?.fixed_window?.trends || trend?.fixed_window?.trends || burn?.trends || trend?.trends, burn?.labels || trend?.labels);
  const useRegional = fireBasis === "regional" && regionalRows.length > 0;
  return (
    <AtlasSection
      id="trend"
      index="D"
      title="Fewer crop fires, cleaner air?"
      lede={trend?.finding_detail || burn?.finding_detail}
      meta={[`${rows.length} burning seasons`, "Mann-Kendall + Sen slope", burn?.stations?.length ? `${burn.stations.length} CPCB monitors` : null]}
    >
      <p className="air-finding">{trend?.finding || burn?.finding}</p>
      <KeyFigures
        items={[
          { label: "Fires within 200 km", value: changeText(change.fires_200km), note: "2018–19 to 2025–26, station-local counts" },
          { label: "Fire-feature sensitivity", value: changeText(change.fire_part), note: "Model estimate" },
          { label: "Observed Oct–Nov PM2.5", value: changeText(change.observed_pm25), note: "Measured" },
          { label: "Observed minus fire part", value: changeText(change.non_fire_pm25), note: "Other sources, weather and model error" },
        ]}
      />

      <div className="chart-toolbar">
        <p className="fine-print">
          {useRegional
            ? "Unique regional detections: each fire counted once if it is within 200 km of any of the four monitors."
            : burn?.labels?.fires_200km || "Fires within 200 km of each monitor, averaged per station-day."}
        </p>
        {regionalRows.length > 0 && (
          <SegmentedControl
            label="Fire count basis"
            size="sm"
            value={fireBasis}
            onChange={setFireBasis}
            options={[{ value: "station", label: "Per monitor" }, { value: "regional", label: "Unique regional" }]}
          />
        )}
      </div>
      {rows.length ? (
        <FireTrendSmallMultiples
          rows={useRegional ? regionalRows : rows}
          fireKey={useRegional ? "regionalFires" : "firesPerDay"}
          fireLabel={useRegional ? "Unique fire detections within 200 km of any monitor, Oct 1 – Nov 28" : "Fires within 200 km of each monitor (mean per station-day)"}
          fireUnit={useRegional ? "detections" : "per station-day"}
        />
      ) : (
        <EmptyState title="No yearly results" />
      )}

      <div className="two-up">
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Trend tests">
          <table className="data-table data-table--compact trend-table">
            <caption>Trend tests, nine seasons {burn?.fixed_window || trend?.fixed_window ? "(fixed window 1 Oct – 28 Nov, monitors weighted equally)" : "(all Oct–Nov days)"}</caption>
            <thead><tr><th scope="col">Series</th><th scope="col" className="num">Sen slope / yr</th><th scope="col">Mann-Kendall</th></tr></thead>
            <tbody>
              {tests.map((row) => (
                <tr key={row.key}>
                  <th scope="row">{row.label}</th>
                  <td className="num">{row.unit === "share" ? `${formatNumber((row.slope ?? 0) * 100, 1, { signed: true })} pts` : formatNumber(row.slope, row.unit === "detections" ? 0 : 2, { signed: true })}{row.unit === "µg/m³" ? " µg/m³" : ""}</td>
                  <td>{pValueText(row.p)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {fixedRows.length > 0 && (
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Observed PM2.5 in a fixed window">
            <table className="data-table data-table--compact">
              <caption>Observed PM2.5, {burn?.fixed_window_observed?.window || "fixed window"}, each monitor weighted equally (µg/m³)</caption>
              <thead><tr>{fixedRows.map((row) => <th scope="col" className="num" key={row.year}>{row.year}</th>)}</tr></thead>
              <tbody><tr>{fixedRows.map((row) => <td className="num" key={row.year}>{formatNumber(row.observed, 1)}</td>)}</tr></tbody>
            </table>
          </div>
        )}
      </div>
      <Caveats items={[burn?.note || trend?.note, burn?.labels?.non_fire_pm25 ? `"Observed minus fire part" = ${burn.labels.non_fire_pm25}.` : null, "A non-significant trend is not evidence of no effect: nine seasons give little statistical power."]} />
    </AtlasSection>
  );
}
