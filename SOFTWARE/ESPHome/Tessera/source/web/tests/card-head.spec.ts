// The head of a card of one row (model/card-layout.ts cardHead, headSharesLine): the name and the state as two lines
// where they stand, and on one shared line where the room is too low for two. That is a card in a section one row high,
// whose title takes its room from that one row: on a reTerminal D1001 the state was cut in half by the card's foot
// (2026-11-29). tests/test_editor_parity.py holds the same on every board to the firmware (runtime_tiles one_line).
import { describe, expect, it } from "vitest";
import { cardHead, cardLook, cardRoom, headSharesLine } from "../src/model/card-layout";
import { insideMargins, sectionMetrics } from "../src/model/sections";
import boards from "../../screen_manager/app/boards.json";

const d1001 = (boards as Record<string, any>).reterminald1001;
const place = { across: d1001.columns, down: d1001.rows, column: 0, row: 0, columns: 1, rows: 1, paged: true };
const inSection = () => {
  const m = sectionMetrics(d1001), low = insideMargins(m, 1, 0, 0);
  return cardRoom(d1001, { ...place, inner: -(low.top + low.bottom), margin: m.pad });
};

describe("the head of a card of one row", () => {
  it("keeps the name and the state as two lines in a full row", () => {
    const room = cardRoom(d1001, place), head = cardHead(d1001, cardLook(d1001), room, 0, "F0335", true, false, true, "Off");
    expect(head.value?.right).toBeUndefined();
    expect(head.value!.y).toBeGreaterThanOrEqual(head.title.y + head.title.line);
    expect(head.value!.y + head.value!.line).toBeLessThanOrEqual(room.height);
    expect(head.value!.width).toBe(head.title.width);
  });

  it("has them share one line in a section one row high, the state at the right", () => {
    const loose = cardRoom(d1001, place), room = inSection();
    expect(room.height).toBeLessThan(loose.height);
    const head = cardHead(d1001, cardLook(d1001), room, 0, "F0335", true, false, true, "Off");
    expect(head.value?.right).toBe(true);
    // Their feet level, the one line centred on the room and inside it: nothing for the card's foot to cut.
    expect(head.value!.y + head.value!.line).toBe(head.title.y + head.title.line);
    expect(head.title.y).toBe(Math.trunc((room.height - head.title.line) / 2));
    expect(head.title.y + head.title.line).toBeLessThanOrEqual(room.height);
    // The state ends where the room ends, in at most 55 % of the line; the name ends before it starts.
    expect(head.value!.x + head.value!.width).toBe(room.width);
    expect(head.value!.width).toBeLessThanOrEqual(Math.trunc(((room.width - head.title.x) * 55) / 100));
    expect(head.title.x + head.title.width).toBeLessThan(head.value!.x);
  });

  it("leaves a head that hands over no words its two lines (a full card's head)", () => {
    const head = cardHead(d1001, cardLook(d1001), inSection(), 0, "F0335", true, true, false);
    expect(head.value?.right).toBeUndefined();
    expect(head.value!.y).toBeGreaterThan(head.title.y);
  });

  it("lets the second line hang into the card's padding, never past it", () => {
    expect(headSharesLine(60, 13, 52)).toBe(false); // two lines stand in the room
    expect(headSharesLine(40, 13, 52)).toBe(false); // the second ends 12 px into 13 px of padding
    expect(headSharesLine(39, 13, 52)).toBe(false); // at the padding's end
    expect(headSharesLine(38, 13, 52)).toBe(true); // past it: one line
    expect(headSharesLine(0, 13, 52)).toBe(true);
  });
});
