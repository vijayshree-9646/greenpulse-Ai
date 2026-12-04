import { useMemo } from "react";
import { Download, Map as MapIcon, MapPin } from "lucide-react";
import { useFairComparison } from "../../hooks/useFairComparison";
import { lowHighText } from "../../lib/air";
import { downloadPlanCsv } from "../../lib/exports";
import { formatCount, formatNumber } from "../../lib/numbers";
import { BASELINE_LABELS, fairRows, fairVerdict, gainText } from "../../lib/planting";
import HBarChart from "../charts/HBarChart";
import { Alert, EmptyState, PageHeader, SegmentedControl, Skeleton } from "../common/Primitives";
import { AtlasSection, Caveats, Evidence, KeyFigures, Verdict } from "../models/ModelParts";
import { useModelData } from "../models/useModelData";
import "../../styles/ml.css";

/**
 * Planning · Planting Optimizer. Every plan is precomputed by the offline mixed-integer optimiser
 * (one per tree budget); the page only selects and explains one. Baselines obey the same constraints
 * and every plan is re-validated by the API; the old unconstrained greedy is kept only as a reference.
 */
export default function PlantingOptimizer({ budgets = [], budget, onBudgetChange, planState, zoneNames, onShowOnMap, onShowCell, onNavigate, engineAvailable = true }) {
  const ml = useModelData(["details"]);
  const fairAll = useFairComparison(engineAvailable);
  const decision = ml.details?.decision;
  const plan = planState?.plan;
  const switching = planState?.status === "loading"; // the previous budget's plan is still on screen
  const metrics = plan?.metrics || {};
  const assumptions = plan?.assumptions || decision?.planting?.assumptions || {};
  const capShare = assumptions.max_zone_share_of_trees ?? 0.4;
  const minSite = assumptions.min_trees_per_site ?? 10;
  const sites = plan?.sites || [];
  const requested = plan?.requested_trees ?? plan?.tree_budget ?? null;
  const allocated = plan?.allocated_trees ?? metrics.trees ?? null;
  const fair = plan?.fair_comparison || null;
  const verdict = fairVerdict(fair);
  const air = plan?.air_benefit?.status === "done" ? plan.air_benefit : null;
  const rows = useMemo(() => fairRows(fairAll.data?.budgets), [fairAll.data]);

  const zoneRows = Object.entries(plan?.trees_by_zone || {})
    .sort((a, b) => b[1] - a[1])
    .map(([zone, count]) => ({ key: zone, label: `${zone} · ${zoneNames?.get?.(zone) || ""}`.replace(/ · $/, ""), value: count }));
  const priorityRows = rows.map((row) => ({ key: `p${row.trees}`, label: `${row.trees} trees`, value: row.gainPriority, highlight: Number(row.trees) === Number(budget) }));
  const benefitRows = rows.map((row) => ({ key: `b${row.trees}`, label: `${row.trees} trees`, value: row.gainBenefit, highlight: Number(row.trees) === Number(budget) }));

  if (!engineAvailable) {
    return (
      <div className="view">
        <PageHeader id="view-title" eyebrow="Planning · Planting Optimizer" title="Planting Optimizer" />
        <EmptyState title="Decision engine unavailable">The saved ML run is missing or failed its integrity checks, so no plan is shown.</EmptyState>
      </div>
    );
  }

  return (
    <div className="view view--planting">
      <PageHeader
        id="view-title"
        eyebrow="Planning · Planting Optimizer"
        title={budget ? `Where would ${budget} trees do the most good?` : "Where would new trees do the most good?"}
        description={`A mixed-integer optimiser picks sites that maximise priority-weighted surface cooling, with at least ${minSite} trees per site, no zone above ${Math.round(capShare * 100)}% of the trees, and no more trees than a cell has open ground for. Plans use the official AHP priorities and are modelled estimates for ground review, not approved planting sites.`}
        actions={
          <>
            <button type="button" className="button button--secondary" onClick={onShowOnMap} disabled={!plan || switching}><MapIcon size={15} aria-hidden="true" /> Show plan on map</button>
            <button type="button" className="button button--secondary" onClick={() => downloadPlanCsv(plan)} disabled={!plan || switching}><Download size={15} aria-hidden="true" /> Plan CSV</button>
          </>
        }
      />
      <div className="budget-bar">
        <span className="budget-bar__label">Tree budget</span>
        <SegmentedControl label="Number of trees" options={budgets.map((value) => ({ value, label: `${value} trees` }))} value={budget} onChange={onBudgetChange} />
        <span className="budget-bar__note">Precomputed plans, shared with the map and the Air Quality page; nothing is optimised in the browser.</span>
      </div>
      {planState?.status === "error" && <Alert tone="error" title="Plan unavailable">{planState.error}</Alert>}
      {planState?.status === "loading" && !plan && <Skeleton className="skeleton--chart" label="Loading plan" />}

      {plan && (
        <AtlasSection id="plan" index="01" title={`The ${plan.tree_budget}-tree plan`}
          lede="What the optimiser chose for this budget, and what the cooling model says it could do once the canopy has grown (about five years)."
          meta={[`${plan.solver || "MILP"}`, `status: ${plan.solver_status || metrics.milp_status || "—"}`, `${sites.length} sites`]}>
          <KeyFigures items={[
            { label: "Allocated / requested", value: `${allocated ?? "—"} / ${requested ?? "—"}`, unit: "trees", note: `${metrics.sites ?? sites.length} sites · ${formatCount((allocated ?? 0) * (assumptions.canopy_m2_per_tree ?? 25))} m² of modelled canopy` },
            { label: "Planted cells", value: formatNumber(metrics.mean_cooling_in_planted_cells_c, 2, { signed: true }), unit: "°C LST", note: "Modelled mean change in summer surface temperature where trees go" },
            { label: "Campus average", value: formatNumber(metrics.campus_mean_cooling_c, 3, { signed: true }), unit: "°C LST", note: metrics.campus_mean_cooling_ci95_low_c !== undefined ? `95% CI ${formatNumber(metrics.campus_mean_cooling_ci95_low_c, 3)} to ${formatNumber(metrics.campus_mean_cooling_ci95_high_c, 3)}: the effect is local` : "The effect is local" },
            { label: "PM2.5 deposited (B3)", value: air ? formatNumber(air.removal_kg_per_year?.central, 1) : "—", unit: "kg/yr", note: air ? `conditional estimate, range ${lowHighText(air.removal_kg_per_year, 1)}` : "Air-quality results unavailable" },
          ]} />
          {verdict && <Verdict tone={verdict.tone} label={verdict.label}>{verdict.text}</Verdict>}
          {requested !== null && allocated !== null && allocated < requested && (
            <Alert tone="warning" title="Fewer trees allocated than requested">
              The constraints leave room for {allocated} of the {requested} requested trees. The plan is not padded to reach the budget.
            </Alert>
          )}
          <div className="two-up">
            <HBarChart title="Trees by zone" subtitle={`Dashed line: the ${Math.round(capShare * 100)}% cap (${formatNumber((allocated ?? 0) * capShare, 0)} trees)`} rows={zoneRows}
              unit="trees" digits={0} labelWidth={180} reference={{ value: (allocated ?? 0) * capShare, label: `${Math.round(capShare * 100)}% zone cap` }} source={`/api/plan?trees=${plan.tree_budget}`} legend />
            <div className="panel panel--plain">
              <h3 className="ml-subhead">Sites in this plan</h3>
              <div className="table-scroll planting-sites" tabIndex={0} role="region" aria-label="Planting sites">
                <table className="data-table data-table--compact">
                  <caption className="sr-only">Sites of the {plan.tree_budget}-tree plan, by cell priority rank</caption>
                  <thead><tr><th scope="col" className="num">Rank</th><th scope="col">Cell</th><th scope="col" className="num">Trees</th><th scope="col" className="num">LST change</th></tr></thead>
                  <tbody>
                    {sites.map((site) => (
                      <tr key={site.cell_id}>
                        <td className="num">{site.priority_rank ?? "—"}</td>
                        <th scope="row">
                          <button type="button" className="button button--link" onClick={() => onShowCell?.(site.zone_id, site.cell_id)}>
                            <MapPin size={13} aria-hidden="true" />{site.cell_id}
                          </button>
                          <span className="muted"> · {site.zone_id}</span>
                        </th>
                        <td className="num">{site.planned_trees}</td>
                        <td className="num">{formatNumber(site.expected_cooling_c, 2, { suffix: " °C", signed: true })}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="fine-print">The map's “Planting plan” layer, the CSV export and the Air Quality page use this same {plan.tree_budget}-tree plan.</p>
            </div>
          </div>
          {fair && (
            <Evidence title="This budget against every baseline" meta="same objective, same constraints, independently validated">
              <div className="table-scroll" tabIndex={0} role="region" aria-label="Plan against baselines">
                <table className="data-table data-table--compact">
                  <thead><tr><th scope="col">Method</th><th scope="col" className="num">Objective</th><th scope="col" className="num">Trees placed</th><th scope="col" className="num">Sites</th><th scope="col" className="num">Largest zone share</th><th scope="col">Feasible</th></tr></thead>
                  <tbody>
                    <tr>
                      <th scope="row">Optimiser (MILP)</th>
                      <td className="num">{formatNumber(fair.milp?.objective, 0)}</td>
                      <td className="num">{fair.milp?.allocated_trees}</td>
                      <td className="num">{fair.milp?.sites}</td>
                      <td className="num">{formatNumber((fair.milp?.max_zone_share ?? 0) * 100, 0)}%</td>
                      <td>{fair.milp?.feasible ? "Yes" : "No"}</td>
                    </tr>
                    {["greedy_priority_constrained", "greedy_benefit_constrained", "greedy_priority_unconstrained_reference"].map((key) => (
                      <tr key={key}>
                        <th scope="row">{BASELINE_LABELS[key]}</th>
                        <td className="num">{formatNumber(fair[key]?.objective, 0)}</td>
                        <td className="num">{fair[key]?.allocated_trees}</td>
                        <td className="num">{fair[key]?.sites}</td>
                        <td className="num">{formatNumber((fair[key]?.max_zone_share ?? 0) * 100, 0)}%</td>
                        <td>{fair[key]?.feasible ? "Yes" : `No: ${(fair[key]?.violations || []).join("; ")}`}</td>
                      </tr>
                    ))}
                    <tr>
                      <th scope="row">{BASELINE_LABELS.random_constrained}</th>
                      <td className="num">{formatNumber(fair.random_constrained?.objective_mean, 0)}</td>
                      <td className="num">—</td><td className="num">—</td><td className="num">—</td><td>Yes (by construction)</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <p className="fine-print">
                The historical greedy row breaks the zone cap, so its higher objective is not a fair target; it is kept only so earlier reports can be traced.
                {fair.objective_reproduced === false ? " Warning: the saved objective could not be reproduced from the cell table." : " The saved optimiser objective was reproduced from the cell table."}
              </p>
            </Evidence>
          )}
        </AtlasSection>
      )}

      <AtlasSection id="budgets" index="02" title="A fair comparison across budgets"
        lede="At every precomputed budget the optimiser is compared with simple ways of choosing sites that obey the same constraints. Right of zero means the optimiser scores higher on its own objective."
        meta={["GET /api/plan/fair-comparison", "same objective and constraints", fairAll.data?.all_milp_plans_feasible ? "every optimiser plan feasible" : null]}>
        {fairAll.status === "loading" && <Skeleton className="skeleton--chart" label="Loading the fair comparison" />}
        {(fairAll.status === "error" || fairAll.status === "unavailable") && <Alert tone="warning" title="Fair comparison unavailable">{fairAll.error}</Alert>}
        {rows.length > 0 && (
          <>
            <div className="two-up">
              <HBarChart title="Optimiser vs greedy by priority" subtitle="% difference in priority-weighted cooling, same constraints" rows={priorityRows} unit="%" digits={1} labelWidth={110} legend={false} source="/api/plan/fair-comparison" />
              <HBarChart title="Optimiser vs greedy by benefit per tree" subtitle="0% means both find the same plan" rows={benefitRows} unit="%" digits={1} labelWidth={110} legend={false} source="/api/plan/fair-comparison" />
            </div>
            <Verdict tone={fairAll.data?.milp_never_below_a_feasible_heuristic ? "positive" : "negative"} label={fairAll.data?.milp_never_below_a_feasible_heuristic ? "Never below a feasible baseline" : "Check the comparison"}>
              {rows.every((row) => row.gainPriority !== null && row.gainPriority > 0)
                ? `The optimiser is ahead of greedy by priority at every budget (${rows.map((row) => gainText(row.gainPriority)).join(", ")})`
                : `Against greedy by priority: ${rows.map((row) => `${row.trees} trees ${gainText(row.gainPriority)}`).join(", ")}`}
              {fairAll.data?.milp_never_below_a_feasible_heuristic ? " and never below any baseline that respects the zone cap. " : ". "}
              Greedy by benefit per tree reaches the same plan at {rows.filter((row) => row.gainBenefit !== null && Math.abs(row.gainBenefit) < 0.05).map((row) => row.trees).join(" and ") || "no"} trees, so the advantage is modest where a simple rule already works.
            </Verdict>
            <Evidence title="Budget comparison as a table" meta={`${rows.length} budgets`}>
              <div className="table-scroll" tabIndex={0} role="region" aria-label="Fair planting comparison">
                <table className="data-table data-table--compact">
                  <caption className="sr-only">Optimiser and baselines per tree budget: objective and trees placed</caption>
                  <thead>
                    <tr>
                      <th scope="col" className="num">Trees requested</th>
                      <th scope="col" className="num">Optimiser</th>
                      <th scope="col" className="num">Greedy by priority</th>
                      <th scope="col" className="num">Greedy by benefit</th>
                      <th scope="col" className="num">Random (mean)</th>
                      <th scope="col" className="num">Historical greedy (no cap)</th>
                      <th scope="col">Solver</th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr key={row.trees}>
                        <th scope="row" className="num">{row.trees}</th>
                        <td className="num">{formatNumber(row.milp.objective, 0)} <span className="muted">({row.milp.allocated_trees})</span></td>
                        <td className="num">{formatNumber(row.priority.objective, 0)} <span className="muted">({row.priority.allocated_trees})</span></td>
                        <td className="num">{formatNumber(row.benefit.objective, 0)} <span className="muted">({row.benefit.allocated_trees})</span></td>
                        <td className="num">{formatNumber(row.random.objective_mean, 0)}</td>
                        <td className="num">{formatNumber(row.legacy.objective, 0)} <span className="muted">({row.legacy.feasible ? "feasible" : `zone ${formatNumber((row.legacy.max_zone_share ?? 0) * 100, 0)}%`})</span></td>
                        <td>{row.solverStatus || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="fine-print">Objective = sum over sites of cell priority × modelled cooling per tree × trees (priority-weighted °C); higher is better. Trees placed in brackets. {fairAll.data?.note}</p>
            </Evidence>
          </>
        )}
      </AtlasSection>

      {air && (
        <AtlasSection id="air" index="03" title="Trees and air for this plan"
          lede="The same allocated trees drive a conditional estimate of PM2.5 deposited on the new leaves (model B3)."
          meta={[`${air.allocated_trees} allocated trees`, `${formatCount(air.new_canopy_m2)} m² canopy`]}>
          <KeyFigures items={[
            { label: "Low / central / high", value: `${formatNumber(air.removal_kg_per_year?.low, 1)} / ${formatNumber(air.removal_kg_per_year?.central, 1)} / ${formatNumber(air.removal_kg_per_year?.high, 1)}`, unit: "kg/yr" },
            { label: "Relative to the existing canopy", value: `${formatNumber(air.share_of_existing_central_pct, 2)}%`, note: "central estimate" },
          ]} />
          <Verdict tone="info" label="How to read it">{air.interpretation}</Verdict>
          {onNavigate && (
            <p className="fine-print">
              <a href="#/air-quality" onClick={(event) => { event.preventDefault(); onNavigate("air-quality"); }}>See the assumptions on the Air Quality page</a>.
            </p>
          )}
        </AtlasSection>
      )}

      <AtlasSection id="assumptions" index={air ? "04" : "03"} title="Assumptions behind every plan" lede="Change any of these and the plan changes. They are set in backend/ml/decision_config.json and recorded with the run.">
        <KeyFigures items={[
          { label: "Minimum per site", value: minSite, unit: "trees" },
          { label: "Zone cap", value: Math.round(capShare * 100), unit: "% of allocated trees" },
          { label: "Canopy per tree", value: assumptions.canopy_m2_per_tree, unit: "m²" },
          { label: "Canopy NDVI", value: assumptions.canopy_ndvi },
          { label: "Cooling coefficient", value: formatNumber(decision?.planting?.cooling_coefficient_c_per_ndvi_unit, 2), unit: "°C per NDVI", note: decision?.planting?.cooling_coefficient_source },
        ]} />
        <Caveats items={[
          plan?.capacity_rule ? `Open ground per cell: ${plan.capacity_rule}.` : null,
          plan?.caveat || decision?.planting?.caveat,
          decision?.planting?.price_of_zone_fairness_pct !== undefined ? `Price of the zone cap at ${decision.planting.tree_budget} trees: ${formatNumber(decision.planting.price_of_zone_fairness_pct, 1)}% of the unconstrained optimum.` : null,
          "The optimiser does not relax constraints: if they leave room for fewer trees than requested, the plan says so.",
          "Sites need a ground survey (utilities, paths, ownership, soil) before any planting.",
        ]} />
      </AtlasSection>
    </div>
  );
}
