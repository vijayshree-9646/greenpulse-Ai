import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const SCREENSHOT_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../review-screenshots/e2e");
const IGNORED_CONSOLE = [/Reduced Motion enabled/i, /Download the React DevTools/i];

/** Collects console errors, page errors and failed API requests for the whole test. */
function watchProblems(page) {
  const problems = [];
  page.on("console", (message) => {
    if (message.type() === "error" && !IGNORED_CONSOLE.some((pattern) => pattern.test(message.text()))) problems.push(`console: ${message.text()}`);
  });
  page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));
  page.on("requestfailed", (request) => {
    const failure = request.failure()?.errorText || "";
    if (request.url().includes("tile.openstreetmap") || failure.includes("ERR_ABORTED")) return;
    problems.push(`requestfailed: ${request.url()} ${failure}`);
  });
  page.on("response", (response) => {
    if (response.status() >= 400 && !response.url().includes("tile.openstreetmap")) problems.push(`http ${response.status()}: ${response.url()}`);
  });
  return problems;
}

async function freshStart(page) {
  await page.addInitScript(() => {
    if (!sessionStorage.getItem("e2e-initialised")) {
      localStorage.clear();
      localStorage.setItem("greenpulse:preferences", JSON.stringify({ motion: "reduce", backgroundRefresh: false, mapScrollZoom: true }));
      sessionStorage.setItem("e2e-initialised", "1");
    }
  });
}

const PLANNING_PAGES = new Set(["Scenario Lab", "Planting Optimizer"]);

async function openView(page, label, heading) {
  const nav = page.getByRole("navigation", { name: "Primary navigation" });
  // Scenario Lab and the Planting Optimizer sit under the "Planning" menu (second navigation level).
  if (PLANNING_PAGES.has(label)) await nav.getByRole("button", { name: "Planning" }).click();
  await nav.getByRole("link", { name: label }).click();
  await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
}

test.describe("GreenPulse AI end-to-end workflow", () => {
  test("overview, theme persistence and navigation", async ({ page }) => {
    const problems = watchProblems(page);
    await freshStart(page);
    await page.goto("/");

    const kpis = page.getByRole("region", { name: "Key indicators" });
    await expect(kpis.getByText("99.3")).toBeVisible();
    await expect(kpis.getByText("67.4%")).toBeVisible();
    await expect(kpis.getByText("403", { exact: true })).toBeVisible();
    await expect(kpis.getByText(/of 447 mapped/)).toBeVisible();
    await expect(page.getByRole("complementary", { name: "Highest-priority zone" })).toContainText("Central Zone");
    await expect(page.getByRole("heading", { name: "Highest-priority 50 m cells" })).toBeVisible();
    await expect(page.getByText(/PM stress|priority class/i)).toHaveCount(0);

    const toggle = page.getByRole("button", { name: "Dark mode" });
    await toggle.click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expect(toggle).toHaveAttribute("aria-pressed", "true");
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
    await expect(page.getByRole("region", { name: "Key indicators" }).getByText("99.3")).toBeVisible();
    await page.getByRole("button", { name: "Dark mode" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");

    await openView(page, "Spatial Explorer", "Campus priority map");
    await openView(page, "Vegetation Trends", "Historical vegetation analysis");
    await openView(page, "Air Quality", "Air quality and crop fires");
    await openView(page, "Zone Comparison", "Compare campus zones");
    await openView(page, "Scenario Lab", "What-if criterion weights");
    await openView(page, "Planting Optimizer", /Where would .*trees do the most good\?/);
    await openView(page, "Models & Validation", "Every model, its baseline and its limits");
    await openView(page, "Insights", "Evidence, explanations and limits");
    await page.goBack();
    await expect(page.getByRole("heading", { level: 1, name: "Every model, its baseline and its limits" })).toBeVisible();
    await page.goForward();
    await expect(page.getByRole("heading", { level: 1, name: "Evidence, explanations and limits" })).toBeVisible();
    // Old links still land on the new pages.
    await page.goto("/#/ml");
    await expect(page.getByRole("heading", { level: 1, name: "Every model, its baseline and its limits" })).toBeVisible();
    await page.goto("/#/optimizer");
    await expect(page.getByRole("heading", { level: 1, name: /Where would .*trees do the most good\?/ })).toBeVisible();

    expect(problems).toEqual([]);
  });

  test("map layers, zone and cell selection, and trends", async ({ page }) => {
    const problems = watchProblems(page);
    await freshStart(page);
    await page.goto("/#/map");
    // Default layer: the decision engine's 50 m cell priority.
    await expect(page.locator(".map-chip")).toContainText("Cell priority");
    await expect(page.locator(".map-chip")).toContainText("447 cells");
    await expect(page.locator("path.leaflet-interactive")).toHaveCount(447);

    // Select a zone from the ranking table: details, map deep link and highlight update.
    await page.getByRole("region", { name: "Zone ranking table" }).getByRole("button", { name: "Central Zone" }).click();
    await expect(page.locator(".selection__title")).toHaveText("Central Zone");
    await expect(page).toHaveURL(/zone=Z03/);
    await expect(page.getByRole("table", { name: /Criterion scores, AHP weights/ })).toContainText("Zone priority");
    await expect(page.locator(".selection__score strong").first()).toHaveText("50.44");

    // The zone layer shows the mean cell priority; select a zone on the map itself.
    await page.getByRole("button", { name: "Zone priority", exact: true }).click();
    await expect(page.locator("path.leaflet-interactive")).toHaveCount(5);
    await page.locator(".map-frame").scrollIntoViewIfNeeded();
    const zoneBox = await page.locator("path.leaflet-interactive").first().boundingBox();
    await page.mouse.click(zoneBox.x + zoneBox.width / 2, zoneBox.y + zoneBox.height / 2);
    await expect(page.locator(".selection__title")).not.toHaveText("Central Zone");

    // Back to cells: select one and see its model profile.
    await page.getByRole("button", { name: "Cell priority", exact: true }).click();
    await expect(page.locator("path.leaflet-interactive")).toHaveCount(447);
    // Tag the existing SVG paths: if a selection re-created the layer, the tags would disappear.
    await page.evaluate(() => document.querySelectorAll("path.leaflet-interactive").forEach((node) => node.setAttribute("data-e2e-original", "1")));
    await page.getByRole("button", { name: "Reset map view to the full campus" }).click();
    await page.locator(".map-frame").scrollIntoViewIfNeeded();
    const cell = page.locator("path.leaflet-interactive").nth(200);
    const cellBox = await cell.boundingBox();
    await page.mouse.click(cellBox.x + cellBox.width / 2, cellBox.y + cellBox.height / 2);
    await expect(page.locator(".selection")).toContainText("50 m analysis cell");
    await expect(page.locator(".selection__title")).toHaveText(/^C_/);
    await expect(page.locator(".selection")).toContainText(/Cell priority|Not scored/);
    await expect(page.locator(".selection")).toContainText("Indicators");
    await expect(page.locator("path.leaflet-interactive")).toHaveCount(447);
    await expect(page.locator('path.leaflet-interactive[data-e2e-original="1"]')).toHaveCount(447);

    // The top cell of the engine opens with its full profile.
    await page.evaluate(() => { window.location.hash = "#/map?layer=priority&zone=Z03"; });
    await expect(page.locator(".selection__title")).toHaveText("Central Zone");

    // A link pasted into this tab, and back/forward, drive the selection (URL and panel agree).
    await page.evaluate(() => { window.location.hash = "#/map?layer=zone_priority&zone=Z05"; });
    await expect(page.locator(".selection__title")).toHaveText("South-West Zone");
    await expect(page.locator(".map-chip")).toContainText("Zone priority");
    await page.evaluate(() => { window.location.hash = "#/map?layer=zone_priority&zone=Z02"; });
    await expect(page.locator(".selection__title")).toHaveText("North-East Zone");
    await page.goBack();
    await expect(page.locator(".selection__title")).toHaveText("South-West Zone");
    await expect(page).toHaveURL(/zone=Z05/);
    await page.goForward();
    await expect(page.locator(".selection__title")).toHaveText("North-East Zone");

    // Indicator layers stay available.
    await page.getByRole("button", { name: "NDVI", exact: true }).click();
    await expect(page.locator(".map-chip")).toContainText("NDVI");
    await page.locator(".map-frame").scrollIntoViewIfNeeded();
    const again = await page.locator("path.leaflet-interactive").nth(200).boundingBox();
    await page.mouse.click(again.x + again.width / 2, again.y + again.height / 2);
    await expect(page.locator(".selection__title")).toHaveText(/^C_/);

    // Cell history in the trends view.
    await page.getByRole("button", { name: "Cell NDVI history" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Historical vegetation analysis" })).toBeVisible();
    await expect(page.getByRole("group", { name: "Analysis unit" }).getByRole("button", { name: "50 m cell" })).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator(".recharts-line-curve").first()).toBeVisible();
    await page.getByRole("group", { name: "Analysis unit" }).getByRole("button", { name: "Zone" }).click();
    await page.getByRole("button", { name: "Landsat" }).click();
    await expect(page.locator(".source-note").filter({ hasText: "not directly comparable with Sentinel-2" })).toBeVisible();
    await expect(page.getByText("Baseline (2014)")).toBeVisible();

    expect(problems).toEqual([]);
  });

  test("comparison, scenario lab, planting plan, guided insights and exports", async ({ page }) => {
    const problems = watchProblems(page);
    await freshStart(page);
    await page.goto("/#/compare");
    await expect(page.getByText(/^Central Zone is 5\.39 points above South-West Zone, mainly from /)).toBeVisible();
    await page.getByRole("checkbox", { name: "North-East Zone" }).check({ force: true });
    await expect(page.getByRole("table", { name: /Priority, criterion scores and indicators/ }).locator("thead th")).toHaveCount(5);

    const comparisonDownload = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export CSV" }).click();
    expect((await comparisonDownload).suggestedFilename()).toMatch(/^greenpulse-comparison-z03-z05-z02-\d{4}-\d{2}-\d{2}\.csv$/);

    await openView(page, "Scenario Lab", "What-if criterion weights");
    await expect(page.getByText("Hypothetical scenario — not the official AHP ranking", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("These are the official AHP weights, so the scenario reproduces the official ranking.")).toBeVisible();
    const builtUp = page.getByRole("spinbutton", { name: "Built-up raw weight" });
    await builtUp.fill("100");
    await builtUp.press("Enter");
    await expect(page.getByText(/of the official top 40 cells stay in the top 40/)).toBeVisible();
    await page.getByRole("button", { name: "Reset to official AHP weights" }).click();
    await expect(page.getByText("These are the official AHP weights, so the scenario reproduces the official ranking.")).toBeVisible();

    // Planting plan: switch budgets (precomputed by the optimiser) and export.
    await openView(page, "Planting Optimizer", /Where would 200 trees do the most good\?/);
    const budgets = page.getByRole("group", { name: "Number of trees" });
    await expect(budgets.getByRole("button", { name: "200 trees" })).toHaveAttribute("aria-pressed", "true");
    await budgets.getByRole("button", { name: "500 trees" }).click();
    await expect(budgets.getByRole("button", { name: "500 trees" })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("heading", { level: 1, name: "Where would 500 trees do the most good?" })).toBeVisible();
    await expect(page.locator(".keyfig").first()).toContainText("500 / 500");
    // The comparison uses baselines that obey the same constraints; the legacy unconstrained greedy is only a reference.
    await expect(page.getByText(/same constraints/).first()).toBeVisible();
    const planDownload = page.waitForEvent("download");
    await page.getByRole("button", { name: "Plan CSV" }).click();
    const plan = await planDownload;
    expect(plan.suggestedFilename()).toMatch(/^greenpulse-planting-plan-500-trees-\d{4}-\d{2}-\d{2}\.csv$/);
    expect(await readFile(await plan.path(), "utf8")).toContain("not verified planting sites");
    await page.getByRole("button", { name: "Show plan on map" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Campus priority map" })).toBeVisible();
    await expect(page.locator(".map-chip")).toContainText("Planting plan");

    await openView(page, "Insights", "Evidence, explanations and limits");
    await expect(page.getByRole("heading", { name: "How the priority is calculated" })).toBeVisible();
    await page.getByRole("button", { name: "Are the air-quality readings from campus sensors?" }).click();
    await expect(page.locator(".assistant__summary")).toContainText("No. The values are modelled");
    // An out-of-scope question gets an explicit refusal, never invented numbers or a zone link.
    await page.getByRole("button", { name: "Which tree species should be planted, and where?" }).click();
    await expect(page.locator(".assistant__unavailable")).toContainText("Not answered");
    await expect(page.getByRole("button", { name: "Show this zone on the map" })).toHaveCount(0);

    const rankingDownload = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export analysis" }).click();
    await page.getByRole("menuitem", { name: /Zone ranking/ }).click();
    const download = await rankingDownload;
    expect(download.suggestedFilename()).toMatch(/^greenpulse-zone-priority-\d{4}-\d{2}-\d{2}\.csv$/);
    const csv = await readFile(await download.path(), "utf8");
    expect(csv).toContain("# GreenPulse AI: Zone priority ranking (decision engine)");
    expect(csv).toMatch(/\r\n1,Z03,Central Zone,50\.44,/);
    expect(csv).not.toMatch(/pm_stress|priority_class/);

    await page.getByRole("button", { name: "Export analysis" }).click();
    await page.getByRole("menuitem", { name: /Printable report/ }).click();
    await expect(page.getByRole("heading", { level: 1, name: /Thapar Institute of Engineering and Technology campus/ })).toBeVisible();

    expect(problems).toEqual([]);
  });

  test("air-quality refresh, provider failure and API outage handling", async ({ page }) => {
    const problems = watchProblems(page);
    await freshStart(page);
    await page.goto("/#/air-quality");
    await expect(page.getByText("Modelled air-quality estimates near TIET campus, not readings from campus sensors.")).toBeVisible();
    await expect(page.getByText(/None — regional context only/)).toBeVisible();
    // Part B sections read the saved model results (/api/air/*).
    const sections = [
      "Current regional conditions", "Monitoring network and coverage", "What drives October–November PM2.5",
      "Fewer crop fires, cleaner air?", "Station-level evaluation, Oct–Nov 2026 holdout", "Historical next-day warning evaluation",
      "Trees and air, for the selected planting plan", "Validation and methodology",
    ];
    for (const title of sections) {
      await expect(page.getByRole("heading", { level: 2, name: title, exact: true })).toBeVisible();
    }
    await expect(page.getByRole("navigation", { name: /sections/i }).getByRole("link")).toHaveCount(sections.length);
    await expect(page.getByText("Fewer crop fires have not meant cleaner October-November air.").first()).toBeVisible();
    await expect(page.getByRole("img", { name: /Patiala, October-November 2026/ })).toBeVisible();
    await page.getByRole("group", { name: "Monitor" }).getByRole("button", { name: "Khanna", exact: true }).click();
    await expect(page.getByRole("img", { name: /Khanna, October-November 2026/ })).toBeVisible();
    // The B2 section is a historical evaluation with explicit issue and target dates, never a forecast.
    await expect(page.getByText(/Not a live forecast/).first()).toBeVisible();
    await expect(page.getByRole("heading", { name: /^Tomorrow/ })).toHaveCount(0);
    // B3 follows the shared planting budget.
    await expect(page.locator("#section-trees-title")).toBeVisible();
    await expect(page.getByRole("group", { name: "Chart range" })).toBeVisible();
    await page.getByRole("button", { name: "7D" }).click();

    const refreshed = page.waitForResponse((response) => response.url().includes("/api/environment/current?refresh=true"));
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    const response = await refreshed;
    expect(response.status()).toBe(200);
    const body = await response.json();
    const expectedLabel = { live: "Fresh fetch", cached: "Cached", stale: "Stale (last good)", unavailable: "Unavailable" }[body.freshness];
    await expect(page.locator(".freshness-badge strong")).toHaveText(expectedLabel);
    expect(body).not.toHaveProperty("stress_score");
    const summary = page.getByRole("region", { name: "Particulate summary" });
    const meanTile = summary.locator(".stat-tile").filter({ hasText: "24-h mean PM2.5" }).locator(".stat-tile__value");
    const shown = await meanTile.textContent();
    expect(problems).toEqual([]);

    // Simulated network failure: previous values stay visible and the error is explained.
    await page.route("**/api/environment/current**", (route) => route.abort("internetdisconnected"));
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await expect(page.getByText("Refresh failed", { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: /PM refresh failed/ })).toBeVisible();
    // The exact previously loaded value is still shown, not blanked or replaced.
    await expect(meanTile).toHaveText(shown);
    await page.unroute("**/api/environment/current**");
    await page.getByRole("button", { name: "Refresh", exact: true }).click();
    await expect(page.getByText("Refresh failed", { exact: true })).toBeHidden();
    await expect(page.getByRole("link", { name: /PM refresh failed/ })).toHaveCount(0);
  });

  test("a slow air-quality refresh never changes the priority and keeps the selection", async ({ page }) => {
    const problems = watchProblems(page);
    await freshStart(page);
    await page.goto("/#/overview");
    await expect(page.getByRole("region", { name: "Key indicators" }).getByText("99.3")).toBeVisible();

    // MOCK (clearly identified): the real refresh response with a very high PM2.5, delayed until released.
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    await page.route("**/api/environment/current?refresh=true", async (route) => {
      const real = await (await route.fetch()).json();
      real.freshness = "live";
      real.averages_24h = { ...(real.averages_24h || {}), pm2_5: 250.0 };
      await gate;
      await route.fulfill({ json: real });
    });

    await page.getByRole("button", { name: "Refresh modelled air quality" }).click();
    await expect(page.getByRole("link", { name: /Updating PM data/ })).toBeVisible();
    // While the request is pending: change route, zone and layer.
    await openView(page, "Spatial Explorer", "Campus priority map");
    await page.getByRole("region", { name: "Zone ranking table" }).getByRole("button", { name: "Central Zone" }).click();
    await page.getByRole("button", { name: "Tree cover", exact: true }).click();
    await page.getByRole("button", { name: "Zone priority", exact: true }).click();
    await openView(page, "Scenario Lab", "What-if criterion weights");
    await openView(page, "Spatial Explorer", "Campus priority map");
    release();

    await expect(page.getByRole("link", { name: /Updating PM data/ })).toHaveCount(0);
    await expect(page.locator(".selection__title")).toHaveText("Central Zone"); // selection survived the refresh
    await expect(page).toHaveURL(/zone=Z03/);
    // Air quality is context only: the zone priority is exactly the engine's value.
    await expect(page.locator(".selection__score strong").first()).toHaveText("50.44");
    await openView(page, "Overview", "Where greening helps the campus most");
    await expect(page.getByRole("region", { name: "Key indicators" }).getByText("250.0")).toBeVisible();

    // The export carries the refreshed air quality but the unchanged ranking.
    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Export analysis" }).click();
    await page.getByRole("menuitem", { name: /Analysis snapshot/ }).click();
    const snapshot = JSON.parse(await readFile(await (await download).path(), "utf8"));
    expect(snapshot.zone_ranking[0]).toMatchObject({ zone_id: "Z03" });
    expect(JSON.stringify(snapshot)).toContain("50.44");
    expect(snapshot.modelled_air_quality.averages_24h.pm2_5).toBe(250);
    await page.unroute("**/api/environment/current?refresh=true");
    expect(problems).toEqual([]);
  });

  test("map stays usable without background tiles or the zone GeoJSON", async ({ page }) => {
    await freshStart(page);
    await page.route("**/tile.openstreetmap.org/**", (route) => route.abort("internetdisconnected"));
    await page.goto("/#/map");
    await expect(page.locator("path.leaflet-interactive")).toHaveCount(447); // cell polygons render without tiles
    await page.getByRole("button", { name: "Zone priority", exact: true }).click();
    await expect(page.locator("path.leaflet-interactive")).toHaveCount(5);

    await page.route("**/thapar_zones.geojson", (route) => route.fulfill({ status: 404, body: "missing" }));
    await page.goto("/#/map?layer=zone_priority");
    await page.reload();
    await expect(page.locator(".map-message")).toContainText("Zone map file not found");
    // The table remains a working alternative for choosing a zone.
    await page.getByRole("region", { name: "Zone ranking table" }).getByRole("button", { name: "Central Zone" }).click();
    await expect(page.locator(".selection__title")).toHaveText("Central Zone");
    await page.getByRole("button", { name: "Cell priority", exact: true }).click();
    await expect(page.locator("path.leaflet-interactive")).toHaveCount(447); // cell layers still work
  });

  test("legacy ?layer= deep link opens the map on that layer", async ({ page }) => {
    await freshStart(page);
    await page.goto("/?layer=ndvi");
    await expect(page.getByRole("heading", { level: 1, name: "Campus priority map" })).toBeVisible();
    await expect(page.locator(".map-chip")).toContainText("NDVI");
    await expect(page).toHaveURL(/#\/map\?layer=ndvi/);
  });

  test("dashboard outage shows a recoverable error", async ({ page }) => {
    await freshStart(page);
    await page.route("**/dashboard", (route) => route.fulfill({ status: 503, contentType: "application/json", body: JSON.stringify({ detail: "Dataset validation failed: test outage" }) }));
    await page.goto("/");
    await expect(page.getByText("The dashboard could not load")).toBeVisible();
    await expect(page.getByText("Dataset validation failed: test outage")).toBeVisible();
    await page.unroute("**/dashboard");
    await page.getByRole("button", { name: "Retry" }).click();
    await expect(page.getByRole("region", { name: "Key indicators" }).getByText("99.3")).toBeVisible();
  });

  test("guided tour is opt-in, remembers completion, and settings persist", async ({ page }) => {
    const problems = watchProblems(page);
    await freshStart(page);
    await page.goto("/");
    await expect(page.getByRole("dialog", { name: "Campus overview" })).toHaveCount(0);
    await page.getByRole("button", { name: "Guided demo" }).click();
    const steps = ["Campus overview", "Interactive environmental map", "Why a zone ranks where it does", "Historical trends", "Scenario Lab"];
    for (const [index, title] of steps.entries()) {
      await expect(page.getByRole("dialog", { name: title })).toBeVisible();
      if (index === 1) {
        await page.getByRole("button", { name: "Back" }).click();
        await expect(page.getByRole("dialog", { name: steps[0] })).toBeVisible();
        await page.getByRole("button", { name: "Next" }).click();
      }
      if (index < steps.length - 1) await page.getByRole("button", { name: "Next" }).click();
    }
    await page.getByRole("button", { name: "Finish" }).click();
    await expect(page.locator(".tour")).toHaveCount(0);
    expect(await page.evaluate(() => document.activeElement?.tagName)).not.toBe("BODY");
    await page.goto("/#/overview");
    await page.reload();
    await expect(page.locator(".tour")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Replay guided demo" })).toBeVisible();

    await page.getByRole("button", { name: "Open settings" }).click();
    const dialog = page.getByRole("dialog", { name: "Settings" });
    await dialog.getByText("System", { exact: true }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme-preference", "system");
    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    expect(problems).toEqual([]);
  });

  test("mobile navigation drawer", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await freshStart(page);
    await page.goto("/");
    await page.getByRole("button", { name: "Open navigation" }).click();
    const drawer = page.getByRole("dialog", { name: "Navigation menu" });
    await expect(drawer).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();
    await page.getByRole("button", { name: "Open navigation" }).click();
    await drawer.getByRole("link", { name: "Air Quality" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Air quality and crop fires" })).toBeVisible();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });

  test("screenshots in both themes at desktop and mobile widths", async ({ browser }) => {
    for (const [name, viewport] of [["desktop", { width: 1440, height: 900 }], ["mobile", { width: 390, height: 844 }]]) {
      for (const theme of ["light", "dark"]) {
        const context = await browser.newContext({ viewport });
        const page = await context.newPage();
        await freshStart(page);
        await page.addInitScript((value) => localStorage.setItem("greenpulse:theme", value), theme);
        for (const view of ["overview", "map", "scenario", "air-quality"]) {
          await page.goto(`/#/${view}`);
          await expect(page.locator("main h1")).toBeVisible();
          await page.waitForLoadState("networkidle");
          await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
          await page.screenshot({ path: path.join(SCREENSHOT_DIR, `${name}-${theme}-${view}.png`), fullPage: true });
        }
        await context.close();
      }
    }
  });
});
