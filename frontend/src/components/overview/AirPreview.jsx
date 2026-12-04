import { ArrowRight, Flame } from "lucide-react";
import { useAirSummary } from "../../hooks/useAirSummary";
import { shareText } from "../../lib/air";
import { formatNumber } from "../../lib/numbers";

/** Three saved Part B findings on the Overview, each labelled for what it is; the page itself holds the detail. */
export default function AirPreview({ onNavigate }) {
  const air = useAirSummary();
  if (air.status === "loading") return <p className="fine-print">Loading air-quality research…</p>;
  if (air.status !== "ready") return <p className="fine-print">Air-quality research results are unavailable; the campus priority is unaffected.</p>;
  const drivers = air.data.drivers || {};
  const mae = (key) => drivers.baselines?.find((row) => row.key === key)?.mae_2026_holdout;
  return (
    <div className="air-preview">
      <h4 className="air-preview__title"><Flame size={14} aria-hidden="true" /> Burning-season research (B1–B4)</h4>
      <ul>
        <li>
          <strong>{shareText(drivers.fire_contribution?.share_of_oct_nov_pm25)}</strong> of modelled Oct–Nov PM2.5 responds to the fire features
          <span className="muted"> (model sensitivity, not apportionment)</span>
        </li>
        <li>
          <strong>{formatNumber(mae("gradient_boosting"), 1)} µg/m³</strong> daily error on the Oct–Nov 2026 holdout
          <span className="muted"> vs {formatNumber(mae("station_month_climatology"), 1)} for the station-month average</span>
        </li>
        <li><strong>{air.data.fire_trend?.finding}</strong></li>
      </ul>
      <button type="button" className="button button--link" onClick={() => onNavigate("air-quality")}>
        Air Quality <ArrowRight size={14} aria-hidden="true" />
      </button>
    </div>
  );
}
