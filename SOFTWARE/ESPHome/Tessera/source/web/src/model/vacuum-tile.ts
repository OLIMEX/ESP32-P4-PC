// A robot vacuum's larger tile (docs/VACUUM.md, "A larger tile") in glass pixels, as the screen lays it out
// (vacuum_tile.h). One line that never changes and one ground over it: the line stands at the bottom (the robot's icon,
// its name with its battery, its state, and the keys at the right), the ground runs to the card's edges and holds the
// map, the rooms as icons, the routines as words, or the map with the rooms. How far a run is is a thin line on the seam
// between the two. A narrow tile gives way in a fixed order: the word that opens the rooms, then the robot's icon with
// the battery. Pure: the board's shape, the card's room and what the robot has come in; TileVacuum draws what this places.
import { lineOf, textWidth, touchMin, uiScale } from "./ui-scale";

type Shape = Parameters<typeof uiScale>[0] & { spacing?: { circle?: number } };
/** A text's width in glass pixels in `size`, bold or not: the page's own measure where it has one, else an estimate. */
type Measure = (text: string, size: number, bold?: boolean) => number;
let width: Measure = (text, size) => textWidth(text, size);
export const VACUUM_FACES = ["map", "rooms", "routines", "map_rooms"];
export type Box = { x: number; y: number; w: number; h: number };
export type Place = Box & { index: number };
type More = (Box & { count: number }) | null;
export type VacuumLayout = {
  foot: Box; hero: Box | null; seam: (Box & { fill: number }) | null; circle: Box | null; text: Box; battery: boolean;
  pill: Box | null; second: Box | null; first: Box; inner: Box | null; map: Box | null;
  rooms: Place[]; words: boolean; roomCircle: number; bigIcons: boolean; more: More; routines: Place[]; routinesMore: More;
  fonts: { label: number; small: number; mini: number; icon: number; watchIcon: number };
};
export type VacuumInput = {
  face: string; width: number; height: number; rooms: string[]; routines: string[]; map: boolean; second: boolean; pill: string;
  state: string; battery: number | null; progress: number | null; radius: number; pad: number; padTop?: number; measure?: Measure;
};

/** The look's sizes on this board, as the firmware takes them (ui_scale.h px, touch_min). */
export function vacuumMetrics(shape: Shape) {
  const { large, px } = uiScale(shape), touch = touchMin(shape), f = shape.fonts || {};
  const circle = shape.spacing?.circle ?? px(54);
  const fonts = { label: f.label ?? px(large ? 18 : 11), small: f.sublabel ?? px(large ? 16 : 11), mini: f.icon_mini ?? px(large ? 26 : 18),
    icon: Math.round(circle * 42 / 54), watchIcon: f.watch_icon ?? px(large ? 18 : 12) };
  return { large, px, touch, fonts, circle, gap: px(large ? 10 : 6), key: Math.max(touch, px(large ? 52 : 40)), row: touch,
    mm: (n: number) => Math.floor(((shape.dpi || (large ? 170 : 143)) * n + 12) / 25) };
}
type Metrics = ReturnType<typeof vacuumMetrics>;
const widest = (m: Metrics, names: string[]) => Math.max(0, ...names.map((n) => width(n, m.fonts.small)));

// ---- Rooms as icons: a disc with the room's icon over its name ----
const roomNeedH = (m: Metrics) => Math.max(lineOf(m.fonts.mini) + m.px(12) + m.px(3) + lineOf(m.fonts.small), m.touch);
type Grid = { cols: number; rows: number; w: number; h: number; shown: number };
/** Even rows, every place at least a name wide and a disc and a line high, no taller than 22 mm; a last "+N" for the rest. */
function roomGrid(m: Metrics, rooms: string[], r: Box): Grid | null {
  const g = m.px(6), count = rooms.length, needW = Math.max(widest(m, rooms) + m.px(8), m.touch);
  const needH = roomNeedH(m);
  const colsFit = Math.max(0, Math.trunc((r.w + g) / (needW + g))), rowsFit = Math.max(0, Math.trunc((r.h + g) / (needH + g)));
  if (!colsFit || !rowsFit || !count) return null;
  let best: Grid | null = null, score = 1e9;
  for (let rows = 1; rows <= rowsFit; rows++) {
    const cols = Math.ceil(count / rows);
    if (cols > colsFit || cols * (rows - 1) >= count) continue;
    const w = Math.trunc((r.w - (cols - 1) * g) / cols), h = Math.min(Math.trunc((r.h - (rows - 1) * g) / rows), m.mm(22));
    const a = w / h, off = a > 1.2 ? a / 1.2 : 1.2 / a;
    if (off < score) { score = off; best = { cols, rows, w, h, shown: count }; }
  }
  if (!best) {
    const cap = colsFit * rowsFit;
    if (cap < 2) return null;
    best = { cols: colsFit, rows: rowsFit, w: Math.trunc((r.w - (colsFit - 1) * g) / colsFit),
      h: Math.min(Math.trunc((r.h - (rowsFit - 1) * g) / rowsFit), m.mm(22)), shown: cap - 1 };
  }
  return best;
}
type Rooms = { rooms: Place[]; more: More; words: boolean; circle: number; big: boolean };
const NO_ROOMS: Rooms = { rooms: [], more: null, words: false, circle: 0, big: false };
function roomsIn(m: Metrics, rooms: string[], r: Box): Rooms {
  const grid = roomGrid(m, rooms, r), g = m.px(6);
  if (!grid) return NO_ROOMS;
  const used = grid.rows * grid.h + (grid.rows - 1) * g, y0 = r.y + Math.trunc((r.h - used) / 2);
  const at = (i: number): Box => ({ x: r.x + (i % grid.cols) * (grid.w + g), y: y0 + Math.floor(i / grid.cols) * (grid.h + g), w: grid.w, h: grid.h });
  const circle = Math.min(grid.w - m.px(8), grid.h - lineOf(m.fonts.small) - m.px(3), Math.trunc(m.circle * 5 / 4));
  return { rooms: Array.from({ length: grid.shown }, (_, i) => ({ ...at(i), index: i })), words: false, circle,
    big: circle >= lineOf(m.fonts.icon) + m.px(10),
    more: grid.shown < rooms.length ? { ...at(grid.shown), count: rooms.length - grid.shown } : null };
}

// ---- A list of words: the rooms beside or under a map, and the routines. Rows a finger high, side by side where the
// widest fits more than once; a last place says how many more ----
function wordsIn(m: Metrics, count: number, needW: number, r: Box, maxCols: number, maxRows: number) {
  const g = m.px(6), fit = Math.min(maxCols, Math.max(0, Math.trunc((r.w + g) / (Math.max(needW, m.touch) + g))));
  const rowsFit = Math.min(maxRows, Math.trunc(r.h / m.row)), cap = fit * rowsFit;
  if (cap < 1 || count < 1) return { shown: [] as Place[], more: null as More };
  // Where one place is all there is, it shows the first instead of a "+N" alone.
  const shown = count <= cap ? count : Math.max(1, cap - 1), places = Math.min(cap, count);
  // Even rows: six words in two rows stand three and three, never four and two.
  const rows = Math.ceil(places / fit), cols = Math.ceil(places / rows);
  const cw = Math.trunc((r.w - (cols - 1) * g) / cols), y0 = r.y + Math.trunc((r.h - rows * m.row) / 2);
  const at = (i: number): Box => ({ x: r.x + (i % cols) * (cw + g), y: y0 + Math.floor(i / cols) * m.row, w: cw, h: m.row });
  return { shown: Array.from({ length: shown }, (_, i) => ({ ...at(i), index: i })),
    more: shown < count && shown < cap ? { ...at(shown), count: count - shown } : null };
}
const roomWordW = (m: Metrics, rooms: string[]) => widest(m, rooms) + m.px(12);
const routineWordW = (m: Metrics, names: string[]) => widest(m, names) + width("M", m.fonts.mini) + m.px(20);

// ---- The map and the rooms on one ground: side by side on a ground lying down, else the map over the rooms ----
function mapRoomsIn(m: Metrics, input: VacuumInput, r: Box): { map: Box | null } & Rooms {
  const g = m.px(8), count = input.rooms.length, whole = input.map ? r : null;
  if (!count) return { map: whole, ...NO_ROOMS };
  const asWords = (ws: ReturnType<typeof wordsIn>): Rooms => ({ rooms: ws.shown, more: ws.more, words: true, circle: 0, big: false });
  if (r.w * 5 >= r.h * 8) {
    // The map no wider than one and a half times its height. It takes three fifths of the width where every room
    // still stands beside it as an icon; else two fifths, and the rooms beside it are words in two columns.
    const wide = Math.min(Math.trunc(r.w * 3 / 5), Math.trunc(r.h * 3 / 2));
    const beside: Box = { x: r.x + wide + g, y: r.y, w: r.w - wide - g, h: r.h };
    if ((roomGrid(m, input.rooms, beside)?.shown ?? 0) >= count)
      return { map: input.map ? { x: r.x, y: r.y, w: wide, h: r.h } : null, ...roomsIn(m, input.rooms, beside) };
    const mw = Math.min(Math.trunc(r.w * 2 / 5), Math.trunc(r.h * 3 / 2));
    const side: Box = { x: r.x + mw + g, y: r.y, w: r.w - mw - g, h: r.h }, map = input.map ? { x: r.x, y: r.y, w: mw, h: r.h } : null;
    return { map, ...asWords(wordsIn(m, count, roomWordW(m, input.rooms), side, 2, 99)) };
  }
  // Under the map: the rooms as icons where every one fits in at most two rows and the map keeps 16 mm of height,
  for (let rows = 1; rows <= 2; rows++) {
    const strip = rows * roomNeedH(m) + (rows - 1) * m.px(6), under: Box = { x: r.x, y: r.y + r.h - strip, w: r.w, h: strip };
    if (r.h - strip - g < m.mm(16) || (roomGrid(m, input.rooms, under)?.shown ?? 0) < count) continue;
    return { map: input.map ? { x: r.x, y: r.y, w: r.w, h: r.h - strip - g } : null, ...roomsIn(m, input.rooms, under) };
  }
  // else as words: at most two rows, four side by side.
  const need = roomWordW(m, input.rooms), gw = m.px(6);
  const cols = Math.min(4, Math.max(0, Math.trunc((r.w + gw) / (Math.max(need, m.touch) + gw))));
  if (!cols) return { map: whole, ...NO_ROOMS };
  const strip = Math.min(2, Math.ceil(count / cols)) * m.row;
  return { map: input.map ? { x: r.x, y: r.y, w: r.w, h: r.h - strip - g } : null,
    ...asWords(wordsIn(m, count, need, { x: r.x, y: r.y + r.h - strip, w: r.w, h: strip }, 4, 2)) };
}

/** Where every part of the tile stands in a content box of `width` x `height` glass pixels. */
export function vacuumLayout(shape: Shape, input: VacuumInput): VacuumLayout {
  width = input.measure ?? ((text, size) => textWidth(text, size));
  const m = vacuumMetrics(shape), { width: w, height: h, face, pad } = input;
  const fh = Math.max(m.circle, m.key, lineOf(m.fonts.label) + lineOf(m.fonts.small) + m.px(2));
  // The ground over the line, where the tile is tall enough for one; else the line alone, in the middle.
  const ground = h - fh - 2 * pad >= m.touch;
  const foot: Box = { x: 0, y: ground ? h - fh : Math.trunc((h - fh) / 2), w, h: fh };
  // The ground from the card's own edges (its padding at the sides and at the top) down to a padding over the line;
  // its content a padding inside it.
  const top = input.padTop ?? pad;
  const hero = ground ? { x: -pad, y: -top, w: w + 2 * pad, h: foot.y - pad + top } : null;
  const inner = ground ? { x: 0, y: pad - top, w, h: foot.y - 3 * pad + top } : null;
  let seam: VacuumLayout["seam"] = null;
  if (hero && input.progress !== null && input.progress >= 0 && (input.state === "cleaning" || input.state === "paused")) {
    const sh = Math.max(3, m.px(4));
    seam = { x: hero.x, y: hero.y + hero.h - sh, w: hero.w, h: sh, fill: Math.trunc(hero.w * Math.min(100, Math.max(0, input.progress)) / 100) };
  }
  // The keys at the right of the line, the first one last.
  const ky = foot.y + Math.trunc((fh - m.key) / 2);
  const first: Box = { x: w - m.key, y: ky, w: m.key, h: m.key };
  const second = input.second ? { x: w - 2 * m.key - m.gap, y: ky, w: m.key, h: m.key } : null;
  let left = second ? second.x : first.x;
  // What gives way on a narrow line: the word that opens the rooms, then the robot's icon with the battery.
  const nameLeast = Math.max(width("Vacuum", m.fonts.label, true), m.px(80)), tgap = m.px(m.large ? 12 : 8);
  const icon = left - m.gap - m.circle - tgap >= nameLeast, tx = icon ? m.circle + tgap : 0;
  const circle = icon ? { x: 0, y: foot.y + Math.trunc((fh - m.circle) / 2), w: m.circle, h: m.circle } : null;
  let pill: Box | null = null;
  if (icon && ground && input.pill) {
    const pw = width(input.pill, m.fonts.label, true) + 2 * Math.trunc(m.key * 42 / 100);
    // The word leaves the name and a state with its numbers their room: twice the least a name takes.
    if (left - m.gap - pw - m.gap - tx >= 2 * nameLeast) { pill = { x: left - m.gap - pw, y: ky, w: pw, h: m.key }; left = pill.x; }
  }
  const out: VacuumLayout = { foot, hero, seam, circle, text: { x: tx, y: foot.y, w: left - m.gap - tx, h: fh }, battery: icon && input.battery !== null,
    pill, second, first, inner, map: null, rooms: [], words: false, roomCircle: 0, bigIcons: false, more: null, routines: [], routinesMore: null,
    fonts: m.fonts };
  if (!inner) return out;
  const rooms = (r: { map?: Box | null } & Rooms) => Object.assign(out, { rooms: r.rooms, more: r.more, words: r.words, roomCircle: r.circle, bigIcons: r.big });
  if (face === "map") { if (input.map) out.map = inner; }
  else if (face === "rooms") rooms(roomsIn(m, input.rooms, inner));
  else if (face === "routines") {
    const ws = wordsIn(m, input.routines.length, routineWordW(m, input.routines), inner, 2, 99);
    out.routines = ws.shown; out.routinesMore = ws.more;
  } else if (face === "map_rooms") {
    const r = mapRoomsIn(m, input, inner);
    out.map = r.map; rooms(r);
  }
  return out;
}
