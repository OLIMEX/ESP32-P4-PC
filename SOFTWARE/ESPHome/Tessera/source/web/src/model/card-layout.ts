// A card's own parts on the glass (app 0.4.90): its corner, padding and the faces of its name, its line and its icon
// (packages/looks, boards.json), where runtime_tiles puts its head (head_row: the circle at the left, the name and the
// line beside it), which icon face its circle takes (center_icon), which face its name (name_font), and the control a
// card of one row draws at its right (layout_panel, panel_metrics). In glass pixels: the mockup multiplies them by the
// glass's scale (stores/canvas.ts --glass), so a card is drawn as the glass draws it on every board, not at sizes of
// the editor's own. tests/test_editor_parity.py holds these to the firmware.
//
// An icon in its circle (docs/ICONS.md, "An icon in its circle") is sized and placed by the box ESPHome built around
// its glyph, as center_icon measures it on the glass: icon-glyphs.json holds that box for every glyph of the fixed set
// at every board's icon face and keys' face and bits a pixel, asked of ESPHome itself (screen_manager/app/glyph_boxes.py,
// written by tools/generate_icons.py), and the add-on sends the same for a screen's own icons (knowGlyphs).
// icon-ink.json holds each glyph's outline, which is how the browser draws it; it gives the estimate for a face the
// boxes do not hold. tests/test_icon_glyphs.py holds the face and the place of every glyph on every board to ESPHome's
// glyphs and center_icon's rule.
import glyphs from "./icon-glyphs.json";
import ink from "./icon-ink.json";
import { textPx } from "./text-fit";
import { presetPanel, presetSizes } from "./light-presets";
import { cardContent, cardHeight, frameOf, labelWeight, lineOf, touchMin, uiScale, type Shape } from "./ui-scale";

/** The look's faces and a card's frame on this glass: the board's own sizes, or for a shape stored without them (a
 * preview screen of an older app) the look's, scaled to its density. */
export function cardLook(shape: Shape) {
  const { large, px } = uiScale(shape), fonts = shape.fonts || {}, frame = frameOf(shape);
  const face = (name: keyof NonNullable<Shape["fonts"]>, standard: number, compact: number) => fonts[name] ?? Math.max(8, px(large ? standard : compact));
  return { large, radius: frame.radius, pad: frame.tile_pad, circle: frame.circle, labelWeight: labelWeight(shape),
    label: face("label", 18, 11), sublabel: face("sublabel", 16, 11), sublabelBig: face("sublabel_big", 21, 14), headline: face("headline", 27, 18),
    watch: face("watch_value", 38, 22), setpoint: face("setpoint", 64, 40), icon: face("icon", 42, 28), iconMini: face("icon_mini", 26, 18),
    // The bits a pixel of its icon fonts (boards.json icon_bpp, FONT_ICON_BPP), which ESPHome builds a glyph's box by;
    // a shape stored without it has none, and its icons take the estimate (inkBox).
    iconBpp: shape.icon_bpp };
}
export type CardLook = ReturnType<typeof cardLook>;

// The boxes ESPHome built: per face ("<size>/<bits a pixel>") and glyph its width and height (glyph_boxes.py's form:
// two characters a glyph in the order of `codes`, each 48 more than its number).
export type GlyphTable = { esphome?: string; codes: string[]; faces: Record<string, string> };
const built = new Map<string, Map<string, { w: number; h: number }>>();
/** Boxes of a screen's own icons from the add-on (stores/screenIcons.ts), beside the fixed set's. */
export function knowGlyphs(table: GlyphTable) {
  for (const [face, text] of Object.entries(table.faces)) {
    const known = built.get(face) ?? new Map<string, { w: number; h: number }>();
    built.set(face, known);
    table.codes.forEach((code, i) => known.set(code.toUpperCase(), { w: text.charCodeAt(2 * i) - 48, h: text.charCodeAt(2 * i + 1) - 48 }));
  }
}
knowGlyphs(glyphs);

// The outlines of icons a screen took on top of the fixed set (stores/screenIcons.ts), which icon-ink.json does not hold.
const ownInk: Record<string, number[]> = {};
export function knowInk(code: string, bounds: number[]) { ownInk[code.toUpperCase()] = bounds; }
const outline = (code: string) => {
  const bounds = ownInk[code] || (ink as Record<string, number[] | number>)[code];
  return Array.isArray(bounds) ? bounds : null;
};

/** A glyph's ink at `size` pixels in a font of `bpp` bits a pixel: the box ESPHome built, where the tables hold it.
 * Elsewhere (a shape stored without its fonts or bits, an own icon the add-on has no boxes of) an estimate,
 * the box around the glyph's outline at that size, which FreeType's hinting, a font of 1 or 2 bits and ESPHome's crop
 * of the pixels it set can make a pixel or two larger or smaller than the glass has it (`built` false). */
export function inkBox(code: string, size: number, bpp?: number) {
  const key = code.toUpperCase(), box = bpp ? built.get(`${size}/${bpp}`)?.get(key) : undefined;
  if (box) return { ...box, built: true };
  const bounds = outline(key);
  if (!bounds) return null;
  const [x0, y0, x1, y1] = bounds, k = size / ink.upm;
  return { w: Math.ceil(x1 * k) - Math.floor(x0 * k), h: Math.ceil(y1 * k) - Math.floor(y0 * k), built: false };
}

const PLAY = "F040A";  // tile_controls::glyph::PLAY
const half = (n: number) => Math.trunc(n / 2);
/** An icon in a circle of `side` as center_icon puts it, starting from `face`: the face it takes, the card's icon font or
 * the keys' smaller one where the corners of its ink would reach past 78 % of the circle (a bulb steps down on an
 * E1001, a thermometer not), and how far the browser's glyph moves from the middle of the circle (`dx`, `dy`, glass
 * pixels) to stand where the glass draws it. center_icon moves the label LVGL centres in the circle by the middle of the
 * glyph's ink, so the ink's left edge stands at half the circle less half the box, whatever the glyph's offsets (a play
 * triangle a sixth of its width to the right): `ink`, in the circle's pixels. The browser centres the glyph's em box,
 * and the ink of its outline stands off that by the glyph's own design. A glyph without ink (words, an empty label)
 * keeps the plain middle. */
export function circleIcon(look: CardLook, code: string, side: number, face = look.icon) {
  const key = code.toUpperCase();
  let box = inkBox(key, face, look.iconBpp);
  if (!box?.w || !box.h) return { icon: face, dx: 0, dy: 0, ink: null };
  const limit = Math.floor((side * 78) / 100);
  if (side > 0 && face !== look.iconMini && box.w * box.w + box.h * box.h > limit * limit) {
    const small = inkBox(key, look.iconMini, look.iconBpp);
    if (small?.w && small.h) { face = look.iconMini; box = small; }
  }
  const placed = { x: half(side) - half(box.w) + (key === PLAY ? Math.trunc((box.w + 3) / 6) : 0), y: half(side) - half(box.h), w: box.w, h: box.h, built: box.built };
  const bounds = outline(key);
  if (!bounds) return { icon: face, dx: 0, dy: 0, ink: placed };
  // The browser's em box, centred in the circle with a line height of one em: its baseline the font's ascent down.
  const [x0, y0, x1, y1] = bounds, k = face / ink.upm;
  const inkX = (side - face) / 2 + ((x0 + x1) / 2) * k, inkY = (side - face) / 2 + (ink.ascent - (y0 + y1) / 2) * k;
  return { icon: face, dx: placed.x + box.w / 2 - inkX, dy: placed.y + box.h / 2 - inkY, ink: placed };
}

/** The padding above and below every card of this grid (bind_card): 4 where the grid's first cell, as the card was
 * bound with the page bar, is 80 pixels high or less, else the board's TILE_PAD. Left and right always TILE_PAD. */
export function cardPadY(shape: Shape, down: number) {
  return cardHeight(shape, down, 1, 0, true) <= 80 ? 4 : frameOf(shape).tile_pad;
}

/** Where a card stands on its page and the room inside it, in glass pixels: `columns` x `rows` of the page's `across` x
 * `down` cells from (`column`, `row`), with the page bar under the grid when the layout has one. */
// In a section (docs/PAGES.md "Sections"): `inner` what the card's height gains (less than nothing: the room the
// section's header and padding take from it), `margin` the panel's padding at the card's sides together.
export type CardPlace = { across: number; down: number; column: number; row: number; columns: number; rows: number; paged: boolean;
  inner?: number; margin?: number };
export function cardRoom(shape: Shape, p: CardPlace) {
  const padY = cardPadY(shape, p.down), pad = frameOf(shape).tile_pad;
  const height = cardHeight(shape, p.down, p.rows, p.row, p.paged) + (p.inner ?? 0);
  return { pad, padY, width: cardContent(shape, p.across, p.columns, p.column) - (p.margin ?? 0), height: Math.max(0, height - 2 - 2 * padY), outer: height };
}

export type TextBox = { x: number; y: number; width: number; size: number; line: number; weight: number; center?: boolean; right?: boolean };
export type Circle = { x: number; y: number; size: number } & ReturnType<typeof circleIcon>;
export type Head = { circle: Circle; title: TextBox; value: TextBox | null };

/** Whether a head's two lines give way to one (tile_widgets_lvgl.h head_shares_line): the two lines (`lines`: the name,
 * the look's gap and the state) centred on the `room` would end past the card's padding under it (`pad`). The second
 * line may hang into the padding; past it the card's foot cuts its letters. A card in a section one row high comes
 * here, where the section's title takes its room from that one row. */
export const headSharesLine = (room: number, pad: number, lines: number) => Math.max(0, Math.trunc((room - lines) / 2)) + lines > room + pad;

/** The head of a card of one row (runtime_tiles head_row, render): the icon circle at the left, centred on the card's
 * room; the name and its line as two lines beside it, centred together, or the name alone in the middle. `panel` is the
 * room a control at the right takes with its gap (layout_panel's panel_w), `code` the icon's glyph; `nameStep` false
 * for the head of a full card, whose name never takes the larger step. A card of one row gives `line`, its state's
 * words: in a room too low for the two lines (headSharesLine) they share one, the name at the left and the state at
 * the right in at most 55 % of the line, as runtime_tiles' one_line lays it out. A full card's head gives none. */
export function cardHead(shape: Shape, look: CardLook, room: { width: number; height: number; padY: number; outer?: number }, panel: number, code: string,
  withValue: boolean, wide = false, nameStep = true, line = ""): Head {
  const { large, px, compact } = uiScale(shape);
  // A card of one cell at least twice the look's cell high (a tall glass with few rows) stands its icon above its name
  // and its line, centred, as a full card does (runtime_tiles render).
  if (!wide && !panel && (room.outer ?? 0) >= 2 * px(large ? 108 : 52)) {
    const circle = Math.trunc((Math.min(room.width, (room.height * (large ? 45 : 40)) / 100))), gap = px(large ? 10 : 6), between = px(large ? 2 : 1);
    const titleLine = lineOf(look.label), valueLine = lineOf(look.sublabel);
    const top = Math.max(0, Math.trunc((room.height - (circle + gap + titleLine + between + valueLine)) / 2));
    return {
      circle: { x: Math.trunc((room.width - circle) / 2), y: top, size: circle, ...circleIcon(look, code, circle) },
      title: { x: 0, y: top + circle + gap, width: room.width, size: look.label, line: titleLine, weight: look.labelWeight, center: true },
      value: withValue ? { x: 0, y: top + circle + gap + titleLine + between, width: room.width, size: look.sublabel, line: valueLine, weight: 400, center: true } : null,
    };
  }
  const dpi = shape.dpi || (compact ? 143 : 170), mm = (n: number) => Math.floor((dpi * n + 12) / 25);
  // name_font: on the compact look a name with 30 mm of room takes the L step of the text set (WIDE_NAME_FONT).
  // A full card's head keeps the card's own name face (render_full sets title_font).
  const roomy = nameStep && !large && room.width - panel >= mm(30);
  const titleSize = roomy ? look.sublabelBig : look.label, titleLine = lineOf(titleSize), valueLine = lineOf(look.sublabel);
  const gap = px(large ? 6 : 1);
  // The circle may stand in the card's padding and its border's pixel (head_row counts LVGL's space, which is both).
  const circle = Math.max(1, Math.min(look.circle, room.height + 2 * room.padY + 2 - 2 * px(large ? 6 : 3)));
  const shared = withValue && line !== "" && headSharesLine(room.height, room.padY, titleLine + gap + valueLine);
  const titleY = Math.max(0, Math.trunc((room.height - (titleLine + (withValue && !shared ? gap + valueLine : 0))) / 2));
  const x = circle + px(large ? 10 : 12), width = Math.max(1, room.width - x - panel);
  const at = { x: 0, y: Math.trunc((room.height - circle) / 2), size: circle, ...circleIcon(look, code, circle) };
  if (shared) {
    // The state at the right of the name's line, their feet level; the name takes what is left less a gap.
    const valueW = Math.max(1, Math.min(Math.trunc(textPx(line, look.sublabel, 400)) + 2, Math.trunc((width * 55) / 100)));
    return {
      circle: at,
      title: { x, y: titleY, width: Math.max(1, width - valueW - px(large ? 6 : 3)), size: titleSize, line: titleLine, weight: roomy ? 400 : look.labelWeight },
      value: { x: x + width - valueW, y: titleY + titleLine - valueLine, width: valueW, size: look.sublabel, line: valueLine, weight: 400, right: true },
    };
  }
  return {
    circle: at,
    title: { x, y: titleY, width, size: titleSize, line: titleLine, weight: roomy ? 400 : look.labelWeight },
    value: withValue ? { x, y: titleY + titleLine + gap, width, size: look.sublabel, line: valueLine, weight: 400 } : null,
  };
}

/** A slider's corner (slider_handle): rounded by its height, not a pill, so its white handle sits inside the fill's end. */
export const sliderCorner = (height: number) => (height > 20 ? Math.trunc((height * 12) / 42) : height / 2);

/** The controls of a card of one row (panel_metrics): keys, the -/+ pill, a slider, a switch and a run key. */
export function panelMetrics(shape: Shape) {
  const { large, px } = uiScale(shape);
  return large
    ? { keyW: px(60), keyH: px(46), radius: px(14), gap: px(8), sliderH: px(44), toggleW: px(76), toggleH: px(40), runPad: px(22), textGap: px(8) }
    : { keyW: px(40), keyH: px(34), radius: px(9), gap: px(4), sliderH: px(30), toggleW: px(48), toggleH: px(26), runPad: px(14), textGap: px(6) };
}

export type PanelKind = "toggle" | "keys" | "setpoint" | "slider" | "volume" | "run" | "mode" | "presets";
/** A control at the right of a card of one row (layout_panel), in glass pixels: its width and height, a key's size and
 * the gap between keys, standing at the right of the card's room, centred on its height. `fill` is the room a control
 * that fills it takes (rest_content_width), `keys` how many keys a row draws, `run` the run key's word width. */
export function cardPanel(shape: Shape, kind: PanelKind, fill: number, room: { width: number; height: number }, keys = 3, run = 0) {
  const m = panelMetrics(shape);
  const keyW = Math.min(m.keyW, Math.max(touchMin(shape), Math.trunc((fill - 2 * m.gap) / 3)));
  let width = 0, height = m.keyH;
  // A light's presets (`keys` of them): a row of round keys where its slider would stand, as many as its room holds,
  // the ring's room round them (runtime_tiles layout_panel).
  let presets: ReturnType<typeof presetPanel> | null = null;
  if (kind === "presets") {
    presets = presetPanel(shape, keys, fill, Math.max(m.keyH, Math.min(room.height, presetSizes(shape).tileKey)));
    width = presets.width; height = presets.height;
  }
  if (kind === "toggle") { width = m.toggleW; height = m.toggleH; }
  else if (kind === "keys") width = keys ? keys * keyW + (keys - 1) * m.gap : 0;
  else if (kind === "setpoint") { width = fill; height = m.keyH + 2; }
  else if (kind === "slider") width = fill;
  else if (kind === "volume") width = Math.max(touchMin(shape), fill - m.gap - m.keyH) + m.gap + m.keyH;
  else if (kind === "run") width = Math.max(Math.trunc((m.keyW * 3) / 2), run + 2 * m.runPad);
  return { ...m, kind, keyW, width, height, presets, x: room.width - width, y: Math.max(0, Math.trunc((room.height - height) / 2)), taken: width ? width + m.textGap : 0,
    knob: m.toggleH - 8, slider: Math.max(touchMin(shape), fill - m.gap - m.keyH) };
}

/** The face of the number between a wide card's -/+ (stepper_keys): the largest of the look's number faces (watch_value,
 * the controls' sublabel_big, sublabel) whose line fits the pill and whose text with a digit to spare fits between
 * its keys, as the glass measures it, so a tap on + never makes it smaller. */
export function pillFace(shape: Shape, look: CardLook, width: number, height: number, text: string) {
  const { large, px } = uiScale(shape), inset = Math.max(2, px(large ? 4 : 3)), key = Math.max(1, height - 2 * inset);
  const room = width - 2 * (key + inset) - px(4), widest = `${text}8`;
  const faces = [{ size: look.watch, weight: 500 }, { size: look.sublabelBig, weight: 400 }, { size: look.sublabel, weight: 400 }];
  const face = faces.find((f) => lineOf(f.size) <= height && textPx(widest, f.size, f.weight) <= room) ?? faces[1];
  return { ...face, line: lineOf(face.size) };
}
