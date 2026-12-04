import { describe, expect, it } from "vitest";
import { dateStamp, escapeCell, safeFilename, toCsv } from "./csv";
import { analysisSnapshot, cellPriorityCsv, planCsv, zoneRankingCsv } from "./exports";
import { flattenZone } from "./priority";
import fixture from "../test/fixtures/analysis.json";

/** Minimal RFC 4180 parser used to read exports back. */
function parseCsv(text) {
  const rows = [[]];
  let field = "";
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (quoted) {
      if (char === '"' && text[index + 1] === '"') { field += '"'; index += 1; }
      else if (char === '"') quoted = false;
      else field += char;
    } else if (char === '"') quoted = true;
    else if (char === ",") { rows.at(-1).push(field); field = ""; }
    else if (char === "\r" && text[index + 1] === "\n") { rows.at(-1).push(field); field = ""; rows.push([]); index += 1; }
    else field += char;
  }
  if (field || rows.at(-1).length) rows.at(-1).push(field);
  return rows.filter((row) => row.length);
}

describe("CSV export", () => {
  it("escapes delimiters, quotes and newlines", () => {
    expect(escapeCell('a,"b"')).toBe('"a,""b"""');
    expect(escapeCell("line1\nline2")).toBe('"line1\nline2"');
    expect(escapeCell(" padded ")).toBe('" padded "');
  });

  it("neutralises spreadsheet formulas but keeps numbers intact", () => {
    expect(escapeCell("=HYPERLINK(\"x\")")).toBe("\"'=HYPERLINK(\"\"x\"\")\"");
    expect(escapeCell("+cmd")).toBe("'+cmd");
    expect(escapeCell("@SUM(A1)")).toBe("'@SUM(A1)");
    expect(escapeCell("-2+3")).toBe("'-2+3");
    expect(escapeCell(-0.0883)).toBe("-0.0883");
    expect(escapeCell("-0.088")).toBe("-0.088");
  });

  it("writes missing values as empty cells, never zero", () => {
    expect(escapeCell(null)).toBe("");
    expect(escapeCell(undefined)).toBe("");
    expect(escapeCell(Number.NaN)).toBe("");
    expect(escapeCell(0)).toBe("0");
    expect(escapeCell(["a", "b"])).toBe("a; b");
  });

  it("prefixes metadata rows and uses CRLF with a UTF-8 BOM", () => {
    const csv = toCsv({ metadata: [["Source", "Sentinel-2"]], columns: [{ key: "a", label: "a" }], rows: [{ a: 1 }, { a: null }] });
    expect(csv.charCodeAt(0)).toBe(0xfeff);
    expect(csv.slice(1).split("\r\n")).toEqual(["# Source: Sentinel-2", "a", "1", "", ""]);
  });

  const ranking = fixture.engine.zones.map(flattenZone);
  const records = (csv) => {
    const lines = parseCsv(csv.slice(1)).filter((row) => !row[0].startsWith("# "));
    const [header, ...rows] = lines.filter((row) => row.length > 1);
    return rows.map((row) => Object.fromEntries(header.map((key, index) => [key, row[index]])));
  };

  it("builds a zone ranking export with the method and weights", () => {
    const csv = zoneRankingCsv({ ranking, engine: fixture.engine });
    expect(csv).toContain("# AHP weights: heat=0.3509; vegetation_deficit=0.3509; confirmed_decline=0.1891; built_up=0.1091");
    expect(csv).toContain("# Consistency ratio: 0.0038");
    const header = csv.split("\r\n").find((line) => line.startsWith("rank,"));
    expect(header).toContain("heat_points");
    expect(header).toContain("cells_in_top_40");
    expect(csv).not.toMatch(/pm_stress|priority_class/);
  });

  it("round-trips the zone ranking CSV back to the engine values", () => {
    const rows = records(zoneRankingCsv({ ranking: [...ranking, { zone_id: "Z06", zone_name: '=Annex, "B"', rank: null, mean_priority: null }], engine: fixture.engine }));
    expect(rows).toHaveLength(6);
    ranking.forEach((zone, index) => {
      expect(rows[index].zone_id).toBe(zone.zone_id);
      expect(Number(rows[index].zone_priority)).toBe(zone.mean_priority);
      expect(Number(rows[index].heat_score)).toBe(zone.criteria.heat);
      expect(Number(rows[index].cells_in_top_40)).toBe(zone.top_k_cells);
    });
    const annex = rows.at(-1);
    expect(annex.rank).toBe("");
    expect(annex.zone_priority).toBe("");
    expect(annex.zone_name).toBe(`'=Annex, "B"`); // formula neutralised, quoting survives
  });

  it("exports every scored cell in rank order and the selected plan", () => {
    const cells = records(cellPriorityCsv({ cells: fixture.cells.geojson.features, engine: fixture.engine }));
    expect(cells).toHaveLength(fixture.cells.scored_count);
    expect(cells[0].cell_id).toBe(fixture.engine.top_cells[0].cell_id);
    expect(Number(cells[0].priority_rank)).toBe(1);
    const plan = planCsv(fixture.plan_500);
    expect(plan).toContain("# Trees: 500");
    expect(plan).toContain("not verified planting sites");
    const sites = records(plan);
    expect(sites.reduce((sum, site) => sum + Number(site.planned_trees), 0)).toBe(500);
  });

  it("carries the plan's B3 estimate and run identity, or says why B3 is unavailable", () => {
    const base = { tree_budget: 100, requested_trees: 100, allocated_trees: 100, sites: [] };
    const done = planCsv({ ...base, air_benefit: { status: "done", removal_kg_per_year: { low: 1.559, central: 6.927, high: 43.295 },
      decision_run_id: "A-20261204T044447Z-7bb94a65f7", air_run_id: "B-20261204T044451Z-1ed51c75cc" } });
    expect(done).toContain("# PM2.5 deposited (B3): 6.9 kg/yr central (range 1.6–43.3 kg/yr)");
    expect(done).toContain("# Allocated trees: 100 of 100 requested");
    expect(done).toContain("decision A-20261204T044447Z-7bb94a65f7; air quality B-20261204T044451Z-1ed51c75cc");
    const withheld = planCsv({ ...base, air_benefit: { status: "unavailable", reason: "b3_from_another_decision_run", note: "B3 was built from another planting run." } });
    expect(withheld).toContain("# PM2.5 deposited (B3): unavailable: B3 was built from another planting run.");
  });

  it("exports a JSON snapshot without NaN or Infinity", () => {
    const environment = { freshness: "stale", averages_24h: { pm2_5: Infinity, pm10: Number.NaN }, records: [{ time: "2026-10-27T10:00", pm2_5: 12.5 }] };
    const snapshot = JSON.parse(JSON.stringify(analysisSnapshot({ ranking, engine: fixture.engine, environment })));
    expect(snapshot.zone_ranking.map((zone) => zone.zone_id)).toEqual(["Z03", "Z05", "Z02", "Z04", "Z01"]);
    expect(snapshot.method.ahp.weights).toEqual(fixture.engine.method.ahp.weights);
    expect(snapshot.modelled_air_quality.averages_24h.pm2_5).toBeNull();
    expect(snapshot.modelled_air_quality.averages_24h.pm10).toBeNull();
    expect(snapshot.modelled_air_quality.hourly_record_count).toBe(1);
    expect(snapshot.modelled_air_quality.note).toContain("does not affect priority");
  });

  it("stamps filenames with the local calendar date", () => {
    expect(dateStamp(new Date(2026, 0, 2, 0, 30))).toBe("2026-01-02");
  });

  it("creates safe filenames", () => {
    expect(safeFilename("GreenPulse trend: North-West/Zone 2026")).toBe("greenpulse-trend-north-west-zone-2026.csv");
    expect(safeFilename("../../etc/passwd", "json")).toBe("etc-passwd.json");
    expect(safeFilename("")).toBe("greenpulse-export.csv");
  });
});
