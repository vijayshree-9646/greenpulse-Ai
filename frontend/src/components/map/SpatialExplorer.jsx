import { useId, useRef } from "react";
import { Download } from "lucide-react";
import { usePreferences } from "../../context/PreferencesContext";
import { formatNumber } from "../../lib/numbers";
import { ErrorBoundary, PageHeader, Panel, SectionTitle } from "../common/Primitives";
import { CriteriaLegend } from "../charts/CriteriaBar";
import CampusMap from "./CampusMap";
import LayerSwitcher from "./LayerSwitcher";
import MapSearch from "./MapSearch";
import { LAYER_CONFIGS } from "./layerConfig";
import SelectionPanel from "./SelectionPanel";
import ZoneRankingTable from "./ZoneRankingTable";

export default function SpatialExplorer({
  ranking,
  priorityByZone,
  zones,
  cells,
  cellGeojson,
  layerConfigs,
  weights,
  clusterLabels,
  scoredCount,
  planBudget,
  activeLayer,
  onLayerChange,
  opacity,
  onOpacityChange,
  selectedZone,
  selectedCell,
  focusRequest,
  onSelectZone,
  onSelectCell,
  onViewCellHistory,
  onExportRanking,
  onExportCells,
}) {
  const opacityId = useId();
  const workspaceRef = useRef(null);
  const { reducedMotion } = usePreferences();
  const config = layerConfigs?.[activeLayer] || LAYER_CONFIGS[activeLayer] || LAYER_CONFIGS.priority;
  const cellsAvailable = Boolean(cellGeojson?.features?.length);

  // The ranking sits below the map; bring the updated map and details back into view.
  const selectFromTable = (zoneId) => {
    onSelectZone(zoneId, "table");
    const workspace = workspaceRef.current;
    if (workspace && workspace.getBoundingClientRect().top < 0) {
      workspace.scrollIntoView({ block: "start", behavior: reducedMotion ? "auto" : "smooth" });
    }
  };

  return (
    <div className="view view--map">
      <PageHeader
        id="view-title"
        eyebrow="Spatial explorer"
        title="Campus priority map"
        description="Cell priority from the AHP-weighted decision engine, its model outputs and the 50 m Sentinel-2 / Dynamic World indicators. Select any cell or zone to see why it ranks where it does."
      />

      <Panel className="map-toolbar" aria-label="Map controls">
        <LayerSwitcher activeLayer={activeLayer} onChange={onLayerChange} cellsAvailable={cellsAvailable} />
        <div className="map-toolbar__aside">
          <p className="map-toolbar__description">
            <strong>{config.label}.</strong> {config.description}
            {config.id === "plan" && planBudget ? ` Showing the ${planBudget}-tree plan (change the budget in Planning · Planting Optimizer).` : ""}
          </p>
          <MapSearch zones={ranking} cellFeatures={cellGeojson?.features || []} onSelectZone={onSelectZone} onSelectCell={onSelectCell} />
          <label className="range-field" htmlFor={opacityId}>
            <span>Fill opacity <output>{formatNumber(opacity * 100, 0)}%</output></span>
            <input id={opacityId} type="range" min="0.3" max="1" step="0.05" value={opacity} onChange={(event) => onOpacityChange(Number(event.target.value))} />
          </label>
        </div>
      </Panel>

      <div className="map-workspace" ref={workspaceRef}>
        <ErrorBoundary label="The map" resetKey={activeLayer}>
          <CampusMap
            zoneGeojson={zones.geojson}
            zonesStatus={zones.status}
            cellGeojson={cellGeojson}
            cellsStatus={cells.status}
            priorityByZone={priorityByZone}
            activeLayer={activeLayer}
            layerConfigs={layerConfigs}
            selectedZoneId={selectedZone?.zone_id}
            selectedCellId={selectedCell?.cell_id}
            focusRequest={focusRequest}
            opacity={opacity}
            onSelectZone={onSelectZone}
            onSelectCell={onSelectCell}
          />
        </ErrorBoundary>
        <Panel as="aside" className="selection-panel" aria-label="Selected area details" tabIndex={0}>
          <SelectionPanel
            zone={selectedZone}
            cell={selectedCell}
            weights={weights}
            clusterLabels={clusterLabels}
            rankedCount={ranking.length}
            scoredCount={scoredCount}
            onViewHistory={onViewCellHistory}
            onSelectZone={(zoneId) => onSelectZone(zoneId, "panel")}
          />
        </Panel>
      </div>

      <Panel aria-labelledby="ranking-title">
        <SectionTitle
          id="ranking-title"
          title="Zone ranking"
          description="Zone priority is the area-weighted mean of its cell priorities. Selecting a row updates the map and details."
          actions={
            <>
              <button type="button" className="button button--secondary button--sm" onClick={onExportRanking} disabled={!ranking.length}>
                <Download size={15} aria-hidden="true" /> Zones CSV
              </button>
              <button type="button" className="button button--ghost button--sm" onClick={onExportCells} disabled={!scoredCount}>
                <Download size={15} aria-hidden="true" /> Cells CSV
              </button>
            </>
          }
        />
        <CriteriaLegend compact weights={weights} />
        <ZoneRankingTable records={ranking} selectedZoneId={selectedZone?.zone_id} onSelectZone={selectFromTable} />
      </Panel>
    </div>
  );
}
