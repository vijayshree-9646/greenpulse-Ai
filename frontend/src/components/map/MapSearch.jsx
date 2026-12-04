import { useId, useMemo, useState } from "react";
import { Search } from "lucide-react";

const normalise = (text) => String(text || "").toLowerCase().replace(/\s+/g, " ").trim();

/**
 * Find a zone (by ID or name) or a 50 m cell (by ID, e.g. "C_12636,67180" or "12636,67180").
 * Unscored fragments can be found too: their panel explains why they carry no priority.
 */
export default function MapSearch({ zones = [], cellFeatures = [], onSelectZone, onSelectCell }) {
  const inputId = useId();
  const listId = useId();
  const [query, setQuery] = useState("");
  const [message, setMessage] = useState("");

  const options = useMemo(() => {
    const zoneOptions = zones.map((zone) => ({ kind: "zone", id: String(zone.zone_id), label: `${zone.zone_id} · ${zone.zone_name || ""}`.trim(), zoneId: String(zone.zone_id) }));
    const cellOptions = cellFeatures.map((feature) => feature.properties || {}).filter((cell) => cell.cell_id).map((cell) => ({
      kind: "cell", id: String(cell.cell_id), zoneId: cell.zone_id ? String(cell.zone_id) : null,
      label: `${cell.cell_id}${cell.scored === false ? " (not scored)" : ""}`,
    }));
    return [...zoneOptions, ...cellOptions];
  }, [zones, cellFeatures]);

  const submit = (event) => {
    event.preventDefault();
    const text = normalise(query);
    if (!text) return;
    const bare = text.replace(/^c_/, "").replace(/\s*\(not scored\)$/, "");
    const match = options.find((option) => normalise(option.id) === text || normalise(option.label) === text || normalise(option.id).replace(/^c_/, "") === bare)
      || options.find((option) => normalise(option.label).includes(text));
    if (!match) {
      setMessage(`No zone or cell matches “${query.trim()}”.`);
      return;
    }
    setMessage(match.kind === "zone" ? `Showing zone ${match.label}.` : `Showing cell ${match.id}.`);
    if (match.kind === "zone") onSelectZone(match.id, "search");
    else onSelectCell(match.id, match.zoneId, "search");
  };

  return (
    <form className="map-search" role="search" onSubmit={submit}>
      <label htmlFor={inputId} className="sr-only">Find a zone or 50 m cell</label>
      <Search size={16} aria-hidden="true" />
      <input id={inputId} type="search" list={listId} value={query} placeholder="Find a zone or cell ID" autoComplete="off" spellCheck="false"
        onChange={(event) => { setQuery(event.target.value); setMessage(""); }} />
      <datalist id={listId}>
        {options.map((option) => <option key={`${option.kind}:${option.id}`} value={option.kind === "zone" ? option.label : option.id} />)}
      </datalist>
      <button type="submit" className="button button--secondary button--sm">Find</button>
      <p className="map-search__message" role="status">{message}</p>
    </form>
  );
}
