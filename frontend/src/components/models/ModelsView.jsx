import { useEffect, useMemo, useRef } from "react";
import { BrainCircuit, CheckCircle2, CircleAlert, CircleX, Info, ShieldCheck } from "lucide-react";
import { formatNumber } from "../../lib/numbers";
import { Alert, EmptyState, PageHeader, Skeleton } from "../common/Primitives";
import SectionIndex from "../common/SectionIndex";
import { useSectionTracking } from "../../hooks/useSectionTracking";
import { AtlasSection, Evidence, FigureEvidence, KeyFigures } from "./ModelParts";
import { AnomalySection, ClusterSection, ForecastSection, TrendSection } from "./SectionsObserve";
import { DecisionSection, HeatSection, LandcoverSection } from "./SectionsDecide";
import { AirModelSections, PlantingFairSection } from "./SectionsAir";
import { useAirSummary } from "../../hooks/useAirSummary";
import { MODEL_SECTIONS } from "./sections";
import { useModelData } from "./useModelData";
import "../../styles/ml.css";


const CHECK_ICON = { ok: CheckCircle2, warning: CircleAlert, error: CircleX, info: Info };
const STATUS_TEXT = {
  ok: "All integrity checks pass",
  warning: "Integrity checks pass with warnings",
  stale: "Inputs changed since this run",
  error: "Integrity checks failed",
};

function formatRunTime(value) {
  if (!value) return "unknown";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "UTC" }) + " UTC";
}

function IntegritySection({ integrity, run, error }) {
  if (!integrity) {
    return (
      <AtlasSection id="integrity" index="01" title="Where these numbers come from">
        <Alert tone="warning" title="Integrity report unavailable">{error || "The provenance check could not be loaded."}</Alert>
      </AtlasSection>
    );
  }
  const counts = integrity.checks.reduce((acc, check) => ({ ...acc, [check.status]: (acc[check.status] || 0) + 1 }), {});
  const matched = integrity.inputs.filter((row) => row.status === "match").length;
  const versions = Object.entries(integrity.versions || {}).filter(([, value]) => value);
  const StatusIcon = integrity.status === "ok" ? ShieldCheck : integrity.status === "error" ? CircleX : CircleAlert;
  return (
    <AtlasSection
      id="integrity"
      index="01"
      title="Where these numbers come from"
      lede="Every page reads one saved pipeline run. Before anything is served, the API re-checks that run: required files, score arithmetic, constraints of the planting plans, and fingerprints of the input data. A mixed or edited run is refused rather than shown."
      meta={[`run ${formatRunTime(integrity.run_at_utc)}`, `seed ${run?.seed ?? "—"}`, `${integrity.checks.length} checks`]}
    >
      <div className={`integrity-banner integrity-banner--${integrity.status}`} role="status">
        <StatusIcon size={22} aria-hidden="true" />
        <div>
          <strong>{STATUS_TEXT[integrity.status] || integrity.status}</strong>
          <p>
            {counts.ok || 0} passed{counts.warning ? `, ${counts.warning} warning` : ""}{counts.error ? `, ${counts.error} failed` : ""}{counts.info ? `, ${counts.info} note` : ""}.
            {" "}{matched} recorded input fingerprint{matched === 1 ? "" : "s"} match the files on disk.
            {integrity.stale_inputs?.length ? ` Changed since the run: ${integrity.stale_inputs.join(", ")}.` : ""}
          </p>
        </div>
      </div>
      <div className="two-up">
        <ul className="check-list">
          {integrity.checks.map((check) => {
            const Icon = CHECK_ICON[check.status] || Info;
            return (
              <li key={`${check.id}-${check.label}`} className={`check-list__item is-${check.status}`}>
                <Icon size={16} aria-hidden="true" />
                <div>
                  <strong>{check.label}</strong>
                  <span>{check.detail}</span>
                </div>
                <span className="sr-only">Status: {check.status}</span>
              </li>
            );
          })}
        </ul>
        <div className="panel panel--plain">
          <h3 className="ml-subhead">Input fingerprints (SHA-256)</h3>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Input data fingerprints">
            <table className="data-table data-table--compact">
              <caption className="sr-only">Input files of the run, their recorded and current fingerprints</caption>
              <thead><tr><th scope="col">Input</th><th scope="col">Status</th><th scope="col">Fingerprint</th></tr></thead>
              <tbody>
                {integrity.inputs.map((row) => (
                  <tr key={row.name}>
                    <th scope="row">{row.name.replace(/^gee\//, "GEE · ")}</th>
                    <td>{{ match: "matches run", changed: "changed", missing: "missing", not_recorded: "not recorded by run", unknown_input: "unknown" }[row.status] || row.status}</td>
                    <td className="num mono-hash">{(row.current_sha256 || row.recorded_sha256 || "").slice(0, 12)}…</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {versions.length > 0 && (
            <p className="fine-print">Software recorded with the run: {versions.map(([name, value]) => `${name} ${value}`).join(" · ")}.</p>
          )}
          <p className="fine-print">Earth Engine exports marked "not recorded" were read by this run before export fingerprinting was added; their current hashes are shown for reference.</p>
        </div>
      </div>
    </AtlasSection>
  );
}

export default function ModelsView({ method, onSectionChange, onNavigate, onOpenCell, zoneNames }) {
  const data = useModelData();
  const air = useAirSummary();
  const rootRef = useRef(null);
  const summary = data.summary;
  const details = data.details;
  const figures = summary?.figures || [];
  const { active, jump } = useSectionTracking(rootRef, data.status === "ready" ? air.status : null, "overview");

  useEffect(() => { onSectionChange?.(active); }, [active, onSectionChange]);

  const headline = useMemo(() => (summary?.headline || []).slice(0, 4).map((item) => ({ label: item.label, value: item.value, note: item.detail })), [summary]);

  if (data.status === "loading") {
    return (
      <div className="view">
        <Skeleton className="skeleton--title" label="Loading model results" />
        <Skeleton className="skeleton--chart" />
      </div>
    );
  }
  if (data.status === "error") {
    return (
      <div className="view">
        <PageHeader id="view-title" eyebrow="Models & Validation" title="How the models were built and tested" />
        <Alert tone="error" title="Model results could not be loaded">{Object.values(data.errors).join(" ")}</Alert>
      </div>
    );
  }
  if (!summary?.available && !details?.available) {
    return (
      <div className="view">
        <PageHeader id="view-title" eyebrow="Models & Validation" title="How the models were built and tested" />
        <EmptyState title="No model results yet" icon={BrainCircuit}>{summary?.note || details?.note || "Run `python -m ml run` in the backend folder."}</EmptyState>
      </div>
    );
  }

  return (
    <div className="view view--ml" ref={rootRef}>
      <PageHeader
        id="view-title"
        eyebrow="Models & Validation"
        title="Every model, its baseline and its limits"
        description="A data audit and eight analyses of satellite data (modules M0–M8) decide where greening is needed; four air-quality models (B1–B4) add regional context. Each model is scored against a simple baseline on data it did not train on, and every result below, including the ones that did not work, comes from a saved run."
      />
      <div className="models-layout">
        <SectionIndex sections={MODEL_SECTIONS} active={active} onJump={jump} route="models" />
        <div className="models-content">
          <AtlasSection id="overview" index="00" title="The run at a glance"
            lede={summary?.disclaimer}
            meta={[summary?.run?.run_at_utc ? `run ${formatRunTime(summary.run.run_at_utc)}` : null, details?.run?.seed !== undefined ? `seed ${details.run.seed}` : null, `${(details?.run?.modules || []).length} modules`]}>
            <KeyFigures items={headline} />
            {(summary?.model_cards || []).length > 0 && (
              <Evidence title="Model cards" meta={`${summary.model_cards.length} cards · method, data, validation, verdict`}>
                <div className="card-table table-scroll" tabIndex={0} role="region" aria-label="Model cards">
                  <table className="data-table data-table--compact">
                    <caption className="sr-only">One row per model: method, validation, baseline and verdict</caption>
                    <thead><tr><th scope="col">Module</th><th scope="col">Method</th><th scope="col">Validation</th><th scope="col">Compared with</th><th scope="col">Verdict</th></tr></thead>
                    <tbody>
                      {summary.model_cards.map((card) => (
                        <tr key={card.id}>
                          <th scope="row"><span className="tag">{card.id}</span> {card.name}</th>
                          <td>{card.method}</td>
                          <td>{card.validation}</td>
                          <td>{card.baseline}</td>
                          <td>{card.status || card.verdict}{card.limitations ? <><br /><span className="muted">Limits: {card.limitations}</span></> : null}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Evidence>
            )}
          </AtlasSection>

          <IntegritySection integrity={data.integrity} run={details?.run} error={data.errors.integrity} />
          {details?.available ? (
            <>
              <TrendSection index="02" audit={details.audit} trends={details.trends} figures={figures} />
              <ForecastSection index="03" forecast={details.forecast} figures={figures} onOpenCell={onOpenCell} />
              <ClusterSection index="04" clusters={details.clusters} figures={figures} />
              <AnomalySection index="05" anomalies={details.anomalies} figures={figures} zoneNames={zoneNames} onOpenCell={onOpenCell} />
              <LandcoverSection index="06" landcover={details.landcover} figures={figures} />
              <HeatSection index="07" heat={details.heat} figures={figures} />
              <DecisionSection index="08" decision={details.decision} method={method} figures={figures} onNavigate={onNavigate} />
            </>
          ) : (
            <Alert tone="warning" title="Detailed model results unavailable">{data.errors.details || details?.note}</Alert>
          )}

          <PlantingFairSection index="09" onNavigate={onNavigate} />
          <AirModelSections air={air} figures={figures} startIndex={10} onNavigate={onNavigate} />

          <AtlasSection id="figures" index="14" title="All saved figures" lede="The pipelines save a figure for each analysis. They are the report versions of the charts above; open any one at full size.">
            <FigureEvidence figures={figures} prefixes={["0", "1", "2"]} title={`Figure gallery (${figures.length})`} />
            <p className="source-line">Figures were saved by `python -m ml run` (M0–M8) and `python -m ml.air_models` (B1–B4) together with the JSON and CSV outputs that every number on this page is read from. {formatNumber(figures.length, 0)} files.</p>
          </AtlasSection>
        </div>
      </div>
    </div>
  );
}
