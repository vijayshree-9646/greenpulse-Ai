import { Download, Map as MapIcon, Sprout, Thermometer, TreeDeciduous } from "lucide-react";
import { downloadPlanCsv } from "../../lib/exports";
import { zoneShares } from "../../lib/ml";
import { formatNumber } from "../../lib/numbers";
import { Alert, Panel, SectionTitle, SegmentedControl, StatTile } from "../common/Primitives";

/**
 * Precomputed planting plans (one per tree budget) from the offline optimiser. Nothing is optimised
 * in the browser: choosing a budget loads that plan from /api/plan.
 */
export default function PlantingPanel({ budgets, budget, onBudgetChange, planState, zoneNames, onShowOnMap, onShowCell }) {
  const plan = planState.plan;
  const loading = planState.status === "loading";
  const metrics = plan?.metrics || {};
  const assumptions = plan?.assumptions || {};
  // Against greedy-by-priority under the same constraints (the API re-validates every plan).
  const gain = plan?.fair_comparison?.milp_gain_over_greedy_priority_constrained_pct ?? null;
  const shares = zoneShares(plan?.trees_by_zone);
  const sites = plan?.sites || [];

  return (
    <section aria-labelledby="plan-title" className="planting" data-tour="planting">
      <SectionTitle
        id="plan-title"
        title="Planting plan"
        description={`Where to plant a given number of trees to maximise priority-weighted cooling: at least ${assumptions.min_trees_per_site ?? 10} trees per site, no zone above ${Math.round((assumptions.max_zone_share_of_trees ?? 0.4) * 100)}% of the trees. Plans use the official AHP priorities, not the hypothetical weights above.`}
        actions={
          <>
            <button type="button" className="button button--ghost" onClick={onShowOnMap} disabled={!plan}><MapIcon size={15} aria-hidden="true" /> Show on map</button>
            <button type="button" className="button button--secondary" onClick={() => downloadPlanCsv(plan)} disabled={!plan}><Download size={15} aria-hidden="true" /> Plan CSV</button>
          </>
        }
      />
      <SegmentedControl
        label="Number of trees"
        options={(budgets || []).map((value) => ({ value, label: `${value} trees` }))}
        value={budget}
        onChange={onBudgetChange}
      />
      {planState.status === "error" && <Alert tone="error" title="Plan unavailable">{planState.error}</Alert>}
      <div className="stat-grid ml-plan-stats">
        <StatTile icon={TreeDeciduous} label="Trees / sites" value={plan ? `${plan.allocated_trees ?? metrics.trees ?? plan.tree_budget} / ${metrics.sites ?? sites.length}` : "—"} context={plan?.requested_trees ? `${plan.requested_trees} requested · solver ${plan.solver_status || "—"}` : undefined} loading={loading} />
        <StatTile
          icon={Thermometer}
          label="Cooling in planted cells"
          value={formatNumber(metrics.mean_cooling_in_planted_cells_c, 2, { suffix: " °C", signed: true })}
          context="Average surface temperature change once canopy grows"
          loading={loading}
        />
        <StatTile
          icon={Thermometer}
          label="Campus-wide average"
          value={formatNumber(metrics.campus_mean_cooling_c, 3, { suffix: " °C", signed: true })}
          context={metrics.campus_mean_cooling_ci95_low_c !== undefined ? `95% CI ${formatNumber(metrics.campus_mean_cooling_ci95_low_c, 3)} to ${formatNumber(metrics.campus_mean_cooling_ci95_high_c, 3)} °C` : "Cooling is local"}
          loading={loading}
        />
        <StatTile icon={Sprout} label="Better than greedy" value={gain === null ? "—" : `${gain >= 0 ? "+" : ""}${formatNumber(gain, 1)}%`} context="vs highest priority first, same zone cap and site rules" loading={loading} />
      </div>
      <div className="two-col">
        <Panel>
          <h3 className="ml-subhead">Trees by zone</h3>
          <div className="meter-list">
            {shares.map((row) => (
              <div key={row.zone}>
                <div className="meter__row"><span>{zoneNames.get(row.zone) || row.zone}</span><strong>{row.trees}</strong></div>
                <span className="meter__track" aria-hidden="true"><span className="meter__fill" style={{ width: `${Math.round(row.share * 100)}%` }} /></span>
              </div>
            ))}
          </div>
          <p className="fine-print">
            Space per cell: {plan?.capacity_rule || "—"}. {plan?.caveat || ""} Decision support for ground review, not verified planting sites.
          </p>
        </Panel>
        <Panel>
          <h3 className="ml-subhead">Planting sites</h3>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Planting sites">
            <table className="data-table data-table--compact">
              <caption className="sr-only">Sites of the {plan?.tree_budget ?? ""}-tree plan, by cell priority rank</caption>
              <thead>
                <tr><th scope="col" className="num">Rank</th><th scope="col">Cell</th><th scope="col">Zone</th><th scope="col" className="num">Trees</th><th scope="col" className="num">Cooling</th><th scope="col"><span className="sr-only">Show</span></th></tr>
              </thead>
              <tbody>
                {sites.slice(0, 25).map((site) => (
                  <tr key={site.cell_id}>
                    <td className="num">{site.priority_rank ?? "—"}</td>
                    <td>{site.cell_id}</td>
                    <td>{site.zone_id}</td>
                    <td className="num">{site.planned_trees}</td>
                    <td className="num">{formatNumber(site.expected_cooling_c, 2, { suffix: " °C", signed: true })}</td>
                    <td>
                      <button type="button" className="button button--ghost button--sm" onClick={() => onShowCell(site.zone_id, site.cell_id)}>
                        Show <span className="sr-only">{site.cell_id} on the map</span>
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {sites.length > 25 && <p className="fine-print">Showing 25 of {sites.length} sites; the CSV has all of them.</p>}
        </Panel>
      </div>
    </section>
  );
}
