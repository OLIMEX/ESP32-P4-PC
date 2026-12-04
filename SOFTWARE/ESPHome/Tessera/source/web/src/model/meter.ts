/** A sensor's meter (firmware 0.56.0, screen_manager/app/meter.py, docs/METER.md): where a value stands in its range,
 * as a ring, a tape or a bar of cells. Its range, its colours and the thresholds between them, as the add-on keeps them
 * (defaults never stored), and the places of its parts on a card of any size for the editor's mockup (TileMeter.vue).
 * Pure: the tile's options, what Home Assistant reports and the card's room come in; nothing is read from a store. */
import rules from "./page-rules.json";
import type { TileOptions } from "../types";
import { cardLook } from "./card-layout";
import { lineOf, SETPOINT_GLYPHS, textWidth, uiScale, type Shape } from "./ui-scale";

export const METER = rules.meter;
export type MeterStyle = "ring" | "tape" | "bar";
export const METER_STYLES = METER.styles as MeterStyle[];
/** A meter's own choices on a tile's options (meter.KEYS). */
export const METER_KEYS = ["meter", "min", "max", "segments", "colors", "thresholds"] as const;
const COLORS = METER.colors as Record<string, string>;
const DEFAULT_COLORS = METER.defaultColors as Record<string, string[]>;
/** The colours a segment may have: Home Assistant's theme colours by name, with the swatch's colour. */
export const meterColorNames = Object.keys(COLORS);
export const meterHex = (name: string) => COLORS[name];
/** The colour a tape's pointer has without colours of its own: Home Assistant's deep orange. */
export const POINTER = COLORS["deep-orange"];

const finite = (value: unknown): value is number => typeof value === "number" && Number.isFinite(value);

/** The meter's look: the ring unless chosen. */
export const meterStyle = (options?: TileOptions): MeterStyle => (METER_STYLES.includes(options?.meter as MeterStyle) ? options!.meter as MeterStyle : "ring");
/** How many colours: one unless chosen. */
export const meterSegments = (options?: TileOptions): number => (METER.segments.includes(options?.segments as number) ? options!.segments as number : 1);
/** The tile's own range, when it has one. */
export const ownRange = (options?: TileOptions): [number, number] | null =>
  finite(options?.min) && finite(options?.max) && options!.min < options!.max ? [options!.min, options!.max] : null;
/** The range from Home Assistant: a percentage runs from 0 to 100, and so does any other value, as Home Assistant's gauge
 * card has it. */
export const haRange = (): [number, number] => [0, 100];
/** The range the meter shows: the tile's own, else Home Assistant's. */
export const meterRange = (options?: TileOptions): [number, number] => ownRange(options) ?? haRange();

/** The colour names of each segment as the screen paints them: the tile's own, or those chosen; null for one segment that
 * keeps the tile's own colour. */
export function meterColors(options?: TileOptions): (string | null)[] {
  const n = meterSegments(options), chosen = options?.colors;
  if (Array.isArray(chosen) && chosen.length === n && chosen.every((name) => typeof name === "string" && name in COLORS)) return chosen as string[];
  return n === 1 ? [null] : DEFAULT_COLORS[String(n)];
}
/** The thresholds between the segments in the sensor's unit: the tile's own, else where the screen puts them (the
 * shares of the range). */
export function meterThresholds(options?: TileOptions): number[] {
  const n = meterSegments(options), own = options?.thresholds;
  if (Array.isArray(own) && own.length === n - 1 && own.every(finite)) return own as number[];
  const [low, high] = meterRange(options);
  return startThresholds(low, high, n);
}

/** A step that reads well for a range this wide: a power of ten about a twentieth of it (400 – 1600 ppm: 10; 16 – 26 °C:
 * 0.1; 0 – 100 %: 1; 0 – 3000 W: 100). */
export function niceStep(span: number) {
  return span > 0 ? 10 ** Math.floor(Math.log10(span / 20)) : 1;
}
const round = (value: number, step: number) => {
  const digits = Math.max(0, -Math.floor(Math.log10(step)));
  return Number((Math.round(value / step) * step).toFixed(digits));
};
/** The thresholds a choice of segments starts from: 80 % and 90 % of the range, rounded to a step that reads well
 * (400 – 1600 ppm: 1360 and 1480; 16 – 26 °C: 24 and 25). Ascending, inside the range, or unrounded where the step is
 * too coarse for it. */
export function startThresholds(low: number, high: number, segments: number): number[] {
  const shares = METER.shares.slice(0, Math.max(0, segments - 1));
  const exact = shares.map((share) => low + share * (high - low));
  const step = niceStep(high - low), rounded = exact.map((value) => round(value, step));
  const ok = rounded.every((value, i) => value > low && value < high && (i === 0 || value > rounded[i - 1]));
  return ok ? rounded : exact;
}

/** The colour a value is painted in: its segment's (the last segment from its threshold up); `own` for one segment that
 * keeps the tile's own colour. */
export function zoneColor(value: number, options: TileOptions | undefined, own: string) {
  const colors = meterColors(options), thresholds = meterThresholds(options);
  let index = thresholds.findIndex((threshold) => value < threshold);
  if (index < 0) index = colors.length - 1;
  const name = colors[index];
  return name ? COLORS[name] : own;
}

// ---- A range of your own: what the inspector fills in when a value lies outside Home Assistant's ----
const ladder = (above: number) => {
  // The first of 1, 2, 5 times a power of ten above a number: 840 -> 1000, 21.4 -> 50.
  const power = 10 ** Math.floor(Math.log10(above));
  return [1, 2, 5, 10].map((m) => m * power).find((value) => value > above) ?? 10 * power;
};
/** A range that holds the value: from the lowest to the highest of the last hours where the editor has them, widened to
 * round numbers; else from 0 to a round number above it (or from one below it to 0). */
export function suggestRange(value: number, history?: (number | null)[] | null): [number, number] {
  const known = (history ?? []).filter(finite).concat(finite(value) ? [value] : []);
  if (!known.length) return [0, 100];
  const lo = Math.min(...known), hi = Math.max(...known);
  if (known.length > 1 && hi > lo) {
    const step = ladder((hi - lo) / 5) / 2;
    const low = Math.floor(lo / step) * step, high = Math.ceil(hi / step) * step;
    const digits = Math.max(0, -Math.floor(Math.log10(step)));
    if (high > low) return [Number(low.toFixed(digits)), Number(high.toFixed(digits))];
  }
  if (value > 0) return [0, ladder(value)];
  if (value < 0) return [-ladder(-value), 0];
  return [0, 100];
}

// ---- The options as the add-on keeps them (meter.validate) ----
/** A tile's meter choices without what nothing means: the ring, one segment, the default colours of two or three, no
 * thresholds for one; a range only as both ends, low below high; none of them on a tile whose display is not the meter or
 * that is no sensor. */
export function canonicalMeter(entity: string, out: TileOptions) {
  if (out.display !== "meter" || !entity.startsWith("sensor.")) { for (const key of METER_KEYS) delete out[key]; return; }
  for (const key of METER_KEYS) if (out[key] === undefined) delete out[key];
  if (out.meter === "ring") delete out.meter;
  if (!(finite(out.min) && finite(out.max) && out.min < out.max)) { delete out.min; delete out.max; }
  const n = meterSegments(out);
  if (out.segments === 1 || !METER.segments.includes(out.segments as number)) delete out.segments;
  if (Array.isArray(out.colors) && (out.colors.length !== n || (n > 1 && out.colors.join() === DEFAULT_COLORS[String(n)].join()))) delete out.colors;
  if (n === 1 || (Array.isArray(out.thresholds) && out.thresholds.length !== n - 1)) delete out.thresholds;
}

// ---- The meter on a card: meter_card.h's plan, one to one ----
// The firmware plans a card in its board's fixed faces (meter_card::plan) and paints the plan (meter_paint.h); the
// mockup takes the same plan, in glass pixels, and draws it. Every number here is the firmware's, its integer division
// as C++ truncates it (`div`) and its float arithmetic in float steps (`f`). tests/test_editor_parity_faces.py compiles
// meter_card.h and compares the plan on every board's shape. What the editor knows less exactly than the glass is in
// the measure it hands in (meterMeasure): its fonts' widths, and which icons the big face has.
export const LABEL = 0, SMALL = 1, CONTROL = 2, HEADLINE = 3, VALUE = 4, DIGITS = 5, ICON_WATCH = 6, ICON_MINI = 7, ICON = 8, ICON_BIG = 9;
/** meter_card::Face, in its order: the name, the small words, the control words, the headline, the big value, the
 * setpoint's digits (digits only), and four icon sizes. */
export type Face = number;
export type Align = "left" | "centre" | "right";
export type Role = "ink" | "muted";
/** meter_card::Measure: each face's line and its baseline above the line's bottom, a text's width, and whether a face
 * draws every glyph of a text. */
export type PlanMeasure = { line: number[]; base: number[]; width: (face: Face, text: string) => number; covers?: (face: Face, text: string) => boolean };
/** meter_card::Data: the words the tile writes and where the value stands. */
export type PlanData = { number: string; unit: string; words: string; name: string; icon: string; low: string; high: string; percent: boolean; graph: boolean };
export type Rect = { x: number; y: number; w: number; h: number };
export type PlanText = { x: number; y: number; w: number; face: Face; role: Role; align: Align; s: string };
export type MeterPlan = {
  style: MeterStyle; width: number; height: number;
  ring: boolean; cx: number; cy: number; d: number; thick: number; disc: number; icon: Face;
  tape: boolean; ruler: Rect; major: number; minor: number; pointer: number; over: number;
  bar: boolean; up: boolean; cells: Rect; cell: number; gap: number; count: number;
  graph: boolean; line: Rect; stroke: number;
  texts: PlanText[]; cut: number;
};
type Px = (n: number) => number;

const f = Math.fround;
const div = (a: number, b: number) => Math.trunc(a / b);
const clampInt = (v: number, lo: number, hi: number) => (v < lo ? lo : hi < v ? hi : v);
const right = (r: Rect) => r.x + r.w, bottom = (r: Rect) => r.y + r.h;
const h = (m: PlanMeasure, face: Face) => m.line[face];
const ascent = (m: PlanMeasure, face: Face) => m.line[face] - m.base[face];
const w = (m: PlanMeasure, face: Face, s: string) => m.width(face, s);
const has = (m: PlanMeasure, face: Face, s: string) => !m.covers || m.covers(face, s);

function emptyPlan(style: MeterStyle, width: number, height: number): MeterPlan {
  const none = { x: 0, y: 0, w: 0, h: 0 };
  return { style, width, height, ring: false, cx: 0, cy: 0, d: 0, thick: 0, disc: 0, icon: ICON, tape: false, ruler: { ...none }, major: 0, minor: 0,
    pointer: 0, over: 0, bar: false, up: false, cells: { ...none }, cell: 0, gap: 0, count: 0, graph: false, line: { ...none }, stroke: 0, texts: [], cut: 0 };
}
// A text shortened with an ellipsis until it fits `width`; `cut` counts it.
function fit(p: MeterPlan, m: PlanMeasure, face: Face, s: string, width: number) {
  if (w(m, face, s) <= width) return s;
  ++p.cut;
  const out = [...s];
  while (out.length) {
    out.pop();
    while (out.length && out[out.length - 1] === " ") out.pop();
    if (w(m, face, out.join("") + "…") <= width) return out.join("") + "…";
  }
  return "";
}
function add(p: MeterPlan, m: PlanMeasure, x: number, y: number, width: number, face: Face, role: Role, align: Align, s: string) {
  if (!s || width <= 0) return;
  const text = fit(p, m, face, s, width);
  if (text) p.texts.push({ x, y, w: width, face, role, align, s: text });
}
const upper = (s: string) => s.replace(/[a-z]/g, (c) => c.toUpperCase());
const STEPS = [0.01, 0.02, 0.05, 0.1, 0.2, 0.25, 0.5, 1, 2, 2.5, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000].map(f);
/** A step for a ruler's long marks that divides the range into whole parts, at most `most` of them (meter_card::ruler_step). */
export function rulerStep(span: number, most: number) {
  for (const s of STEPS) {
    const parts = f(span / s);
    if (parts >= f(0.999) && parts <= most && f(Math.abs(f(parts - Math.round(parts)))) < f(1e-3)) return s;
  }
  return 0;
}
/** The round step that makes at most `most` long marks (meter_card::nice_step). */
export function niceRulerStep(span: number, most: number) {
  for (const s of STEPS) if (f(span / s) <= most) return s;
  return f(10 ** Math.ceil(f(Math.log10(f(Math.max(span, 1) / most)))));
}

// ---- The words, as every look writes them.
function nameFace(m: PlanMeasure, name: string, width: number): Face {
  for (const face of [LABEL, CONTROL, SMALL]) if (w(m, face, name) <= width) return face;
  return SMALL;
}
type Pair = { n: Face; u: Face };
function pairWidth(m: PlanMeasure, d: PlanData, pair: Pair, px: Px) {
  const gap = d.unit === "%" ? px(1) : px(4);
  return w(m, pair.n, d.number) + (d.unit ? gap + w(m, pair.u, d.unit) : 0);
}
const PAIRS: Pair[] = [{ n: DIGITS, u: HEADLINE }, { n: VALUE, u: CONTROL }, { n: HEADLINE, u: SMALL }, { n: CONTROL, u: SMALL }, { n: LABEL, u: SMALL }, { n: SMALL, u: SMALL }];
function pairFace(m: PlanMeasure, d: PlanData, width: number, height: number, digits: boolean, px: Px): Pair {
  for (const st of PAIRS) {
    if (st.n === DIGITS && (!digits || !has(m, DIGITS, d.number))) continue;
    if (h(m, st.n) <= height && pairWidth(m, d, st, px) <= width) return st;
  }
  return PAIRS[5];
}
function pair(p: MeterPlan, m: PlanMeasure, d: PlanData, x: number, y: number, width: number, face: Pair, align: Align, px: Px) {
  const gap = d.unit === "%" ? px(1) : px(4), total = Math.min(width, pairWidth(m, d, face, px));
  const x0 = align === "left" ? x : align === "centre" ? x + div(width - total, 2) : x + width - total;
  const un = d.unit ? w(m, face.u, d.unit) : 0;
  add(p, m, x0, y, Math.max(1, total - (un ? gap + un : 0)), face.n, "ink", "left", d.number);
  if (un) add(p, m, x0 + total - un, y + ascent(m, face.n) - ascent(m, face.u), un, face.u, "muted", "left", d.unit);
}
const BIG: Pair = { n: DIGITS, u: HEADLINE };
const wordsWidth = (m: PlanMeasure, d: PlanData, face: Face, px: Px) => (face === DIGITS ? pairWidth(m, d, BIG, px) : w(m, face, d.words));
function wordsFit(m: PlanMeasure, d: PlanData, face: Face, width: number, height: number, px: Px) {
  if (face === DIGITS && !has(m, DIGITS, d.number)) return false;
  return h(m, face) <= height && wordsWidth(m, d, face, px) <= width;
}
function wordsFace(m: PlanMeasure, d: PlanData, width: number, height: number, px: Px): Face {
  for (const face of [DIGITS, VALUE, HEADLINE, CONTROL, LABEL]) if (wordsFit(m, d, face, width, height, px)) return face;
  return LABEL;
}
function words(p: MeterPlan, m: PlanMeasure, d: PlanData, x: number, y: number, width: number, face: Face, align: Align, px: Px, lift = 0) {
  if (face === DIGITS) pair(p, m, d, x, y, width, BIG, align, px);
  else add(p, m, x, y, width, face, "ink", align, d.words);
  const nf = nameFace(m, d.name, width);
  add(p, m, x, y + h(m, face) - lift + (h(m, LABEL) - h(m, nf)), width, nf, "muted", align, d.name);
}

// ---- The ring.
function ringAt(p: MeterPlan, m: PlanMeasure, d: PlanData, cx: number, cy: number, dia: number, thick: number) {
  p.ring = true; p.cx = cx; p.cy = cy; p.d = dia; p.thick = thick; p.disc = div(dia * 36, 100);
  // The largest icon face that fits the disc and has the glyph; else the smallest that has it.
  p.icon = ICON_WATCH;
  let found = false;
  for (const face of [ICON_BIG, ICON, ICON_MINI]) if (h(m, face) <= div(dia * 22, 100) && has(m, face, d.icon)) { p.icon = face; found = true; break; }
  if (!found) for (const face of [ICON_MINI, ICON, ICON_WATCH, ICON_BIG]) if (has(m, face, d.icon)) { p.icon = face; break; }
}
function planRing(p: MeterPlan, m: PlanMeasure, d: PlanData, r: Rect, px: Px) {
  // A long card: the ring at the left, the words beside it.
  if (r.w > div(r.h * 13, 10)) {
    const dia = Math.max(px(16), Math.min(r.h, div(r.w * 42, 100))), thick = Math.max(px(4), div(dia, 13));
    ringAt(p, m, d, r.x + div(dia, 2), r.y + div(r.h, 2), dia, thick);
    const c = { x: r.x + dia + px(14), y: r.y, w: r.w - dia - px(14), h: r.h };
    const face = wordsFace(m, d, c.w, div(c.h * 55, 100), px);
    words(p, m, d, c.x, c.y + div(c.h - h(m, face) - h(m, LABEL), 2), c.w, face, "left", px);
    return;
  }
  // The ends stand half a radius under the centre; the words start under them, with air between.
  let face: Face = LABEL, dia = 0;
  for (const x of [DIGITS, VALUE, HEADLINE, CONTROL, LABEL]) {
    dia = Math.min(div(r.w * 90, 100), Math.trunc(f(f(r.h - h(m, x) - h(m, LABEL) - px(6)) / f(0.79))));
    face = x;
    const thick = Math.max(px(5), div(dia, 14)), gap = Math.trunc(f(f(1.732) * f(f(dia / 2) - f(thick / 2)))) - thick - px(12);
    if (wordsFit(m, d, x, gap, div(dia * 22, 100), px)) break;
  }
  dia = Math.max(px(16), dia);
  const thick = Math.max(px(5), div(dia, 14));
  const total = Math.trunc(f(f(0.75) * dia)) + div(thick, 2) + px(6) + h(m, face) + h(m, LABEL);
  const cx = r.x + div(r.w, 2), cy = r.y + Math.max(0, div(r.h - total, 2)) + div(dia, 2);
  ringAt(p, m, d, cx, cy, dia, thick);
  // The digits' tops a little under the ends' round caps (a line's top holds some air of its own).
  const y = cy + Math.trunc(f(f(0.5) * f(f(dia / 2) - f(thick / 2)))) + div(thick, 2) + px(6) - div(2 * m.base[face], 3);
  words(p, m, d, r.x, Math.min(y, bottom(r) - h(m, face) - h(m, LABEL)), r.w, face, "centre", px);
}

// ---- The tape: a still ruler from the tile's minimum to its maximum, the pointer at the value.
function planRuler(p: MeterPlan, m: PlanMeasure, d: PlanData, t: Rect, span: number, px: Px) {
  const ends = !d.percent && t.h >= h(m, SMALL) + px(10);
  const r = { x: t.x, y: t.y, w: t.w, h: t.h - (ends ? h(m, SMALL) + px(2) : 0) };
  p.tape = true;
  p.pointer = Math.max(3, px(3));
  p.over = Math.max(2, px(4));
  // A number stands centred under its mark: the ruler draws in by half of each end's number, and always by half the
  // pointer and its rim.
  const rim = div(p.pointer, 2) + 1;
  const inL = Math.max(rim, ends ? div(w(m, SMALL, d.low) + 1, 2) : 0), inR = Math.max(rim, ends ? div(w(m, SMALL, d.high) + 1, 2) : 0);
  r.x += inL; r.w = Math.max(1, r.w - inL - inR);
  p.ruler = r;
  p.major = rulerStep(span, 8);
  if (!(p.major > 0)) p.major = niceRulerStep(span, 5);
  const majorPx = f(f(r.w * p.major) / span);
  p.minor = f(majorPx / 5) >= px(14) ? f(p.major / 5) : f(majorPx / 2) >= px(14) ? f(p.major / 2) : p.major;
  // Too many long marks for a narrow ruler: only the ends are long, the parts short between them.
  if (majorPx < px(14)) { p.minor = p.major; p.major = span; }
  if (ends) {
    const y = bottom(r) + px(2);
    for (const k of [0, 1]) {
      const s = k ? d.high : d.low, at = k ? right(r) - 1 : r.x, width = w(m, SMALL, s);
      add(p, m, Math.max(t.x, at - div(width, 2)), y, width + 1, SMALL, "muted", "left", s);
    }
  }
}
function planTape(p: MeterPlan, m: PlanMeasure, d: PlanData, r: Rect, span: number, px: Px) {
  const caps = upper(d.name);
  // A short card: the name and the value on one row, the tape under them.
  if (r.h < h(m, SMALL) + h(m, VALUE) + px(30)) {
    const face = pairFace(m, d, div(r.w, 2), div(r.h * 55, 100), false, px);
    const vw = Math.min(div(r.w, 2), pairWidth(m, d, face, px));
    add(p, m, r.x, r.y + ascent(m, face.n) - ascent(m, SMALL), r.w - vw - px(10), SMALL, "muted", "left", caps);
    pair(p, m, d, right(r) - vw, r.y, vw, face, "left", px);
    const ty = r.y + h(m, face.n) + px(4);
    planRuler(p, m, d, { x: r.x, y: ty, w: r.w, h: Math.max(px(8), bottom(r) - ty) }, span, px);
    return;
  }
  add(p, m, r.x, r.y, r.w, SMALL, "muted", "left", caps);
  const top = r.y + h(m, SMALL) + px(6), room = bottom(r) - top;
  const th = clampInt(div(room * 34, 100), px(22), px(56));
  const face = pairFace(m, d, r.w, room - th - px(10), true, px);
  const group = h(m, face.n) + px(8) + th, gy = top + Math.max(0, div(room - group, 2));
  pair(p, m, d, r.x, gy, r.w, face, "centre", px);
  planRuler(p, m, d, { x: r.x, y: gy + h(m, face.n) + px(8), w: r.w, h: th }, span, px);
}

// ---- The bar of cells.
function cellsIn(p: MeterPlan, b: Rect, up: boolean, px: Px) {
  b = { ...b, w: Math.max(1, b.w), h: Math.max(1, b.h) };
  const len = up ? b.h : b.w, depth = up ? b.w : b.h;
  p.bar = true; p.up = up; p.cells = b;
  p.cell = clampInt(div(depth, 12), Math.max(2, px(3)), Math.max(2, px(5)));
  p.gap = Math.max(1, div(p.cell * 3, 5));
  // At most 60 cells, as a real LED bar graph has: on a big card the cells grow wider instead.
  p.count = clampInt(div(len + p.gap, p.cell + p.gap), 10, 60);
}
function planBar(p: MeterPlan, m: PlanMeasure, d: PlanData, r: Rect, px: Px) {
  // A standing card: the bar stands up at the right, near a third of the card wide, the words at the top beside it.
  if (r.h > div(r.w * 11, 10)) {
    const bw = clampInt(div(r.w * 30, 100), Math.min(px(14), div(r.w, 2)), Math.max(1, div(r.w, 2)));
    cellsIn(p, { x: right(r) - bw, y: r.y, w: bw, h: r.h }, true, px);
    const room = r.w - bw - px(14);
    const face = wordsFace(m, d, room, div(r.h, 4), px);
    words(p, m, d, r.x, r.y, room, face, "left", px, px(2));
    return;
  }
  const least = clampInt(div(r.h * 20, 100), px(10), px(26));
  // A short card: the name and the value on one row, the cells under them.
  if (r.h < h(m, VALUE) + h(m, LABEL) + least + px(8)) {
    const face = wordsFace(m, d, div(r.w * 60, 100), Math.max(h(m, LABEL), r.h - least - px(6)), px);
    const vw = Math.min(div(r.w * 60, 100), wordsWidth(m, d, face, px));
    if (face === DIGITS) pair(p, m, d, right(r) - vw, r.y, vw, BIG, "left", px);
    else add(p, m, right(r) - vw, r.y, vw, face, "ink", "left", d.words);
    const nf = nameFace(m, d.name, r.w - vw - px(8));
    add(p, m, r.x, r.y + ascent(m, face) - ascent(m, nf), r.w - vw - px(8), nf, "muted", "left", d.name);
    const y = r.y + h(m, face) + px(6);
    cellsIn(p, { x: r.x, y, w: r.w, h: Math.max(px(6), bottom(r) - y) }, false, px);
    return;
  }
  const face = wordsFace(m, d, r.w, r.h - least - h(m, LABEL) - px(12), px);
  words(p, m, d, r.x, r.y, r.w, face, "left", px, px(2));
  const y = r.y + h(m, face) + h(m, LABEL) + px(12);
  cellsIn(p, { x: r.x, y, w: r.w, h: bottom(r) - y }, false, px);
}

/** A card's meter in `width` x `height` glass pixels (the card's content), as meter_card::plan makes it: the look's
 * parts and every text with its face, place and room. `span` is the range's width, `px` the board's ui::px. */
export function meterPlan(m: PlanMeasure, d: PlanData, style: MeterStyle, width: number, height: number, span: number, px: Px): MeterPlan {
  const p = emptyPlan(style, width, height);
  if (width < 4 || height < 4) return p;
  span = span > 0 ? f(span) : 1;
  const r = { x: 0, y: 0, w: width, h: height };
  if (style === "tape") { planTape(p, m, d, r, span, px); return p; }
  if (style === "bar") { planBar(p, m, d, r, px); return p; }
  // A roomy long ring card in halves: the ring as on any card of the left half's shape, the last 24 hours in the right.
  if (d.graph && width > div(height * 13, 10) && width >= px(360)) {
    const gap = px(16), left = div(width - gap, 2);
    planRing(p, m, d, { x: 0, y: 0, w: left, h: height }, px);
    p.graph = true;
    p.line = { x: left + gap, y: px(4), w: width - left - gap, h: height - px(4) };
    p.stroke = Math.max(2, px(2));
    return p;
  }
  planRing(p, m, d, r, px);
  return p;
}

// ---- The plan as meter_paint.h paints it ----
/** Where a value stands in the range, from 0 to 1, as the screen counts it (meter_paint::share). */
export function share(value: number, [low, high]: [number, number]) {
  if (!Number.isFinite(value)) return 0;
  return Math.min(1, Math.max(0, f(f(f(value) - f(low)) / Math.max(f(1e-6), f(f(high) - f(low))))));
}
// std::remainder: what is left of `a` past the multiple of `b` nearest to it (halves to the even one), exact as C++'s.
function remainder(a: number, b: number) {
  const q = a / b, n = Math.abs(q % 1) === 0.5 ? 2 * Math.round(q / 2) : Math.round(q);
  return a - n * b;
}
/** The tape's marks (meter_paint::paint_tape): both ends long, and a mark at every short step from the start, long on
 * the long steps; each its x on the ruler and its height up from the ruler's bottom. */
export function rulerMarks(p: MeterPlan, [low, high]: [number, number]) {
  const r = p.ruler, span = Math.max(f(1e-6), f(f(high) - f(low)));
  const mark = (x: number, big: boolean) => ({
    x: r.x + Math.min(r.w - 1, Math.round(f(f(f(f(x) - f(low)) / span) * (r.w - 1)))), h: Math.max(1, big ? div(r.h * 60, 100) : div(r.h * 30, 100)), long: big });
  const marks = [mark(low, true), mark(high, true)];
  for (let i = 1; i < 400; ++i) {
    const x = f(f(low) + f(i * p.minor));
    if (x >= f(f(high) - f(p.minor / 10))) break;
    marks.push(mark(x, Math.abs(remainder(f(x - f(low)), p.major)) < f(p.minor / 10)));
  }
  return marks;
}
/** The tape's pointer at a share of the range: its box (a touch over the ruler, rounded at its ends), drawn on a rim of
 * the card's colour a pixel wider either side. */
export function rulerPointer(p: MeterPlan, at: number) {
  const x = p.ruler.x + Math.round(f(at * (p.ruler.w - 1)));
  return { x: x - div(p.pointer, 2), y: p.ruler.y - p.over, w: p.pointer, h: p.ruler.h + p.over };
}
/** The bar's cells (meter_paint::paint_bar): each one's box, and how many are lit at a share of the range. */
export function barCells(p: MeterPlan, at: number) {
  const b = p.cells, len = p.up ? b.h : b.w, n = p.count, lit = Math.round(f(at * n));
  return Array.from({ length: n }, (_, i) => {
    const a = div(len * i, n), e = div(len * (i + 1), n) - p.gap, size = Math.max(1, e - a);
    return { ...(p.up ? { x: b.x, y: bottom(b) - e, w: b.w, h: size } : { x: b.x + a, y: b.y, w: size, h: b.h }), lit: i < lit, middle: (i + 0.5) / n };
  });
}

/** The last day's line beside a long ring (meter_paint::paint_graph): a smooth line (Catmull-Rom) through the samples
 * in 63 points, inside the plan's line less half its stroke; none on a line too small for it. */
export function graphPoints(p: MeterPlan, history: (number | null)[], px: Px) {
  const s = history.filter((v): v is number => v !== null && Number.isFinite(v)).map(f), n = s.length, b = p.line, lw = p.stroke;
  if (n < 2 || b.w < px(30) || b.h < px(16)) return [];
  let lo = Math.min(...s), hi = Math.max(...s);
  if (hi - lo < 1e-6) { lo -= 1; hi += 1; }
  const at = (j: number) => s[Math.min(n - 1, Math.max(0, j))];
  return Array.from({ length: 63 }, (_, k) => {
    const t = (k * (n - 1)) / 62, i = Math.min(n - 2, Math.trunc(t)), u = t - i;
    const p0 = at(i - 1), p1 = at(i), p2 = at(i + 1), p3 = at(i + 2);
    const y = 0.5 * (2 * p1 + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u * u * u);
    const py = b.y + lw / 2 + (b.h - lw) * (1 - (y - lo) / (hi - lo));
    return { x: b.x + lw / 2 + ((b.w - lw) * t) / (n - 1), y: Math.min(bottom(b), Math.max(b.y, py)) };
  });
}
/** A range's end as the screen writes it (meter_view end_words): whole numbers whole, the rest with up to two places,
 * before the region's marks. */
export function endWords(value: number) {
  return Math.abs(value - Math.round(value)) < 1e-3 ? String(Math.round(value)).replace(/^-0$/, "0")
    : value.toFixed(2).replace(/0+$/, "").replace(/\.$/, "").replace(/^-0$/, "0");
}

/** The faces' sizes on a board, in meter_card::Face's order (meter_view.cpp faces: the label, small, control, headline,
 * watch value and setpoint fonts, the watch, mini, tile and big icons); the big icon face is not in boards.json, so it
 * is the look's, scaled to the board. */
export function meterFaces(shape: Shape) {
  const look = cardLook(shape), { large, px } = uiScale(shape), fonts = shape.fonts || {};
  return [look.label, look.sublabel, look.sublabelBig, look.headline, look.watch, look.setpoint,
    fonts.watch_icon ?? Math.max(8, px(large ? 18 : 12)), look.iconMini, look.icon, Math.max(8, px(large ? 64 : 40))];
}
/** The mockup's measure of a board's faces: Roboto's line and baseline at each size, a text's width as `width` says
 * (the page's own measure in TileMeter, an estimate without one), the setpoint's digits only for digits, and no big
 * icon (the editor does not know which icons that face has). */
export function meterMeasure(shape: Shape, width?: (text: string, size: number, face: Face) => number): PlanMeasure {
  const sizes = meterFaces(shape);
  return { line: sizes.map(lineOf), base: sizes.map((size) => lineOf(size) - Math.ceil(size * 0.927734375)),
    width: (face, text) => (width ? width(text, sizes[face], face) : textWidth(text, sizes[face])),
    covers: (face, text) => (face === DIGITS ? [...text].every((ch) => SETPOINT_GLYPHS.has(ch)) : face !== ICON_BIG) };
}

/** A colour of the theme mixed over another: `weight` of the first, from 0 to 1 (a dimmed cell, a tinted circle). */
export function tint(color: string, over: string, weight: number) {
  const a = parseInt(color.slice(1), 16), b = parseInt(over.slice(1), 16);
  const mixed = [16, 8, 0].reduce((out, shift) => out | (Math.round(((a >> shift) & 255) * weight + ((b >> shift) & 255) * (1 - weight)) << shift), 0);
  return `#${mixed.toString(16).padStart(6, "0")}`;
}

/** The arc of a ring that opens at the bottom (240°, from 150° to 390°, clockwise), from one share of it to another. */
export function arcPath(cx: number, cy: number, r: number, from: number, to: number) {
  const angle = (s: number) => ((150 + 240 * s) * Math.PI) / 180;
  const point = (s: number) => `${(cx + r * Math.cos(angle(s))).toFixed(2)} ${(cy + r * Math.sin(angle(s))).toFixed(2)}`;
  return `M${point(from)} A${r.toFixed(2)} ${r.toFixed(2)} 0 ${(to - from) * 240 > 180 ? 1 : 0} 1 ${point(to)}`;
}
