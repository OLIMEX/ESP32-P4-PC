// The inks a screen's preview prints with (stores/screen.ts inksOf, docs/PAPER.md): a glass of e-paper shows its
// preview as the panel prints it, a glass that is lit as it always did.
import { describe, expect, it } from "vitest";
import { inksOf } from "../src/stores/screen";
import { previewProfiles } from "../src/model/preview";
import type { BoardChoice, Screen } from "../src/types";
import boards from "../../screen_manager/app/boards.json";

const screen = (shape: Record<string, unknown> | null) => ({ id: "s", name: "s", shape } as unknown as Screen);

describe("inksOf", () => {
  it("takes a screen's own shape, as the add-on gives it: the inks that screen prints with now", () => {
    expect(inksOf(screen({ width: 800, height: 480, columns: 4, rows: 4, inks: 2 }))).toBe(2);
    expect(inksOf(screen({ width: 800, height: 480, columns: 4, rows: 4, inks: 4 }))).toBe(4);
  });
  it("a screen's own inks win over what its board starts with (its setting Greys, turned on)", () => {
    expect(inksOf(screen({ width: 800, height: 480, columns: 4, rows: 4, inks: 4, catalog: { inks: 2 } }))).toBe(4);
    expect(inksOf(screen({ width: 800, height: 480, columns: 4, rows: 4, inks: 2, catalog: { inks: 2 } }))).toBe(2);
  });
  it("takes a preview screen's from its board", () => {
    expect(inksOf(screen({ width: 800, height: 480, columns: 2, rows: 2, catalog: { inks: 2 } }))).toBe(2);
  });
  it("is 0 for a glass that is lit, and for no screen at all", () => {
    expect(inksOf(screen({ width: 480, height: 480, columns: 2, rows: 2 }))).toBe(0);
    expect(inksOf(screen(null))).toBe(0);
    expect(inksOf(undefined)).toBe(0);
  });
});

// A preview screen (New screen's example) is made of the board choice the app hands over (firmware.py _board_choice,
// which carries the board's inks: tests/test_board_catalog.py): its Preview prints a board of e-paper in its inks.
describe("a preview screen of a board", () => {
  const all = boards as unknown as Record<string, Record<string, unknown> & { catalog: Record<string, unknown> }>;
  const choice = (key: string): BoardChoice => {
    const { catalog, ...rest } = all[key];
    return { ...rest, ...catalog, inks: Number(rest.inks ?? 0) } as unknown as BoardChoice;
  };
  const shapeOf = (key: string) => previewProfiles({ [key]: choice(key) }).find((p) => p.board === key)!.shape;
  // A screen that is not installed yet prints what its board starts with: black and white, with Greys off.
  it.each(["reterminale1001", "reterminalsticky"])("%s prints in black and white, as a screen of it starts", (key) => {
    expect(inksOf({ id: "virtual.x", name: "x", shape: shapeOf(key) } as unknown as Screen)).toBe(2);
    expect(all[key].greys).toBe(4);
  });
  it("a lit board stays in colour", () => {
    expect(inksOf({ id: "virtual.x", name: "x", shape: shapeOf("guition") } as unknown as Screen)).toBe(0);
  });
});
