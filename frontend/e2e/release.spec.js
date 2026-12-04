import { readFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

/**
 * Release acceptance: every page renders against the real backend without console or HTTP errors, and the B3
 * tree estimate agrees between the API, the Planting Optimizer, its CSV export and the Air Quality page for
 * every tree budget. (Copilot and MCP tool payloads are compared with the API in backend/tests/test_hardening.py.)
 */
const API = process.env.E2E_API_URL || "http://127.0.0.1:8000";
const IGNORED_CONSOLE = [/Reduced Motion enabled/i, /Download the React DevTools/i];
const PAGES = ["overview", "map", "trends", "air-quality", "compare", "scenario", "planting", "models", "insights"];

function watchProblems(page) {
  const problems = [];
  page.on("console", (message) => {
    if (message.type() === "error" && !IGNORED_CONSOLE.some((pattern) => pattern.test(message.text()))) problems.push(`console: ${message.text()}`);
  });
  page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));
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

const kg = (value) => Number(value).toFixed(1);

test.describe("release acceptance", () => {
  test("every page renders from the active run without errors", async ({ page, request }) => {
    const health = await (await request.get(`${API}/health`)).json();
    expect(health.ml_integrity.status).toBe("ok");
    expect(health.air_integrity.b3_compatible).toBe(true);
    expect(health.air_integrity.decision_run_id).toBe(health.ml_integrity.run_id);
    const problems = watchProblems(page);
    await freshStart(page);
    for (const view of PAGES) {
      await page.goto(`/#/${view}`);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.getByText(/Something went wrong/i)).toHaveCount(0);
    }
    expect(problems).toEqual([]);
  });

  test("B3 agrees across the API, the Planting Optimizer, its export and the Air Quality page for every budget", async ({ page, request }) => {
    const problems = watchProblems(page);
    await freshStart(page);
    const budgets = (await (await request.get(`${API}/api/air/trees`)).json()).available_budgets;
    expect(budgets.length).toBeGreaterThan(1);
    const expected = {};
    for (const trees of budgets) {
      const plan = await (await request.get(`${API}/api/plan?trees=${trees}`)).json();
      const block = await (await request.get(`${API}/api/air/trees?trees=${trees}`)).json();
      expect(plan.air_benefit.status).toBe("done");
      expect(plan.air_benefit.removal_kg_per_year).toEqual(block.removal_kg_per_year);
      expect(plan.allocated_trees).toBeLessThanOrEqual(trees);
      expected[trees] = plan.air_benefit.removal_kg_per_year;
    }

    await page.goto("/#/planting");
    const group = page.getByRole("group", { name: "Number of trees" });
    for (const trees of budgets) {
      await group.getByRole("button", { name: `${trees} trees` }).click();
      await expect(page.getByRole("heading", { name: `The ${trees}-tree plan` })).toBeVisible();
      const figure = page.locator(".keyfig", { hasText: "PM2.5 deposited (B3)" });
      await expect(figure.locator(".keyfig__value")).toHaveText(`${kg(expected[trees].central)}kg/yr`);
      await expect(figure.locator(".keyfig__note")).toContainText(`${kg(expected[trees].low)}–${kg(expected[trees].high)} kg/yr`);
      const download = page.waitForEvent("download");
      await page.getByRole("button", { name: "Plan CSV" }).click();
      const csv = await readFile(await (await download).path(), "utf8");
      expect(csv).toContain(`# PM2.5 deposited (B3): ${kg(expected[trees].central)} kg/yr central (range ${kg(expected[trees].low)}–${kg(expected[trees].high)} kg/yr)`);
      expect(csv).toContain("A-20");
    }

    await page.goto("/#/air-quality");
    const budgetControl = page.getByRole("group", { name: "Tree budget" });
    for (const trees of budgets) {
      await budgetControl.getByRole("button", { name: String(trees), exact: true }).click();
      const figure = page.locator(".keyfig", { hasText: "PM2.5 deposited (central)" });
      await expect(figure.locator(".keyfig__value")).toHaveText(`${kg(expected[trees].central)}kg/yr`);
    }
    expect(problems).toEqual([]);
  });
});
