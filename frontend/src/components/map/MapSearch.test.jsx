import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import MapSearch from "./MapSearch";

const zones = [
  { zone_id: "Z01", zone_name: "Academic core" },
  { zone_id: "Z02", zone_name: "Hostel belt" },
];
const cellFeatures = [
  { properties: { cell_id: "C_12636,67180", zone_id: "Z02", scored: true } },
  { properties: { cell_id: "C_12612,67168", zone_id: "Z01", scored: false } },
];

function setup() {
  const onSelectZone = vi.fn();
  const onSelectCell = vi.fn();
  render(<MapSearch zones={zones} cellFeatures={cellFeatures} onSelectZone={onSelectZone} onSelectCell={onSelectCell} />);
  const input = screen.getByLabelText("Find a zone or 50 m cell");
  const find = (text) => {
    fireEvent.change(input, { target: { value: text } });
    fireEvent.submit(input.closest("form"));
  };
  return { onSelectZone, onSelectCell, find };
}

describe("MapSearch", () => {
  it("finds a zone by ID or by part of its name", () => {
    const { onSelectZone, find } = setup();
    find("z02");
    expect(onSelectZone).toHaveBeenLastCalledWith("Z02", "search");
    find("academic");
    expect(onSelectZone).toHaveBeenLastCalledWith("Z01", "search");
  });

  it("finds a cell with or without the C_ prefix, including unscored cells", () => {
    const { onSelectCell, find } = setup();
    find("12636,67180");
    expect(onSelectCell).toHaveBeenLastCalledWith("C_12636,67180", "Z02", "search");
    find("C_12612,67168");
    expect(onSelectCell).toHaveBeenLastCalledWith("C_12612,67168", "Z01", "search");
  });

  it("reports a miss without selecting anything", () => {
    const { onSelectZone, onSelectCell, find } = setup();
    find("Z99");
    expect(onSelectZone).not.toHaveBeenCalled();
    expect(onSelectCell).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent("No zone or cell matches “Z99”.");
  });
});
