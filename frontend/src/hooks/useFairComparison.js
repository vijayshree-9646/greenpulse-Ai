import { useEffect, useState } from "react";
import { getPlanFairComparison, isAbortError } from "../api";

/** Optimiser vs constraint-matched baselines at every budget (GET /api/plan/fair-comparison). */
export function useFairComparison(enabled = true) {
  const [state, setState] = useState({ status: enabled ? "loading" : "idle", data: null, error: null });
  useEffect(() => {
    if (!enabled) return undefined;
    const controller = new AbortController();
    getPlanFairComparison({ signal: controller.signal })
      .then((data) => setState({ status: data?.available === false ? "unavailable" : "ready", data, error: data?.available === false ? data.note : null }))
      .catch((error) => {
        if (!isAbortError(error)) setState({ status: "error", data: null, error: error.message });
      });
    return () => controller.abort();
  }, [enabled]);
  return state;
}
