import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("../api", async () => {
  const actual = await vi.importActual("../api");
  return { ...actual, getPlan: vi.fn() };
});

const api = await import("../api");
const { usePlan } = await import("./usePlan");

function deferred() {
  let resolve;
  const promise = new Promise((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

describe("usePlan", () => {
  it("never shows a plan for a budget the user has already left, even when its response arrives last", async () => {
    // Responses that ignore the abort signal, resolved out of order: 100 is requested first and answers last.
    const pending = { 100: deferred(), 200: deferred() };
    vi.mocked(api.getPlan).mockImplementation((trees) => pending[trees].promise);
    const { result, rerender } = renderHook(({ trees }) => usePlan(trees), { initialProps: { trees: 100 } });
    expect(result.current.status).toBe("loading");
    rerender({ trees: 200 });
    await act(async () => pending[200].resolve({ tree_budget: 200, requested_trees: 200, allocated_trees: 200 }));
    await waitFor(() => expect(result.current.status).toBe("ready"));
    await act(async () => pending[100].resolve({ tree_budget: 100, requested_trees: 100, allocated_trees: 100 }));
    expect(result.current.plan.tree_budget).toBe(200);
    expect(result.current.status).toBe("ready");
  });

  it("reports loading while the next budget is fetched and keeps the previous plan visible", async () => {
    const pending = { 100: deferred(), 300: deferred() };
    vi.mocked(api.getPlan).mockImplementation((trees) => pending[trees].promise);
    const { result, rerender } = renderHook(({ trees }) => usePlan(trees), { initialProps: { trees: 100 } });
    await act(async () => pending[100].resolve({ tree_budget: 100 }));
    await waitFor(() => expect(result.current.status).toBe("ready"));
    rerender({ trees: 300 });
    expect(result.current.status).toBe("loading");           // the page disables plan export while this is true
    expect(result.current.plan.tree_budget).toBe(100);
    await act(async () => pending[300].resolve({ tree_budget: 300 }));
    await waitFor(() => expect(result.current.plan.tree_budget).toBe(300));
  });
});
