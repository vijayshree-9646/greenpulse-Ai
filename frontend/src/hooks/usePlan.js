import { useEffect, useState } from "react";
import { getPlan, isAbortError } from "../api";

/**
 * Loads the precomputed planting plan for `trees` (one of the API's available budgets).
 * The previous plan stays visible while the next one loads. `trees = null` loads nothing.
 */
export function usePlan(trees) {
  const [state, setState] = useState({ trees: null, plan: null, error: null });
  useEffect(() => {
    if (!trees) return undefined;
    const controller = new AbortController();
    let current = true; // a response for a budget the user has already left is ignored, even if it resolves late
    getPlan(trees, { signal: controller.signal })
      .then((plan) => {
        if (current) setState({ trees, plan, error: null });
      })
      .catch((error) => {
        if (current && !isAbortError(error)) setState({ trees, plan: null, error: error.message });
      });
    return () => {
      current = false;
      controller.abort();
    };
  }, [trees]);
  const status = !trees ? "idle" : state.trees !== trees ? "loading" : state.error ? "error" : "ready";
  return { status, plan: state.plan, error: state.error };
}
