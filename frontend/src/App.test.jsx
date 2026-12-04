import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import fixture from "./test/fixtures/analysis.json";
import { installMatchMedia, renderWithProviders } from "./test/utils";

vi.mock("./api", async () => {
  const actual = await vi.importActual("./api");
  return {
    ...actual,
    getDashboard: vi.fn(),
    getEnvironmentCurrent: vi.fn(),
    getSpatialCells: vi.fn(),
    getLandsatHistory: vi.fn(),
    getZoneGeojson: vi.fn(),
    getPlan: vi.fn(),
    getMlSummary: vi.fn(),
    getMlDetails: vi.fn(),
    getMlIntegrity: vi.fn(),
    getTrendSeries: vi.fn(),
    getAiStatus: vi.fn(),
    postAiChat: vi.fn(),
    getAiProgress: vi.fn(),
    cancelAiChat: vi.fn(),
  };
});

const api = await import("./api");
const { default: App } = await import("./App");

const environment = {
  freshness: "cached",
  has_modelled_values: true,
  fetched_at: "2026-10-27T12:00:00Z",
  last_updated: "2026-10-27T17:30",
  averages_24h: { pm2_5: 30, pm10: 50, record_count: 24, complete: true },
  current: { pm2_5: 31, pm10: 52, time: "2026-10-27T17:30", source: "provider_current" },
  records: [],
  provider_status: { ok: true },
};

const dashboardPayload = {
  summary: { total_area_hectares: 99.3075, green_cover_percent: 67.43, average_ndvi: 0.3709 },
  engine: fixture.engine,
  historical_ndvi: fixture.historical,
  recent_aqi: environment,
  spatial_analysis: { cell_count: 447, latest_satellite_year: 2025, season: "Oct-Dec" },
  datasets: { sentinel2_zone_history: { baseline_year: 2018, latest_year: 2025, season: "Oct-Dec" } },
  notes: [],
};

describe("App", () => {
  beforeEach(() => {
    installMatchMedia();
    window.location.hash = "#/overview";
    vi.mocked(api.getDashboard).mockResolvedValue(dashboardPayload);
    vi.mocked(api.getSpatialCells).mockResolvedValue(fixture.cells);
    vi.mocked(api.getLandsatHistory).mockRejectedValue(new api.ApiError("Landsat history unavailable"));
    vi.mocked(api.getZoneGeojson).mockRejectedValue(new api.ApiError("Zone map file not found."));
    vi.mocked(api.getPlan).mockImplementation(async (trees) => ({ ...fixture.plan_500, tree_budget: trees }));
    vi.mocked(api.getMlSummary).mockResolvedValue({ available: false, note: "Run `python -m ml run` in the backend folder." });
    vi.mocked(api.getMlDetails).mockResolvedValue({ available: false, note: "Run `python -m ml run` in the backend folder." });
    vi.mocked(api.getMlIntegrity).mockResolvedValue({ status: "ok", servable: true, checks: [], inputs: [], versions: {} });
    vi.mocked(api.getTrendSeries).mockResolvedValue({ available: false, note: "Monthly series not available." });
    vi.mocked(api.getEnvironmentCurrent).mockResolvedValue({ ...environment, freshness: "live", averages_24h: { ...environment.averages_24h, pm2_5: 99 } });
    vi.mocked(api.getAiStatus).mockResolvedValue({ enabled: true, key_configured: true, available: true, model: "gemini-3.5-flash-lite", provider_status: { state: "not_checked" }, limits: { max_history_messages: 12, timeout_seconds: 30 } });
    vi.mocked(api.getAiProgress).mockRejectedValue(new api.ApiError("not found", { status: 404 }));
    vi.mocked(api.cancelAiChat).mockResolvedValue({ cancelled: true });
  });

  it("renders the decision engine's top zone and cells on the overview", async () => {
    renderWithProviders(<App />);
    expect(await screen.findByText("99.3")).toBeInTheDocument();
    const kpis = screen.getByRole("region", { name: "Key indicators" });
    expect(within(kpis).getByText("67.4%")).toBeInTheDocument();
    expect(within(kpis).getByText("403")).toBeInTheDocument();
    expect(within(kpis).getByText(/of 447 mapped/)).toBeInTheDocument();
    const focus = screen.getByRole("complementary", { name: "Highest-priority zone" });
    expect(within(focus).getByText("Central Zone")).toBeInTheDocument();
    expect(within(focus).getByText("50.44")).toBeInTheDocument();
    expect(screen.getByText(fixture.engine.top_cells[0].cell_id)).toBeInTheDocument();
    expect(screen.queryByText(/could not load/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/PM stress|Urgent|official score/i)).not.toBeInTheDocument();
  });

  it("shows a recoverable error when the dashboard API is unreachable", async () => {
    vi.mocked(api.getDashboard).mockRejectedValueOnce(new api.ApiError("Could not reach the GreenPulse API. Check that the backend is running.", { kind: "network" }));
    renderWithProviders(<App />);
    expect(await screen.findByText("The dashboard could not load")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("99.3")).toBeInTheDocument();
  });

  it("toggles dark mode with one click from the header", async () => {
    renderWithProviders(<App />);
    await screen.findByText("99.3");
    fireEvent.click(screen.getByRole("button", { name: "Dark mode" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
  });

  it("refresh updates the modelled air quality only", async () => {
    renderWithProviders(<App />);
    await screen.findByText("99.3");
    fireEvent.click(screen.getByRole("button", { name: "Refresh modelled air quality" }));
    await waitFor(() => expect(api.getEnvironmentCurrent).toHaveBeenCalledWith(expect.objectContaining({ refresh: true })));
    const kpis = screen.getByRole("region", { name: "Key indicators" });
    await waitFor(() => expect(within(kpis).getByText("99.0")).toBeInTheDocument());
    expect(within(screen.getByRole("complementary", { name: "Highest-priority zone" })).getByText("50.44")).toBeInTheDocument();
  });

  it("navigates with hash routes and compares zones on the four criteria", async () => {
    renderWithProviders(<App />);
    await screen.findByText("99.3");
    window.location.hash = "#/compare";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    expect(await screen.findByRole("heading", { name: "Compare campus zones" })).toBeInTheDocument();
    expect(screen.getByText(/Central Zone is 5\.39 points above South-West Zone/)).toBeInTheDocument();
    expect(screen.getByRole("rowheader", { name: "Summer heat score" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "North-East Zone" }));
    expect(screen.getByText("Zones to compare")).toHaveTextContent("3/3");
    expect(screen.getByRole("checkbox", { name: "North-West Zone" })).toBeDisabled();
  });

  it("keeps Scenario Lab results separate from the official ranking", async () => {
    window.location.hash = "#/scenario";
    renderWithProviders(<App />);
    expect(await screen.findByRole("heading", { name: "What-if criterion weights" })).toBeInTheDocument();
    expect(screen.getByText("Hypothetical scenario — not the official AHP ranking")).toBeInTheDocument();
    expect(await screen.findByText(/These are the official AHP weights/)).toBeInTheDocument();
    for (const label of ["Vegetation deficit", "Confirmed decline", "Built-up"]) {
      const input = screen.getByRole("spinbutton", { name: `${label} raw weight` });
      fireEvent.change(input, { target: { value: "0" } });
      fireEvent.blur(input);
    }
    expect(await screen.findByText(/of the official top 40 cells stay in the top 40/)).toBeInTheDocument();
    // Leave the scenario changed and check the official ranking shown elsewhere is untouched.
    window.location.hash = "#/overview";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    const focus = await screen.findByRole("complementary", { name: "Highest-priority zone" });
    expect(within(focus).getByText("50.44")).toBeInTheDocument();
    window.location.hash = "#/scenario";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    expect(await screen.findByText(/of the official top 40 cells stay in the top 40/)).toBeInTheDocument(); // kept for the session
    fireEvent.click(screen.getByRole("button", { name: "Reset to official AHP weights" }));
    expect(await screen.findByText(/These are the official AHP weights/)).toBeInTheDocument();
  });

  it("loads the chosen precomputed planting plan", async () => {
    window.location.hash = "#/planting";
    renderWithProviders(<App />);
    await screen.findByRole("heading", { level: 1, name: /Where would .*trees do the most good/ });
    await waitFor(() => expect(api.getPlan).toHaveBeenCalledWith(200, expect.anything()));
    fireEvent.click(screen.getByRole("button", { name: "500 trees" }));
    await waitFor(() => expect(api.getPlan).toHaveBeenCalledWith(500, expect.anything()));
    const sites = await screen.findByRole("region", { name: "Planting sites" });
    expect(within(sites).getByText(fixture.plan_500.sites[0].cell_id)).toBeInTheDocument();
  });

  it("stays usable when the decision-engine results are missing", async () => {
    vi.mocked(api.getDashboard).mockResolvedValue({ ...dashboardPayload, engine: { available: false, note: "Decision-engine results not found. Run `python -m ml run` in the backend folder." } });
    renderWithProviders(<App />);
    expect(await screen.findByText("Decision-engine results not found")).toBeInTheDocument();
    for (const [hash, text] of [["#/scenario", "Official weights unavailable"], ["#/compare", "Select at least two zones"]]) {
      window.location.hash = hash;
      window.dispatchEvent(new HashChangeEvent("hashchange"));
      expect(await screen.findByText(text)).toBeInTheDocument();
    }
    expect(api.getPlan).not.toHaveBeenCalled();
  });

  it("shows a failed refresh on the overview and in the header while keeping the last good values", async () => {
    vi.mocked(api.getEnvironmentCurrent).mockRejectedValueOnce(new api.ApiError("Could not reach the GreenPulse API.", { kind: "network" }));
    renderWithProviders(<App />);
    await screen.findByText("99.3");
    fireEvent.click(screen.getByRole("button", { name: "Refresh modelled air quality" }));
    expect(await screen.findByText(/Refresh failed: Could not reach the GreenPulse API\./)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /PM refresh failed/ })).toBeInTheDocument();
    expect(screen.getByText(/Refresh failed\. Could not reach the GreenPulse API\. Previously loaded values remain visible\./)).toBeInTheDocument();
    const kpis = screen.getByRole("region", { name: "Key indicators" });
    expect(within(kpis).getByText("30.0")).toBeInTheDocument(); // last good PM2.5, not a blank or a fake value
  });

  it("adopts a deep link pasted into an already open tab", async () => {
    renderWithProviders(<App />);
    await screen.findByText("99.3");
    window.location.hash = "#/trends?zone=Z03";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    const select = await screen.findByRole("combobox", { name: /zone/i });
    expect(select).toHaveValue("Z03");
    window.location.hash = "#/trends?zone=Z05";
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    await waitFor(() => expect(screen.getByRole("combobox", { name: /zone/i })).toHaveValue("Z05"));
  });

  it("opens the Models & validation page, also from the old ML link", async () => {
    window.location.hash = "#/ml";
    renderWithProviders(<App />);
    expect(await screen.findByRole("heading", { name: "How the models were built and tested" })).toBeInTheDocument();
    expect(screen.getByText("No model results yet")).toBeInTheDocument();
  });

  it("returns focus after the tour and lets Escape close only the export menu", async () => {
    renderWithProviders(<App />);
    await screen.findByText("99.3");
    const tourButton = screen.getByRole("button", { name: "Start guided tour" });
    tourButton.focus();
    fireEvent.click(tourButton);
    expect(await screen.findByRole("dialog", { name: "Campus overview" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Export analysis" }));
    const menuItem = await screen.findByRole("menuitem", { name: /Zone ranking/ });
    fireEvent.keyDown(menuItem, { key: "Escape" });
    expect(screen.queryByRole("menu")).not.toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Campus overview" })).toBeInTheDocument();
    const skip = screen.getByRole("button", { name: "Skip tour" });
    skip.focus(); // a keyboard user tabs into the tour panel
    expect(document.activeElement).toBe(skip);
    fireEvent.click(skip);
    expect(screen.queryByRole("dialog", { name: "Campus overview" })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(tourButton);
  });

  it("opens and closes settings with keyboard support", async () => {
    renderWithProviders(<App />);
    await screen.findByText("99.3");
    fireEvent.click(screen.getByRole("button", { name: "Open settings" }));
    const dialog = screen.getByRole("dialog", { name: "Settings" });
    fireEvent.click(within(dialog).getByRole("radio", { name: "Dark" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Settings" })).not.toBeInTheDocument();
  });
});
