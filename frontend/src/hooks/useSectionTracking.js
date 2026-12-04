import { useCallback, useEffect, useState } from "react";

/**
 * Tracks which `[data-section]` element inside `rootRef` is in view and offers a smooth jump.
 * `ready` re-runs the observer once the sections have rendered.
 */
export function useSectionTracking(rootRef, ready, initial) {
  const [active, setActive] = useState(initial);

  useEffect(() => {
    if (!ready || typeof IntersectionObserver === "undefined") return undefined;
    const nodes = rootRef.current?.querySelectorAll("[data-section]") || [];
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((entry) => entry.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0];
        if (visible) setActive(visible.target.dataset.section);
      },
      { rootMargin: "-25% 0px -60% 0px" }
    );
    nodes.forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, [rootRef, ready]);

  const jump = useCallback(
    (id) => {
      const node = rootRef.current?.querySelector(`#section-${id}`);
      if (node) node.scrollIntoView({ behavior: "smooth", block: "start" });
      setActive(id);
    },
    [rootRef]
  );

  return { active, jump };
}
