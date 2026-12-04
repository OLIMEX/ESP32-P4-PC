// A card on the mockup as its faces draw it (components/TileCard.vue and components/tile/): what the stores say of its
// tile (its name, what Home Assistant reports, its screen's grid, firmware and glass), the face the screen gives it
// (model/tile-face.ts) and the words it writes (model/tile-text.ts). One object per card, the same object for as long as
// the card stands, so a face reads only what it shows and is drawn again only when that changes. Its values are unwrapped
// on reading and handed over as they are (proxyRefs, not reactive): the tile a drag carries is the draft's own object.
import { computed, proxyRefs, reactive, watch } from "vue";
import { t } from "../i18n";
import { dimensions, displayName, isFull, isWide, keysOf, pageTarget, sizeOf } from "../model/layout";
import { pausedLive } from "../model/live-tiles";
import { clockSample } from "../model/clock";
import rules from "../model/page-rules.json";
import { energyPaints, tileActive, tilePalette } from "../model/tile-palette";
import { displayOf, sameFace, tileFace, type Face } from "../model/tile-face";
import { bigKeyLine, bigValue, bodyText, ownWords, favoriteLine, fillPercent, headLine, isGone, isOn, mediaSubtitle, pageLink, rangeChip, readingText,
  roundValue, runText, sameLive, sameWords, screenText, setpointText, stateText, subLine, tallValue, type Live, type ScreenWords } from "../model/tile-text";
import { glyph, clockText } from "../model/topbar";
import { resolveControls } from "../model/catalogue";
import { cardContent, cardHeight, lineOf, restContent, uiScale, watchCard, watchPadding, wideChip, widestSetpoint } from "../model/ui-scale";
import { cardHead, cardLook, cardPanel, cardRoom, circleIcon, panelMetrics, pillFace, sliderCorner, type Circle, type PanelKind } from "../model/card-layout";
import { dotted, textPx } from "../model/text-fit";
import { tallCard, type Rect, type TallText } from "../model/tall-layout";
import { clockText as trackTime, mediaLayout, mediaMetrics, mediaTop } from "../model/media-layout";
import { barKeys } from "../model/tall-controls";
import { levelShown, presetLit as presetLit_, presetSizes, presetsOf } from "../model/light-presets";
import { bits } from "../model/catalogue";
import theme from "virtual:esp-screens-theme";
import { useCanvasStore } from "../stores/canvas";
import { useDocumentStore } from "../stores/document";
import { useEntitiesStore } from "../stores/entities";
import { useInspectorStore } from "../stores/inspector";
import { useInventoryStore } from "../stores/inventory";
import { usePluginsStore } from "../stores/plugins";
import { useRegionStore } from "../stores/region";
import { useScreenStore } from "../stores/screen";
import { useUiStore } from "../stores/ui";
import { useSectionGrid } from "./useSectionGrid";
import type { FavoritePlay, Tile } from "../types";

// `grid`: another screen's grid, for a card of that screen's home page on the overview (app 0.4.0); the editor's own
// screen otherwise. `round`: a key of a bedside clock (app 0.4.12), the same card in its round form. `keys`: a clock's
// keys where the card is drawn outside the editor's own layout (the overview).
export type TileCardProps = { tile: Tile; /** The slot the card is drawn at (-1 for a key). */ at: number; placeholder?: boolean; preview?: boolean; grid?: { columns: number; rows: number; slots: number };
  round?: boolean; keys?: Tile[] };

// What a favourite plays, by its kind, where the tile has no icon of its own.
const FAVORITE_ICONS: Record<string, string> = { album: "F0025", playlist: "F0CB8", artist: "F0803", track: "F0387", podcast: "F0994", episode: "F0994", channel: "F0439" };

export function useTileCard(props: TileCardProps) {
  const ui = useUiStore(), region = useRegionStore(), entities = useEntitiesStore(), plugins = usePluginsStore(), scr = useScreenStore();
  const inv = useInventoryStore(), canvas = useCanvasStore(), doc = useDocumentStore(), insp = useInspectorStore();
  const { grid: editorGrid } = doc.editorLayout;
  // The rows of the page this card stands on, with its sections' bands (DevicePage, useSectionGrid).
  const sections = useSectionGrid();

  const grid = computed(() => props.grid ?? editorGrid);
  // A card of another screen, on the overview: drawn only, never picked up, focused or opened.
  const foreign = computed(() => Boolean(props.grid));
  const domain = computed(() => props.tile.entity.split(".")[0]);
  const shape = computed(() => dimensions(sizeOf(props.tile), grid.value));
  const goesTo = computed(() => pageTarget(props.tile.entity));
  // How the screens write, in their language and number format (model/tile-text.ts).
  // Kept while they are the same, so a new inventory that changes none of them writes nothing again.
  const words = computed<ScreenWords>((before) => {
    const next = { locale: region.screenLanguage, marks: region.numberMarks, percentSpace: Boolean(inv.inventory.language?.percent_space) };
    return before && sameWords(before, next) ? before : next;
  });

  // ---- What Home Assistant reports, and the face the screen gives it ----
  // The same value for as long as Home Assistant reports the same: a new inventory hands over what it knew of an entity as
  // a new object, which would draw the card again for nothing.
  const current = computed<Live | null>((before) => {
    const next = domain.value === "screen" ? null : entities.liveOf(props.tile.entity);
    return before && next && sameLive(before, next) ? before : next;
  });
  // An automation set to run on a tap looks like a script's button (firmware 0.7.0+, Tile::runs): coloured while it runs.
  const runs = computed(() => domain.value === "automation" && props.tile.options?.tap === "run");
  const gone = computed(() => isGone(current.value));
  // A favourite (app 0.4.42) is named after what it plays until it has a name of its own.
  const display = computed(() => displayOf(props.tile.entity, props.tile.options));
  const favoritePlay = computed(() => display.value === "favorite" && domain.value === "media_player" ? (props.tile.options?.play as FavoritePlay | undefined) : undefined);
  // A plugin's tile (design): the editor cannot draw what the plugin draws on the glass, so it shows a placeholder with the
  // tile's icon, its name, one line of what it shows, and the plugin it comes from. With data, it looks like the glass:
  // the add-on fills in the manifest's preview, and the mockup counts down on the editor's clock as the screen does.
  const pluginTile = computed(() => plugins.pluginTileOf(props.tile.entity));
  const pluginRows = computed(() => (pluginTile.value && !props.placeholder ? plugins.previewFor(props.tile.entity, props.tile.options?.plugin, props.tile.options?.plugin_entity) : null));
  const pluginRow = computed(() => (pluginRows.value || []).find((row) => row.at === undefined || row.at + 30 >= ui.now / 1000) || null);
  // A Big number card as the glass lays it out in this card's room on this grid (ui-scale watchCard, app 0.4.74): the
  // icon and the name above the number in the largest face that fits, or in a low cell the name small in the corner and
  // the number under it. A card of another screen (the overview) keeps the old drawing.
  const unit = computed(() => (ownWords(domain.value, current.value) ? undefined : current.value?.a?.unit_of_measurement as string | undefined));
  const value = computed(() => bigValue(domain.value, current.value, words.value));
  const watchFace = computed(() => {
    if (display.value !== "watch" || isFull(props.tile) || foreign.value || props.round || goesTo.value || props.at < 0) return null;
    const s = doc.screenShape, g = grid.value, cell = props.at % g.slots, pad = watchPadding(s, g.rows);
    const width = cardContent(s, g.columns, shape.value.columns, cell % g.columns);
    const height = cardHeight(s, g.rows, shape.value.rows, Math.floor(cell / g.columns), canvas.pageBarShown) - 2 * (pad + 1);
    return { pad, ...watchCard(s, width, height, value.value, unit.value && !gone.value ? unit.value : "", pad) };
  });
  // The screen draws a thermostat's range on its -/+ (firmware 0.19.0+); an older one gets such a thermostat without them.
  const rangeReady = computed(() => scr.currentScreen?.climate_range !== false);
  // The control set the add-on sends for it, and whether the screen draws big keys, the wide flip clock and a bedside
  // clock's AM or PM (firmware 0.17.0+): worked out again only when the tile or the screen changes.
  const chosenControls = computed(() => resolveControls(props.tile));
  const bigKeys = computed(() => scr.supports(0, 17, 0));
  // The same face for as long as it draws the same: a report that changes the card's words leaves its face alone.
  const face = computed<Face>((before) => {
    const next = faceOf();
    return before && sameFace(before, next) ? before : next;
  });
  const faceOf = () => tileFace({
    entity: props.tile.entity, options: props.tile.options, shape: shape.value, full: isFull(props.tile), wide: isWide(props.tile),
    live: current.value, chosen: chosenControls.value, rangeReady: rangeReady.value, bigKeys: bigKeys.value, vacuumTile: scr.currentScreen?.vacuum_tile !== false, todoLists: scr.currentScreen?.todo_lists !== false,
    lightPresets: scr.currentScreen ? scr.currentScreen.light_presets === true : undefined,
    favorite: Boolean(favoritePlay.value), plugin: Boolean(pluginTile.value), pluginRow: Boolean(pluginRow.value), watch: Boolean(watchFace.value),
  });

  // ---- What it writes ----
  const name = computed(() => props.tile.name || favoritePlay.value?.title || (domain.value === "screen" && region.screenBuiltinName(props.tile.entity)) || entities.entityName(props.tile.entity));
  const note = computed(() => (face.value.display !== "standard" ? displayName(face.value.display) : ""));
  const status = computed(() => stateText(props.tile.entity, current.value, { runs: runs.value, note: note.value,
    controlled: Boolean(face.value.controls && face.value.controls !== "none" && (face.value.wide || face.value.tall) && !face.value.full),
    sub: typeof props.tile.options?.sub === "string" ? props.tile.options.sub : undefined, stepper: ["setpoint", "setpoint_mode"].includes(face.value.controls || "") }, words.value));
  const line = computed(() => subLine(String(props.tile.options?.sub ?? "auto"), current.value, status.value));
  const fill = computed(() => fillPercent(domain.value, current.value));
  const lit = computed(() => isOn(domain.value, current.value, runs.value));
  // The value the body shows large; the same words are not repeated under the name (a second line of your own stays).
  const body = computed(() => {
    const f = face.value;
    return bodyText(domain.value, current.value, f.tall && !f.tallAction && !f.tallStack && !f.coverExtended, status.value, fill.value);
  });
  const chip = computed(() => rangeChip(domain.value, current.value, rangeReady.value, words.value));
  // What a thermostat measures, in its own unit: degrees, or a humidifier's humidity (tile_controls::reading_text).
  const measured = computed(() => current.value?.a?.[domain.value === "humidifier" ? "current_humidity" : "current_temperature"]);
  // A name and a second line too wide for their room roll by, as on the glass (Tile::name_scroll, sub_scroll): the whole
  // words go to MarqueeText, which moves them only when they do not fit. Off, they end in dots as the glass cuts them.
  const rollName = computed(() => props.tile.options?.name_scroll !== "off");
  const rollLine = computed(() => props.tile.options?.sub_scroll !== "off");
  const texts = proxyRefs({
    name, note, status, line, value, unit,
    headLine: computed(() => headLine(body.value, line.value)),
    bigKeyLine: computed(() => bigKeyLine(domain.value, current.value, line.value, fill.value, words.value)),
    roundValue: computed(() => roundValue(domain.value, current.value, words.value)),
    setpoint: computed(() => setpointText(domain.value, current.value, chip.value, words.value)),
    reading: computed(() => (measured.value != null ? readingText(domain.value, measured.value, words.value) : "")),
    now: computed(() => (measured.value != null ? screenText(words.value, "screen.climate.now", { value: readingText(domain.value, measured.value, words.value) }) : "")),
    runText: computed(() => runText(domain.value, words.value)),
    pageLink: computed(() => pageLink(goesTo.value, words.value)),
    mediaSubtitle: computed(() => mediaSubtitle(current.value)),
    favoriteLine: computed(() => favoriteLine(favoritePlay.value?.class, props.tile.options?.speaker as string | undefined, words.value)),
    pluginValue: computed(() => {
      const row = pluginRow.value;
      if (!row) return "";
      if (row.at === undefined) return row.value || "";
      const left = row.at - ui.now / 1000;
      if (left < 60) return t("editor.plugin_tile.now");
      if (left >= 3600) return clockText(region.clock24, new Date(row.at * 1000));
      return t("editor.plugin_tile.minutes", { n: Math.floor(left / 60) });
    }),
  });

  // ---- How it looks ----
  // Its colour of the add-on's choices (none is a card without one).
  const background = computed(() => inv.inventory.backgrounds?.[props.tile.options?.background || ""]?.color);
  const palette = computed(() => tilePalette(props.tile.entity, current.value, runs.value));
  const on = computed(() => tileActive(props.tile.entity, current.value, runs.value));
  const icon = computed(() => entities.tileIconCp(props.tile));
  const controlGlyphs = computed(() => inv.inventory.icons?.controls || {});
  /** A control's glyph by its name, from the add-on's control glyphs. */
  const key = (glyphName: string) => (controlGlyphs.value[glyphName] ? glyph(controlGlyphs.value[glyphName]) : "");
  const glassScale = computed(() => Number(canvas.deviceStyle["--glass"]) || 1);
  // A wide card's chip as the glass works it out (ui-scale wideChip): its face and whether its icon fits.
  const wideFit = computed(() => chip.value && face.value.wide
    ? wideChip(doc.screenShape, doc.documentGrid?.columns ?? doc.screenShape.columns, shape.value.columns, widestSetpoint(current.value?.a || {})) : null);
  const sliderStyle = computed(() => ({ background: `linear-gradient(to right, ${palette.value.accent} ${fill.value}%, ${palette.value.track} ${fill.value}%)` }));
  const glassPx = (n: number) => `${(n * glassScale.value).toFixed(2)}px`;
  // An icon's circle (model/card-layout.ts circleIcon): the circle centres the glyph, and padding on one side moves it by
  // (dx, dy), to where the glass draws its ink.
  const circleStyle = (c: Circle) => ({ left: glassPx(c.x), top: glassPx(c.y), width: glassPx(c.size), height: glassPx(c.size), fontSize: glassPx(c.icon),
    [c.dx < 0 ? "paddingRight" : "paddingLeft"]: glassPx(2 * Math.abs(c.dx)), [c.dy < 0 ? "paddingBottom" : "paddingTop"]: glassPx(2 * Math.abs(c.dy)) });
  const watchStyle = computed(() => {
    const w = watchFace.value;
    if (!w) return null;
    const text = (box: { x: number; y: number; width: number; size: number; line: number }) =>
      ({ left: glassPx(box.x), top: glassPx(box.y), width: glassPx(box.width), fontSize: glassPx(box.size), lineHeight: glassPx(box.line) });
    const unitStyle = w.unit && { fontSize: glassPx(w.unit.size), lineHeight: glassPx(w.unit.line) };
    // Under a head the number stands at the left and its unit at the right edge, as wide as its own letters. Alone, the
    // two are one row in the middle of the card, their bottoms in line, so the browser's letters cannot push either out.
    return { pad: { paddingBlock: glassPx(w.pad) },
      circle: { left: glassPx(w.circle.x), top: glassPx(w.circle.y), width: glassPx(w.circle.size), height: glassPx(w.circle.size), fontSize: glassPx(w.circle.icon) },
      title: text(w.title), value: w.stacked ? text(w.value) : { fontSize: glassPx(w.value.size), lineHeight: glassPx(w.value.line) },
      row: { top: glassPx(w.value.y), height: glassPx(w.value.line), gap: glassPx(w.unitGap) },
      unit: unitStyle && (w.stacked ? { ...unitStyle, right: "0", top: glassPx(w.unit!.y) } : unitStyle) };
  });
  // ---- The card as the glass lays it out (model/card-layout.ts, app 0.4.90) ----
  // Its corner, padding and faces on this board, and its room in the cell it stands in; a card of another screen (the
  // overview) or a key keeps the editor's own drawing.
  const look = computed(() => cardLook(doc.screenShape));
  const room = computed(() => {
    if (foreign.value || props.round || props.at < 0) return null;
    const g = grid.value, cell = props.at % g.slots, column = cell % g.columns, row = Math.floor(cell / g.columns);
    // A page with sections gives its tile rows less room, and a card at a block's side its padding (model/sections.ts).
    const m = sections?.value.margins(column, row, shape.value.columns, shape.value.rows);
    return cardRoom(doc.screenShape, { across: g.columns, down: g.rows, column, row,
      columns: shape.value.columns, rows: shape.value.rows, paged: canvas.pageBarShown,
      inner: m ? -(m.top + m.bottom) : 0, margin: m ? m.left + m.right : 0 });
  });
  // The control a wide card draws at its right (runtime_tiles layout_panel), by the kind of its parts.
  const panelKind = computed<PanelKind | null>(() => {
    const f = face.value, c = f.controls;
    if (!f.wide || !c || f.coverRow) return null;
    if (c === "toggle") return "toggle";
    if (f.modeBar) return "mode";
    if (c === "setpoint" || (c === "stepper" && !domain.value.endsWith("select"))) return "setpoint";
    if (c === "volume") return "volume";
    if (c === "run") return "run";
    if (c === "presets") return "presets";
    if (c === "stepper" || f.panelKeys.length) return "keys";
    return "slider";
  });
  const panel = computed(() => {
    const r = room.value, kind = panelKind.value;
    if (!r || !kind || kind === "mode") return null;
    const g = grid.value, s = doc.screenShape, cell = props.at % g.slots;
    const keys = kind === "keys" ? (face.value.controls === "stepper" ? 2 : face.value.panelKeys.length) : kind === "presets" ? presets.value.length : 3;
    const run = kind === "run" ? Math.round(texts.runText.length * look.value.label * 0.6) : 0;
    return cardPanel(s, kind, restContent(s, g.columns, shape.value.columns, cell % g.columns), r, keys, run);
  });
  // A card of one row with a plain head (runtime_tiles head_row): the circle at the left, the name and its line beside
  // it; not a Big number, a graph, a picture, a small slider, a cover laid out by its room or a page's link.
  const head = computed(() => {
    const r = room.value, f = face.value;
    if (!r || !["standard", "wide"].includes(f.kind) || shape.value.rows !== 1 || !(f.display === "standard" || (f.display === "cover" && domain.value === "media_player")) || f.coverRow || f.modeBar
      || goesTo.value || props.tile.options?.inline === "slider") return null;
    return cardHead(doc.screenShape, look.value, r, panel.value?.taken ?? 0, icon.value, Boolean(texts.line), f.wide, true, texts.line);
  });
  // A card more than a row high as the glass lays it out (runtime_tiles render_tall, model/tall-layout.ts): its heading,
  // the body's words in the face that fits, its controls in their row, or one centred stack; a blind's slats keep the
  // cover's own drawing (CoverTilePreview), a picture its own card.
  const tall = computed(() => {
    const r = room.value, f = face.value, a = current.value?.a || {}, state = current.value?.state || "";
    if (!r || !(f.kind === "tall" || f.kind === "big-key") || f.coverExtended) return null;
    const controls = f.tallControls, volume = controls === "volume_playback" && Boolean(Number(a.supported_features || 0) & 4);
    const track = ["playing", "paused", "buffering"].includes(state) && !gone.value ? String(a.media_title || "") : "";
    return tallCard(doc.screenShape, look.value, r.width, r.height, {
      domain: domain.value, name: texts.name, line: texts.line, code: icon.value, controls, panel: Boolean(controls) && !gone.value,
      keys: f.tallKeys.length, modes: f.thermostat ? barKeys(a, state, 6, domain.value).length : 0, bigKey: f.bigKey, action: f.tallAction, full: f.full, volume,
      title: track, artist: mediaSubtitle(current.value), reading: texts.reading, now: texts.now,
      value: domain.value === "screen" || gone.value ? "" : tallValue(domain.value, current.value, texts.status, words.value), setpoint: texts.setpoint, widest: chip.value ? widestSetpoint(a) : undefined,
      runWidth: Math.ceil(textPx(texts.runText, look.value.sublabelBig, 400)),
      presets: presets.value.length, presetCell: f.presetCell,
    });
  });
  const tallStyle = computed(() => {
    const r = room.value, g = tall.value;
    if (!r || !g) return null;
    const box = (b: Rect) => ({ left: glassPx(b.x), top: glassPx(b.y), width: glassPx(b.w), height: glassPx(b.h) });
    const text = (t: TallText, roll = false) => ({ style: { left: glassPx(t.x), top: glassPx(t.y), width: glassPx(t.w), fontSize: glassPx(t.size), lineHeight: glassPx(t.line),
      fontWeight: String(t.weight), textAlign: t.align }, text: t.marquee || roll ? t.text : dotted(t.text, t.size, t.weight, t.w), muted: Boolean(t.muted),
      marquee: Boolean(t.marquee) });
    const c = g.climate, p = g.panel;
    const role = (name: string) => `#${theme.roles[name].light.toString(16).padStart(6, "0")}`;
    return {
      box: { left: glassPx(r.pad), top: glassPx(r.padY), width: glassPx(r.width), height: glassPx(r.height),
        "--track": role("TRACK"), "--stepper-key": role("STEPPER_KEY"), "--muted": role("MUTED"), "--camera-track": role("CAMERA_TRACK") },
      circle: g.circle && circleStyle(g.circle),
      title: g.title && text(g.title, rollName.value), value: g.value && text(g.value, rollLine.value), body: g.body.map((b) => text(b)),
      panel: p && { kind: p.kind, box: { ...box(p), "--key-w": glassPx(p.keyW), "--key-h": glassPx(p.keyH), "--key-gap": glassPx(p.gap), "--icon-mini": glassPx(look.value.iconMini),
          "--key-r": glassPx(panelMetrics(doc.screenShape).radius), "--slider-r": glassPx(sliderCorner(p.keyH)),
          "--tog-w": glassPx(p.w), "--tog-h": glassPx(p.h), "--knob": glassPx(p.knob) },
        slider: p.slider && box(p.slider), keys: p.keys && box(p.keys), standing: p.standing && box(p.standing),
        dots: p.dots ? presetDots(p.dots) : null },
      climate: c && { form: c.form, minus: box(c.minus), plus: box(c.plus), stepper: c.form === "row" ? box(c.stepper) : null,
        number: { ...box(c.number), fontSize: glassPx(c.faceSize), lineHeight: glassPx(c.number.h), fontWeight: String(c.faceWeight),
          "--chip-icon": glassPx(look.value.iconMini), "--chip-gap": glassPx(Math.trunc(uiScale(doc.screenShape).px(6) / 2)) },
        now: c.now ? { ...box(c.captionBox), fontSize: glassPx(look.value.sublabel), lineHeight: glassPx(c.captionBox.h) } : null, nowText: c.now,
        bar: c.room ? { box: box(c.bar), fit: { room: c.room, width: c.bar.w } } : null, iconSize: glassPx(look.value.iconMini) },
    };
  });
  // A card over the whole page as the glass lays it out (runtime_tiles render_full): without a control one big button,
  // the icon in a large circle with the name in the headline under it; a player the head with the media card under it.
  const full = computed(() => {
    const r = room.value, f = face.value;
    if (!r || f.kind !== "full" || f.display !== "standard" || props.tile.options?.inline === "slider") return null;
    const s = doc.screenShape, { large, px } = uiScale(s), lk = look.value, a = current.value?.a || {};
    const media = domain.value === "media_player" && !gone.value;
    if (media) {
      const cellH = px(large ? 108 : 52) - 2 * r.padY, headH0 = Math.max(1, Math.min(cellH, Math.trunc((r.height * 30) / 100)));
      const head = cardHead(s, lk, { width: r.width, height: headH0, padY: r.padY }, 0, icon.value, Boolean(texts.line), true, false);
      const headH = Math.max(headH0, head.circle.y + head.circle.size, head.value ? head.value.y + head.value.line : 0);
      const duration = Number(a.media_duration) || 0, m = mediaMetrics(s, lk, scr.pictures, duration ? Math.ceil(textPx(trackTime(duration), lk.sublabel, 400)) + px(2) : 0);
      const { top, below } = mediaTop(s, headH);
      return { kind: "media" as const, head, top, layout: mediaLayout(m, r.width, Math.max(40, r.height - top - below)) };
    }
    if (f.controls) return null;
    const circle = px(large ? 128 : 64), gap = px(large ? 12 : 6), nameH = lineOf(lk.headline), valueH = lineOf(lk.sublabel);
    const top = Math.max(0, Math.trunc((r.height - (circle + gap + nameH + 2 + valueH)) / 2));
    // A chosen icon in the card's icon face, a domain's own in the big face of a full card (its box an estimate: the
    // table holds the faces of a card's circle and keys).
    const chosen = props.tile.options?.icon && props.tile.options.icon !== "auto";
    return { kind: "stack" as const, circle: { x: Math.max(0, Math.trunc((r.width - circle) / 2)), y: top, size: circle,
      ...circleIcon(lk, icon.value, circle, chosen ? lk.icon : Math.max(8, px(large ? 64 : 40))) }, nameY: top + circle + gap, nameH, valueY: top + circle + gap + nameH + 2, valueH };
  });
  const fullStyle = computed(() => {
    const r = room.value, f = full.value;
    if (!r || !f) return null;
    const box = (b: Rect, dy = 0) => ({ left: glassPx(b.x), top: glassPx(b.y + dy), width: glassPx(b.w), height: glassPx(b.h) });
    const hex = (color: number) => `#${color.toString(16).padStart(6, "0")}`, role = (name: string) => hex(theme.roles[name].light);
    const lk = look.value, frame = { left: glassPx(r.pad), top: glassPx(r.padY), width: glassPx(r.width), height: glassPx(r.height),
      "--track": role("TRACK"), "--key": role("KEY"), "--muted": role("MUTED"), "--subtle": role("SUBTLE"), "--media-accent": role("ACCENT"), "--media-blue": hex(theme.ha.LIGHT_BLUE) };
    if (f.kind === "stack") return { kind: f.kind, box: frame,
      circle: circleStyle(f.circle),
      title: { left: "0", width: "100%", top: glassPx(f.nameY), fontSize: glassPx(lk.headline), lineHeight: glassPx(f.nameH), fontWeight: "500", textAlign: "center" as const },
      name: rollName.value ? texts.name : dotted(texts.name, lk.headline, 500, r.width), line: texts.line,
      value: { left: "0", width: "100%", top: glassPx(f.valueY), fontSize: glassPx(lk.sublabel), lineHeight: glassPx(f.valueH), textAlign: "center" as const } };
    const h = f.head, l = f.layout, a = current.value?.a || {}, state = current.value?.state || "";
    const track = ["playing", "paused", "buffering"].includes(state);
    const text = (b: Rect, size: number, weight: number) => ({ ...box(b, f.top), fontSize: glassPx(size), lineHeight: glassPx(b.h), fontWeight: String(weight) });
    const duration = Number(a.media_duration) || 0, position = Math.min(duration, Number(a.media_position) || 0), features = Number(a.supported_features || 0);
    return { kind: f.kind, box: frame,
      circle: circleStyle(h.circle),
      title: { left: glassPx(h.title.x), top: glassPx(h.title.y), width: glassPx(h.title.width), fontSize: glassPx(h.title.size), lineHeight: glassPx(h.title.line), fontWeight: String(h.title.weight) },
      name: rollName.value ? texts.name : dotted(texts.name, h.title.size, h.title.weight, h.title.width),
      line: !h.value ? "" : rollLine.value ? texts.line : dotted(texts.line, h.value.size, 400, h.value.width),
      value: h.value && { left: glassPx(h.value.x), top: glassPx(h.value.y), width: glassPx(h.value.width), fontSize: glassPx(h.value.size), lineHeight: glassPx(h.value.line) },
      cover: coverArt.value, art: l.art.w ? { ...box(l.art, f.top), borderRadius: glassPx(l.artRadius), fontSize: glassPx(Math.min(l.art.h, uiScale(doc.screenShape).px(uiScale(doc.screenShape).large ? 64 : 40))) } : null,
      track: { style: text(l.title, look.value.headline, 500), text: track && a.media_title ? String(a.media_title) : "" },
      artist: l.artist && track ? { style: text(l.artistLine, look.value.sublabelBig, 400), text: dotted(mediaSubtitle(current.value), look.value.sublabelBig, 400, l.artistLine.w) } : null,
      bar: box(l.bar, f.top), fill: duration ? `${(position / duration) * 100}%` : "0%",
      elapsed: l.times ? { style: text(l.elapsed, look.value.sublabel, 400), text: trackTime(position) } : null,
      total: l.times ? { style: { ...text(l.total, look.value.sublabel, 400), textAlign: "right" as const }, text: trackTime(duration) } : null,
      prev: { ...box(l.prev, f.top), fontSize: glassPx(look.value.iconMini) }, play: { ...box(l.play, f.top), fontSize: glassPx(look.value.icon) },
      next: { ...box(l.next, f.top), fontSize: glassPx(look.value.iconMini) },
      volume: a.volume_level != null ? { minus: { ...box(l.minus, f.top), fontSize: glassPx(look.value.iconMini) }, plus: { ...box(l.plus, f.top), fontSize: glassPx(look.value.iconMini) },
        slider: { ...box(l.volume, f.top), "--fill": `${Math.round(Number(a.volume_level) * 100)}%`, "--knob": glassPx(l.volume.h + 2 * uiScale(doc.screenShape).px(uiScale(doc.screenShape).large ? 4 : 3)) } } : null,
      playing: state === "playing", prevOff: !(features & bits("media_player", "PREVIOUS_TRACK")), nextOff: !(features & bits("media_player", "NEXT_TRACK")) };
  });
  // The number between a wide card's -/+ in the face the glass picks for it (stepper_keys); a range's chip picks its own.
  const pill = computed(() => {
    const p = panel.value;
    if (!p || p.kind !== "setpoint" || chip.value) return null;
    const f = pillFace(doc.screenShape, look.value, p.width, p.height, texts.setpoint);
    return { fontSize: glassPx(f.size), fontWeight: String(f.weight), lineHeight: glassPx(f.line) };
  });
  const glassStyle = computed(() => {
    const r = room.value, h = head.value, p = panel.value;
    const frame = { borderRadius: glassPx(look.value.radius), ...(r ? { padding: `${glassPx(r.padY)} ${glassPx(r.pad)}` } : {}) };
    if (!r || !h) return { frame, head: null, panel: null, name: texts.name, line: texts.line };
    const text = (box: NonNullable<typeof h.value>) => ({ left: glassPx(box.x), top: glassPx(box.y), width: glassPx(box.width), fontSize: glassPx(box.size),
      lineHeight: glassPx(box.line), fontWeight: String(box.weight), ...(box.center ? { textAlign: "center" as const } : {}),
      ...(box.right ? { textAlign: "right" as const } : {}) });
    return { frame,
      head: { box: { left: glassPx(r.pad), top: glassPx(r.padY), width: glassPx(r.width), height: glassPx(r.height) },
        circle: circleStyle(h.circle),
        title: text(h.title), value: h.value ? text(h.value) : null },
      panel: p && { left: glassPx(r.pad + p.x), top: glassPx(r.padY + p.y), width: glassPx(p.width), height: glassPx(p.height), "--key-w": glassPx(p.keyW), "--key-h": glassPx(p.keyH),
        "--key-r": glassPx(p.radius), "--key-gap": glassPx(p.gap), "--tog-w": glassPx(p.toggleW), "--tog-h": glassPx(p.toggleH), "--knob": glassPx(p.knob),
        "--slider-h": glassPx(p.sliderH), "--slider-w": glassPx(p.slider), "--icon-mini": glassPx(look.value.iconMini), "--slider-r": glassPx(sliderCorner(p.sliderH)) },
      dots: p?.presets ? presetDots(p.presets.keys) : null,
      name: rollName.value ? texts.name : dotted(texts.name, h.title.size, h.title.weight, h.title.width),
      line: !h.value ? "" : rollLine.value ? texts.line : dotted(texts.line, h.value.size, h.value.weight, h.value.width) };
  });
  // ---- A light's presets (module light_presets): round keys in their colours, the ring round the one it shows ----
  const presets = computed(() => (domain.value === "light" ? presetsOf(props.tile.options) : []));
  const presetLit = computed(() => presetLit_(presets.value, current.value, entities.liveOf));
  /** The keys at their places in glass pixels (model/light-presets.ts), each with its look. */
  function presetDots(places: { x: number; y: number; size: number }[]) {
    const z = presetSizes(doc.screenShape), levels = props.tile.options?.preset_levels === true;
    return places.map((place, i) => ({ key: i, preset: presets.value[i], lit: i === presetLit.value, level: levelShown(presets.value[i], levels),
      style: { left: glassPx(place.x), top: glassPx(place.y), width: glassPx(place.size), height: glassPx(place.size),
        fontSize: glassPx(look.value.sublabel), "--ring-pad": glassPx(z.ringPad), "--ring-w": glassPx(z.ringWidth) } }));
  }
  // The clock faces at the editor's one clock, as the screen draws them (model/clock.ts).
  const clock = computed(() => clockSample(ui.now, region.clock24, region.screenLanguage));

  // ---- Pictures: the add-on prepares them; source URLs and Home Assistant's credentials stay with it ----
  const loaded = reactive({ artwork: false, camera: false, favorite: false });
  // A player's album cover over the whole card, dimmed, on every size: one row too since the picture system (taller
  // cards since firmware 0.3.1), as runtime_tiles::card_art.
  const artwork = computed(() => scr.pictures && !face.value.full && face.value.display === "cover" && domain.value === "media_player" && current.value?.a?.artwork_mark
    ? `api/media-art?entity=${encodeURIComponent(props.tile.entity)}&v=${encodeURIComponent(String(current.value.a.artwork_mark))}` : "");
  // A live camera fills its card on every size (app 0.3.13; 1x2 and 2x2 since 0.3.8): the add-on's picture, cut the way
  // the tile asks, with the name at the bottom or nothing on it. Until the picture is here, the head as on the screen.
  const cameraPicture = computed(() => face.value.kind === "camera" ? `api/camera-preview?entity=${encodeURIComponent(props.tile.entity)}` : "");
  // A live camera beyond the screen's live tiles at once (its caps.live_tiles, docs/PLATFORM_PLAN.md 4.1): on the screen
  // it shows a picture every 15 seconds instead of streaming, and the card says so.
  const livePaused = computed(() => !foreign.value && face.value.kind === "camera" && Boolean(props.tile.id) &&
    pausedLive(doc.layout?.tiles ?? [], scr.currentScreen?.caps?.live_tiles, grid.value.slots,
      Boolean(scr.currentScreen?.live_camera)).has(props.tile.id!));
  // A favourite (app 0.4.42): what it plays fills the card, dimmed as an album cover over a card is, with its name, its
  // line and a round play key; on a screen without pictures the ordinary tile with the icon of what it plays.
  const favoritePicture = computed(() => face.value.kind === "favorite" && scr.pictures && favoritePlay.value?.thumb
    ? `api/media/picture?entity=${encodeURIComponent(props.tile.entity)}&url=${encodeURIComponent(favoritePlay.value.thumb)}` : "");
  const favoriteIcon = computed(() => props.tile.options?.icon && props.tile.options.icon !== "auto" ? icon.value : FAVORITE_ICONS[favoritePlay.value?.class || ""] || "F024B");
  // What a player plays, as the add-on prepares it for the screen, on a whole page's media card (app 0.4.90).
  const coverArt = computed(() => scr.pictures && domain.value === "media_player" && current.value?.a?.artwork_mark
    && ["playing", "paused", "buffering"].includes(current.value.state)
    ? `api/media-art?entity=${encodeURIComponent(props.tile.entity)}&v=${encodeURIComponent(String(current.value.a.artwork_mark))}` : "");
  watch(artwork, () => { loaded.artwork = false; });
  watch(cameraPicture, () => { loaded.camera = false; });
  watch(favoritePicture, () => { loaded.favorite = false; });

  // ---- A bedside clock's keys (app 0.4.12): as many places as the add-on lets this clock hold (page-rules.json) ----
  const bedsideKeys = computed(() => props.keys ?? keysOf(doc.layout, props.tile));
  const keyPlaces = computed(() => Array.from({ length: (rules.keyHolders as Record<string, number>)[props.tile.entity] || 0 }, (_, place) =>
    ({ key: place, tile: bedsideKeys.value.find((tile) => tile.key === place) }))
    .filter((place) => place.tile || !props.preview));

  // ---- Where it stands in the editor ----
  const chosen = computed(() => (doc.isSelected(props.tile) && insp.inspector?.kind === "tile") || insp.isPicked(props.tile));
  const live = computed(() => !props.placeholder && Boolean(doc.layout?.tiles.some((tile) => tile.id === props.tile.id)));

  return proxyRefs({
    tile: computed(() => props.tile), preview: computed(() => Boolean(props.preview)), placeholder: computed(() => Boolean(props.placeholder)),
    grid, foreign, domain, shape, goesTo, current, gone, face, texts, fill, lit, on, palette, background, icon, chip, wideFit, glassScale, sliderStyle, head, panel, pill, glassStyle, tall, tallStyle, full, fullStyle,
    watchFace, watchStyle, clock, energy: energyPaints(), pluginTile, pluginRow, artwork, cameraPicture, livePaused, favoritePicture, favoriteIcon, loaded,
    keyPlaces, chosen, live, rollName, rollLine, presets, presetLit, features: computed(() => Number(current.value?.a?.supported_features || 0)),
    key,
  });
}
export type TileCardView = ReturnType<typeof useTileCard>;
