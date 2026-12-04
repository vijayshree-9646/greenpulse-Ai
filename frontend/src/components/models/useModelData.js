import { useEffect, useState } from "react";
import { getMlDetails, getMlIntegrity, getMlSummary, isAbortError } from "../../api";

// The saved ML run changes only when the pipeline is re-run, so each read-only document is fetched
// once per page load and shared by Models & Validation and the Planting Optimizer. A failed request
// is dropped from the cache so the next mount retries.
const cache = new Map();
const LOADERS = { summary: getMlSummary, details: getMlDetails, integrity: getMlIntegrity };

function load(key) {
  if (!cache.has(key)) {
    const promise = Promise.resolve().then(() => LOADERS[key]()).catch((error) => {
      cache.delete(key);
      throw error;
    });
    cache.set(key, promise);
  }
  return cache.get(key);
}

/** For tests: forget cached documents. */
export function resetModelDataCache() {
  cache.clear();
}

/**
 * Loads read-only views of the saved ML run in parallel. Each part fails on its own: a missing
 * integrity report never hides the model results, and vice versa.
 */
export function useModelData(keys = ["summary", "details", "integrity"]) {
  const [state, setState] = useState({ status: "loading", summary: null, details: null, integrity: null, errors: {} });
  const signature = keys.join(",");
  useEffect(() => {
    let alive = true;
    const wanted = signature.split(",");
    Promise.allSettled(wanted.map(load)).then((settled) => {
      if (!alive) return;
      const next = { status: "ready", summary: null, details: null, integrity: null, errors: {} };
      wanted.forEach((key, index) => {
        const result = settled[index];
        if (result.status === "fulfilled") next[key] = result.value;
        else if (!isAbortError(result.reason)) next.errors[key] = result.reason?.message || "Request failed";
      });
      if (wanted.every((key) => !next[key])) next.status = "error";
      setState(next);
    });
    return () => {
      alive = false;
    };
  }, [signature]);
  return state;
}
