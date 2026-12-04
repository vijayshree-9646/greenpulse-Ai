import { useEffect, useState } from "react";
import { getAirSummary, isAbortError } from "../api";

/** Part B results for Models & Validation (GET /api/air/summary). Air failures never affect Part A sections. */
export function useAirSummary() {
  const [state, setState] = useState({ status: "loading", data: null, error: null });
  useEffect(() => {
    const controller = new AbortController();
    getAirSummary({ signal: controller.signal })
      .then((data) => setState({ status: data?.status === "done" ? "ready" : "unavailable", data, error: data?.status === "done" ? null : data?.note }))
      .catch((error) => {
        if (!isAbortError(error)) setState({ status: "error", data: null, error: error.message });
      });
    return () => controller.abort();
  }, []);
  return state;
}
