// A sensor's meter (firmware 0.56.0, model/meter.ts): its options as the add-on keeps them (meter.validate), the
// thresholds and range the inspector starts from, and the firmware's plan of the face on every board's glass.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { canonicalOptions } from "../src/model/tile-options";
import { barCells, endWords, meterColors, meterMeasure, meterPlan, meterThresholds, rulerMarks, rulerStep, share, startThresholds, suggestRange, zoneColor,
  type MeterStyle, type PlanData } from "../src/model/meter";
import { uiScale } from "../src/model/ui-scale";
import { cardRoom } from "../src/model/card-layout";
import { tileFace } from "../src/model/tile-face";
import rules from "../src/model/page-rules.json";

describe("the meter's options (meter.validate)", () => {
  it("keeps no default and nothing of the meter on another display or another domain", () => {
    expect(canonicalOptions("sensor.co2", { display: "meter", meter: "ring", segments: 1, colors: undefined, thresholds: [] })).toEqual({ display: "meter" });
    expect(canonicalOptions("sensor.co2", { display: "meter", segments: 2, colors: ["green", "red"], thresholds: [1360] }))
      .toEqual({ display: "meter", segments: 2, thresholds: [1360] });
    expect(canonicalOptions("sensor.co2", { display: "meter", segments: 3, colors: ["red", "orange", "green"], thresholds: [20, 50], min: 0, max: 100, meter: "bar" }))
      .toEqual({ display: "meter", segments: 3, colors: ["red", "orange", "green"], thresholds: [20, 50], min: 0, max: 100, meter: "bar" });
    // One end of a range is no range; a range the wrong way round neither.
    expect(canonicalOptions("sensor.co2", { display: "meter", min: 400 })).toEqual({ display: "meter" });
    expect(canonicalOptions("sensor.co2", { display: "meter", min: 10, max: 5 })).toEqual({ display: "meter" });
    // One segment keeps a colour of its own and no thresholds.
    expect(canonicalOptions("sensor.co2", { display: "meter", colors: ["blue"], thresholds: [5] })).toEqual({ display: "meter", colors: ["blue"] });
    expect(canonicalOptions("sensor.co2", { display: "graph", meter: "tape", min: 0, max: 5, segments: 2, colors: ["green", "red"], thresholds: [4] })).toEqual({ display: "graph" });
    expect(canonicalOptions("light.a", { display: "meter", meter: "tape" })).toEqual({ display: "meter" });
  });

  it("starts the thresholds at 80 % and 90 % of the range, in round numbers of the sensor's unit", () => {
    expect(startThresholds(400, 1600, 3)).toEqual([1360, 1480]);
    expect(startThresholds(16, 26, 3)).toEqual([24, 25]);
    expect(startThresholds(0, 100, 3)).toEqual([80, 90]);
    expect(startThresholds(0, 3000, 3)).toEqual([2400, 2700]);
    expect(startThresholds(0, 100, 2)).toEqual([80]);
    expect(startThresholds(0, 100, 1)).toEqual([]);
    // Without thresholds of its own the screen puts them there too.
    expect(meterThresholds({ display: "meter", segments: 3, min: 400, max: 1600 })).toEqual([1360, 1480]);
    expect(meterColors({ display: "meter", segments: 3 })).toEqual(rules.meter.defaultColors["3"]);
  });

  it("paints a value in its segment's colour, or the tile's own with one segment", () => {
    const options = { display: "meter", segments: 3, thresholds: [800, 1200], min: 400, max: 1600 };
    expect(zoneColor(600, options, "#123456")).toBe(rules.meter.colors.green);
    expect(zoneColor(800, options, "#123456")).toBe(rules.meter.colors.orange);
    expect(zoneColor(1500, options, "#123456")).toBe(rules.meter.colors.red);
    expect(zoneColor(1500, { display: "meter" }, "#123456")).toBe("#123456");
    expect(zoneColor(1500, { display: "meter", colors: ["blue"] }, "#123456")).toBe(rules.meter.colors.blue);
  });

  it("suggests a range of its own that holds the value", () => {
    expect(suggestRange(840)).toEqual([0, 1000]);
    expect(suggestRange(-12)).toEqual([-20, 0]);
    expect(suggestRange(840, [420, 600, null, 1210])).toEqual([400, 1300]);
    const [low, high] = suggestRange(21.4, [19.2, 20.1, 23.8]);
    expect(low).toBeLessThanOrEqual(19.2); expect(high).toBeGreaterThanOrEqual(23.8);
  });

  it("is a face of its own for a sensor at every size", () => {
    const face = (columns: number, rows: number, full = false) => tileFace({ entity: "sensor.co2", options: { display: "meter" }, shape: { columns, rows }, full, wide: columns > 1,
      live: { state: "840", a: { unit_of_measurement: "ppm" } }, chosen: null, rangeReady: true, bigKeys: true, favorite: false, plugin: false, pluginRow: false, watch: false }).kind;
    for (const [c, r] of [[1, 1], [2, 1], [1, 2], [2, 2], [3, 2]]) expect(face(c, r)).toBe("meter");
    expect(face(4, 3, true)).toBe("meter");
  });
});

describe("the meter on the mockup: meter_card.h's plan (model/meter.ts meterPlan)", () => {
  // Every board's glass, lying down and standing up, in its own faces and the editor's estimate of their widths; every
  // span of its grid, from one cell to the whole glass (cardRoom). tests/test_editor_parity_faces.py holds the plan to the
  // firmware's on any room; this holds what the mockup draws on the rooms a screen has.
  const boards = Object.entries(JSON.parse(readFileSync("../screen_manager/app/boards.json", "utf8")) as Record<string, any>)
    .filter(([key]) => !key.includes("/")).flatMap(([, board]) => Object.values(board.orientations).map((way: any) => ({ ...board, ...way })));
  const data: PlanData = { number: "1184", unit: "ppm", words: "1184 ppm", name: "Office CO2", icon: "F0029", low: "400", high: "1600", percent: false, graph: false };
  const inside = (box: { x: number; y: number; w: number; h: number }, w: number, h: number) => box.x >= 0 && box.y >= 0 && box.x + box.w <= w && box.y + box.h <= h;
  const plans = (style: MeterStyle, extra: Partial<PlanData> = {}) => boards.flatMap((shape) => {
    const m = meterMeasure(shape), { px } = uiScale(shape), out = [];
    for (let columns = 1; columns <= shape.columns; columns++) for (let rows = 1; rows <= shape.rows; rows++) {
      const { width: w, height: h } = cardRoom(shape, { across: shape.columns, down: shape.rows, column: 0, row: 0, columns, rows, paged: false });
      out.push({ shape, w, h, plan: meterPlan(m, { ...data, ...extra }, style, w, h, 1200, px) });
    }
    return out;
  });

  for (const style of ["ring", "tape", "bar"] as MeterStyle[]) it(`keeps every part of the ${style} on the card`, () => {
    for (const { shape, w, h, plan } of plans(style, { graph: true })) {
      const where = `${shape.board} ${style} ${w}x${h}`, lines = meterMeasure(shape).line;
      for (const t of plan.texts) expect(inside({ x: t.x, y: t.y, w: t.w, h: lines[t.face] }, w, h), `${where}: ${t.s}`).toBe(true);
      // The ring as LVGL draws it, its radius half its diameter in whole pixels, open at the bottom (a quarter of it).
      const r = Math.trunc(plan.d / 2);
      if (plan.ring) expect(inside({ x: plan.cx - r, y: plan.cy - r, w: 2 * r, h: 1.5 * r + plan.thick / 2 }, w, h), where).toBe(true);
      if (plan.graph) expect(inside(plan.line, w, h), where).toBe(true);
      if (plan.tape) for (const mark of rulerMarks(plan, [400, 1600])) expect(mark.x >= plan.ruler.x && mark.x < plan.ruler.x + plan.ruler.w, where).toBe(true);
      if (plan.bar) for (const cell of barCells(plan, 0.5)) expect(inside(cell, w, h), where).toBe(true);
    }
  });

  it("grows the ring with its card, stands the bar up on a standing card and gives a roomy long ring the day", () => {
    const shape = boards.find((b) => b.board === "guition") ?? boards[0], m = meterMeasure(shape), { px } = uiScale(shape);
    const plan = (style: MeterStyle, w: number, h: number, graph = false) => meterPlan(m, { ...data, graph }, style, w, h, 1200, px);
    expect(plan("ring", 200, 200).d).toBeGreaterThan(plan("ring", 100, 100).d);
    expect(plan("bar", 100, 220).up).toBe(true);
    expect(plan("bar", 220, 100).up).toBe(false);
    expect(plan("ring", px(420), px(160), true).graph).toBe(true);
    expect(plan("ring", px(300), px(160), true).graph).toBe(false);
    // A long card's ring as the firmware has it: 42 % of the card wide at most, a thirteenth of that thick.
    const long = plan("ring", 300, 100);
    expect(long.d).toBe(Math.max(px(16), Math.min(100, 126)));
    expect(long.thick).toBe(Math.max(px(4), Math.trunc(long.d / 13)));
  });

  it("rules the tape from its range's start, both ends long, and lights the cells up to the value", () => {
    const shape = boards[0], m = meterMeasure(shape), { px } = uiScale(shape);
    const tape = meterPlan(m, data, "tape", 300, 120, 1200, px), marks = rulerMarks(tape, [400, 1600]);
    expect(marks[0]).toMatchObject({ x: tape.ruler.x, long: true });
    expect(marks[1]).toMatchObject({ x: tape.ruler.x + tape.ruler.w - 1, long: true });
    expect(rulerStep(1200, 8)).toBe(200);
    const bar = meterPlan(m, data, "bar", 300, 120, 1200, px), cells = barCells(bar, share(1000, [400, 1600]));
    expect(cells.filter((c) => c.lit).length).toBe(Math.round(0.5 * bar.count));
    expect(share(2000, [400, 1600])).toBe(1);
    expect(share(NaN, [400, 1600])).toBe(0);
  });

  it("writes a range's ends as the screen does", () => {
    expect([0, 1600, 21.5, 7.25, 0.333, -0.0001].map(endWords)).toEqual(["0", "1600", "21.5", "7.25", "0.33", "0"]);
  });
});
