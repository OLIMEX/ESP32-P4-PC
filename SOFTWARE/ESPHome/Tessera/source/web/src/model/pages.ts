import { t } from "../i18n";
/** Page document operations. Neither editor mode nor a live HA value owns configuration.
 *
 * All operations return a complete validated replacement. Tile/card renderers
 * consume a derived view with stable instance IDs. Only the persistence and
 * delivery boundaries translate to another format.
 */
import type { ChildTile, HeaderItem, Layout, Page, PageGrid, PageLayout, PageTarget, PageTile, Section, SectionBlock, Tile, TileOptions } from "../types";
import { BUILTIN_CARDS, type BuiltinName } from "../types";
import { PLUGIN_TILE, pluginTileId } from "./plugins";
import { spanOf, spanOffered } from "./sizes";

import { STORE_MAX_BAR_ITEMS, STORE_MAX_PAGES, dimensions, type Size } from "./layout";
import { isSize } from "./sizes";
import { validateCardOptions, validatePageShape } from './page-validation';
import { cleanPreset, MAX as PRESETS_MAX, type Preset } from './light-presets';
import rules from './page-rules.json';
import { allTiles, inside, keepTiles, placedTiles, sectionOf, sectionsOf, tilesIn } from "./page-tiles";
export { allTiles, inside, keepTiles, looseTiles, placedTiles, sectionOf, sectionsOf, tilesIn } from "./page-tiles";

export const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value));
// The same document whatever the order of its keys (app 0.4.1): a tile the add-on wrote keeps its fields in another order
// than one the editor rebuilt, and comparing the text of the two marked a change that changed nothing as unsaved.
const ordered = (value: unknown): unknown => Array.isArray(value) ? value.map(ordered)
  : value && typeof value === "object" ? Object.fromEntries(Object.keys(value).sort().map((key) => [key, ordered((value as Record<string, unknown>)[key])])) : value;
export const sameValue = (a: unknown, b: unknown) => JSON.stringify(ordered(a)) === JSON.stringify(ordered(b));
export const instanceId = () => [...crypto.getRandomValues(new Uint8Array(8))].map((b) => b.toString(16).padStart(2, "0")).join("");
// The pages a grid takes: what its screen takes when the grid says (the store passes the screen's page_limit), else the
// most any board may state, which is what a stored document is held to (the add-on's page_layout.grid_of_record).
export const pageLimit = (grid: PageGrid) => grid.pages ?? STORE_MAX_PAGES;
// The items one page's top bar takes, the same way: the screen's when the grid says, else the most any board takes.
export const barLimit = (grid: PageGrid) => grid.barItems ?? STORE_MAX_BAR_ITEMS;
export const sameGrid = (a: PageGrid, b: PageGrid) => a.columns === b.columns && a.rows === b.rows;
const byteLength = (value: string) => new TextEncoder().encode(value).length;

// ---- Sections (docs/PAGES.md "Sections") ----
// A section is a block of cells on a page's grid with a title, an icon and a panel. It holds no tiles: every tile of a
// page stands in `page.tiles`, and belongs to the section whose block it lies in (model/page-tiles.ts sectionOf). The
// same rules as the add-on's page_layout (sections_of, section_of, _section).
export const SECTIONS_MAX = 16;
export const SECTION_TITLE_BYTES = 48;
/** A page without sections has no `sections` key at all, so a document from before sections is unchanged. A tile needs
 * no moving: it is its section's by where it stands. */
export function rehomeSections(layout: PageLayout) {
  for (const page of layout.pages) if (page.sections && !page.sections.length) delete page.sections;
  return layout;
}
/** A layout for a screen whose board draws no sections: its sections go, its tiles stay where they stand. The layout
 * itself when it has none (page_layout.without_sections says the same for the add-on). */
export function withoutSections(layout: PageLayout): PageLayout {
  if (!layout.pages.some((page) => page.sections?.length)) return layout;
  return { ...layout, pages: layout.pages.map(({ sections: _gone, ...page }) => page) };
}
/** The sections of a layout as the slot view sees them. */
export const sectionBlocks = (layout: PageLayout): SectionBlock[] => layout.pages.flatMap((page, index) => sectionsOf(page).map((section) => blockOfSection(section, index)));
/** A section's own fields as the document keeps them: what is off or empty is left out, and its tiles follow the
 * contrast only beside the contrast itself. The one place that says which fields a section has besides its block. */
function ownFields<T extends Partial<Section>>(fields: T): T {
  const kept = Object.fromEntries(Object.entries(fields).filter(([, value]) => value !== undefined && value !== false && value !== "")) as T;
  if (!kept.contrast) delete kept.contrastTiles;
  return kept;
}
/** A section of the document as the slot view has it, and back. Every field goes both ways without being named here. */
export function blockOfSection(section: Section, page: number): SectionBlock {
  const { placement, ...own } = section;
  return { ...ownFields(own), page, ...placement };
}
export function sectionOfBlock(block: SectionBlock): Section {
  const { page: _page, row, column, columns, rows, ...own } = block;
  return { ...ownFields(own), placement: { row, column, columns, rows } };
}

export function emptyPage(bar?: Page["topbar"]): Page {
  return {
    id: instanceId(), navigation: { excludeFromPagination: false }, tiles: [],
    topbar: bar ? copyBar(bar) : {
      leading: [{ id: instanceId(), kind: "home" }], title: { source: "screen" },
      trailing: [{ id: instanceId(), type: "clock" }],
    },
  };
}
export function emptyLayout(title: string): PageLayout {
  const page = emptyPage();
  return { title, homePageId: page.id, pages: [page] };
}
export function copyBar(bar: Page["topbar"]): Page["topbar"] {
  return { title: clone(bar.title), leading: bar.leading.map((item) => ({ ...item, id: instanceId() })),
    trailing: bar.trailing.map((item) => ({ ...clone(item), id: instanceId() })) };
}
export const destination = (layout: PageLayout, target: PageTarget) => target.kind === "home" ? layout.homePageId : target.pageId;
export const titleOf = (layout: PageLayout, page: Page) => page.topbar.title.source === "text" ? page.topbar.title.text : layout.title;
export const pagination = (layout: PageLayout) => layout.pages.filter((page) => !page.navigation.excludeFromPagination).map((page) => page.id);
export function sequentialTarget(layout: PageLayout, current: string, direction: -1 | 1, loop = false) {
  const sequence = pagination(layout), index = sequence.indexOf(current);
  if (index < 0) return current;
  return loop ? sequence[(index + direction + sequence.length) % sequence.length] : sequence[index + direction] ?? current;
}

export type NavigationSettings = { pageButtons: boolean; swipe: boolean; homeButton: boolean; loop?: boolean };
export type NavigationIntent = { kind: "home" | "back" } | { kind: "tile"; tileId: string }
  | { kind: "previous" | "next" | "swipe-previous" | "swipe-next" };
/** Shared by the preview and reachability checks. Explicit links are independent
 * of the filtered sequence; excluded pages never acquire a sequential neighbour.
 */
export function navigationTarget(layout: PageLayout, current: string, intent: NavigationIntent, settings: NavigationSettings) {
  const page = layout.pages.find((page) => page.id === current);
  if (!page) return layout.homePageId;
  if (intent.kind === "back") return page.navigation.excludeFromPagination ? layout.homePageId : current;
  if (intent.kind === "home") return settings.homeButton && page.topbar.leading.some((item) => item.kind === "home") ? layout.homePageId : current;
  if (intent.kind === "tile") {
    const tile = allTiles(page).find((tile) => tile.id === intent.tileId);
    return tile?.content.kind === "navigation" ? destination(layout, tile.content.target) : current;
  }
  const allowed = intent.kind.startsWith("swipe-") ? settings.swipe : settings.pageButtons;
  return allowed ? sequentialTarget(layout, current, intent.kind.endsWith("previous") ? -1 : 1, settings.loop) : current;
}
/** Same eight-ID route as firmware. Back never pushes another return entry. */
export function navigationStep(layout: PageLayout, current: string, history: string[], intent: NavigationIntent, settings: NavigationSettings) {
  const next = history.slice(-8);
  if (intent.kind === 'back') {
    if (!layout.pages.find((page) => page.id === current)?.navigation.excludeFromPagination) return { current, history: next };
    while (next.length) {
      const target = next.pop()!;
      if (target !== current && layout.pages.some((page) => page.id === target)) return { current: target, history: next };
    }
    return { current: layout.homePageId, history: next };
  }
  const target = navigationTarget(layout, current, intent, settings);
  if (intent.kind === 'home' && target === layout.homePageId) next.length = 0;
  if (intent.kind === 'tile' && target !== current) { next.push(current); if (next.length > 8) next.shift(); }
  return { current: target, history: next };
}
export const navigationFooter = (layout: PageLayout, settings: NavigationSettings) => layout.pages.length > 1 && settings.pageButtons;
export function reachability(layout: PageLayout, settings: NavigationSettings) {
  const edges = new Map(layout.pages.map((page) => [page.id, new Set<string>()]));
  for (const page of layout.pages) {
    const intents: NavigationIntent[] = [{ kind: "home" }, { kind: "back" }, { kind: "previous" }, { kind: "next" }, { kind: "swipe-previous" }, { kind: "swipe-next" },
      ...allTiles(page).map((tile): NavigationIntent => ({ kind: "tile", tileId: tile.id }))];
    for (const intent of intents) edges.get(page.id)!.add(navigationTarget(layout, page.id, intent, settings));
  }
  function visit(reverse: boolean) {
    const seen = new Set([layout.homePageId]), queue = [layout.homePageId];
    for (let i = 0; i < queue.length; i++) {
      const next = reverse ? [...edges].filter(([, targets]) => targets.has(queue[i])).map(([id]) => id) : [...edges.get(queue[i])!];
      for (const id of next) if (!seen.has(id)) { seen.add(id); queue.push(id); }
    }
    return seen;
  }
  const reachable = visit(false), returns = visit(true);
  return { unreachable: layout.pages.filter((page) => !reachable.has(page.id)).map((page) => page.id),
    noWayHome: layout.pages.filter((page) => reachable.has(page.id) && !returns.has(page.id)).map((page) => page.id) };
}

export function footprintSize(tile: PageTile, grid: PageGrid): Size {
  const { columns, rows } = tile.placement;
  const presentation = tile.appearance.presentation;
  if (presentation) {
    // A span is its own rectangle, one the grid takes (app 0.4.32).
    const span = spanOf(presentation);
    if (span) {
      if (span.columns !== columns || span.rows !== rows || !spanOffered(columns, rows, grid)) throw new Error(t("addon.errors.pages.footprint"));
      return presentation;
    }
    const sizes: Partial<Record<Size, [number, number]>> = { single: [1, 1], wide: [Math.min(2, grid.columns), 1], tall: [1, 2], square: [2, 2], full: [grid.columns, grid.rows] };
    const size = sizes[presentation];
    if (!size || size[0] !== columns || size[1] !== rows) throw new Error(t("addon.errors.pages.footprint"));
    return presentation;
  }
  if (columns === 1 && rows === 1) return "single";
  if (columns === Math.min(2, grid.columns) && rows === 1) return "wide";
  if (columns === grid.columns && rows === grid.rows) return "full";
  if (columns === 1 && rows === 2) return "tall";
  if (columns === 2 && rows === 2) return "square";
  if (spanOffered(columns, rows, grid)) return `${columns}x${rows}` as Size;
  throw new Error(t("addon.errors.pages.footprint"));
}
/** The size a tile takes on a grid where its own rectangle no longer fits: the largest part of it the grid holds, named
 * the way footprintSize names it (a whole page is "full", 2 x 2 "square", ...). */
function sizeOn(columns: number, rows: number, grid: PageGrid): Size {
  const c = Math.min(columns, grid.columns), r = Math.min(rows, grid.rows);
  if (c === grid.columns && r === grid.rows) return "full";
  if (c === 1 && r === 1) return "single";
  if (r === 1 && c === Math.min(2, grid.columns)) return "wide";
  if (c === 1 && r === 2) return "tall";
  if (c === 2 && r === 2) return "square";
  if (spanOffered(c, r, grid)) return `${c}x${r}` as Size;
  return "single";
}
/** The layout on another grid (app 0.4.85: the screen's columns and rows are a choice in the editor). Every tile keeps
 * its page and, where the new grid still has it free, its place; it keeps its size where the grid takes it, else the
 * largest part of it the grid holds. What no longer fits on its page moves, in reading order, to a new page right after
 * it with the same top bar, so nothing is ever dropped and a page's tiles stay together. Page identity, Home and every
 * link stay as they were. More pages than the screen takes refuses the change. The caller shows the result before it is
 * saved; going back to the old grid does not merge the added pages again.
 */
export function adaptGrid(layout: PageLayout, source: PageGrid, target: PageGrid): PageLayout {
  validatePages(layout, source);
  const draft = clone(layout), out: Page[] = [];
  // A unit is a loose tile or a whole section (docs/PAGES.md "Sections"): a section takes part as one block of cells,
  // keeps its place where the new grid has it free, else goes whole to the first free place, else to a new page; only a
  // section wider than the new grid gets narrower, its tiles laid out again in reading order.
  type Unit = { tile?: PageTile; section?: Section; placement: PageTile["placement"] };
  const free = () => new Set<string>();
  const fits = (occupied: Set<string>, unit: Unit, row: number, column: number) => {
    const { rows, columns } = unit.placement;
    if (row + rows > target.rows || column + columns > target.columns) return false;
    for (let y = row; y < row + rows; y++) for (let x = column; x < column + columns; x++) if (occupied.has(`${y}:${x}`)) return false;
    return true;
  };
  const place = (occupied: Set<string>, unit: Unit, row: number, column: number) => {
    Object.assign(unit.placement, { row, column });
    for (let y = row; y < row + unit.placement.rows; y++) for (let x = column; x < column + unit.placement.columns; x++) occupied.add(`${y}:${x}`);
  };
  const first = (occupied: Set<string>, unit: Unit) => {
    for (let row = 0; row < target.rows; row++) for (let column = 0; column < target.columns; column++)
      if (fits(occupied, unit, row, column)) { place(occupied, unit, row, column); return true; }
    return false;
  };
  // A tile's size on the new grid, at most `columns` wide (a section's width): the largest part of it that fits.
  const resize = (tile: PageTile, columns: number) => {
    const presentation = footprintSize(tile, source);
    let size = dimensions(presentation, target);
    const shrunk = size.columns > Math.min(columns, target.columns) || size.rows > target.rows;
    let next: Size = shrunk ? sizeOn(Math.min(size.columns, columns), size.rows, target) : presentation;
    if (next === "full" && columns < target.columns) next = "single";
    if (shrunk) size = dimensions(next, target);
    if (size.columns > columns) { next = "single"; size = { columns: 1, rows: 1 }; }
    tile.appearance.presentation = next;
    Object.assign(tile.placement, size);
    return shrunk;
  };
  // A section's tiles in reading order on `columns` columns, each at the first free place; the rows they take.
  const reflow = (tiles: PageTile[], columns: number) => {
    const taken = new Set<string>();
    let height = 0;
    for (const tile of [...tiles].sort((a, b) => a.placement.row - b.placement.row || a.placement.column - b.placement.column)) {
      const { columns: w, rows: h } = tile.placement;
      for (let row = 0; ; row++) {
        const column = Array.from({ length: columns - w + 1 }, (_, c) => c).find((c) => {
          for (let y = row; y < row + h; y++) for (let x = c; x < c + w; x++) if (taken.has(`${y}:${x}`)) return false;
          return true;
        });
        if (column === undefined) continue;
        Object.assign(tile.placement, { row, column });
        for (let y = row; y < row + h; y++) for (let x = column; x < column + w; x++) taken.add(`${y}:${x}`);
        height = Math.max(height, row + h);
        break;
      }
    }
    return Math.max(1, height);
  };
  // While the grid changes a section travels as one block with its tiles beside it, each placed from the block's corner
  // (`inner`); at the end every one stands on its page again at its own cell.
  const inner = new Map<Section, PageTile[]>();
  for (const page of draft.pages) {
    const occupied = free(), pending: Unit[] = [];
    for (const section of sectionsOf(page)) {
      const mine = tilesIn(page, section);
      for (const tile of mine) { tile.placement.row -= section.placement.row; tile.placement.column -= section.placement.column; }
      inner.set(section, mine);
    }
    const held = new Set([...inner.values()].flat());
    const units: Unit[] = [...page.tiles.filter((tile) => !held.has(tile)).map((tile) => ({ tile, placement: tile.placement })),
      ...sectionsOf(page).map((section) => ({ section, placement: section.placement }))];
    units.sort((a, b) => a.placement.row - b.placement.row || a.placement.column - b.placement.column);
    const sections: Section[] = [], loose: PageTile[] = [];
    const keep = (unit: Unit, list: { tiles: PageTile[]; sections: Section[] }) => { if (unit.tile) list.tiles.push(unit.tile); else list.sections.push(unit.section!); };
    for (const unit of [...units]) {
      if (unit.tile) resize(unit.tile, target.columns);
      else {
        const section = unit.section!, width = Math.min(section.placement.columns, target.columns);
        let changed = false, mine = inner.get(section) ?? [];
        for (const tile of mine) changed = resize(tile, width) || changed;
        const fitsAsIs = mine.every((tile) => tile.placement.column + tile.placement.columns <= width);
        if (width < section.placement.columns || changed || !fitsAsIs) section.placement.rows = Math.max(1, reflow(mine, width));
        section.placement.columns = width;
        // Taller than a page: the rows past it become a section of their own, with the same title and icon.
        if (section.placement.rows > target.rows) {
          const rest: Section = { ...clone(section), id: instanceId() }, later: PageTile[] = [];
          mine = mine.filter((tile) => {
            if (tile.placement.row + tile.placement.rows <= target.rows) return true;
            later.push(tile);
            return false;
          });
          inner.set(section, mine);
          inner.set(rest, later);
          const top = Math.min(...later.map((tile) => tile.placement.row));
          for (const tile of later) tile.placement.row -= top;
          rest.placement = { row: 0, column: 0, columns: width, rows: Math.max(...later.map((tile) => tile.placement.row + tile.placement.rows)) };
          section.placement.rows = Math.max(1, ...mine.map((tile) => tile.placement.row + tile.placement.rows));
          units.splice(units.indexOf(unit) + 1, 0, { section: rest, placement: rest.placement });
        }
      }
    }
    for (const unit of units) {
      if (fits(occupied, unit, unit.placement.row, unit.placement.column)) {
        place(occupied, unit, unit.placement.row, unit.placement.column);
        keep(unit, { tiles: loose, sections });
      } else pending.push(unit);
    }
    page.tiles = loose;
    if (sections.length) page.sections = sections; else delete page.sections;
    out.push(page);
    // What does not fit stays on its page where there is room, and goes on to the next new page where there is none.
    let current = page, room = occupied;
    const add = (unit: Unit) => {
      if (unit.tile) current.tiles.push(unit.tile);
      else (current.sections ??= []).push(unit.section!);
    };
    for (const unit of pending) {
      if (first(room, unit)) { add(unit); continue; }
      // A page of its own in the row of pages, reached by a swipe or the page keys, even when the page it continues is
      // one only a link opens: no link leads to the new one.
      const added = emptyPage(page.topbar);
      out.push(added);
      current = added; room = free();
      first(room, unit);
      add(unit);
    }
  }
  // Every section's tiles back on the page it ended on, at their own cells.
  for (const page of out) for (const section of sectionsOf(page)) for (const tile of inner.get(section) ?? []) {
    tile.placement.row += section.placement.row;
    tile.placement.column += section.placement.column;
    page.tiles.push(tile);
  }
  if (out.length > pageLimit(target))
    throw new Error(t("editor.grid.too_many_pages", { grid: `${target.columns} × ${target.rows}`, needed: out.length, most: pageLimit(target) }));
  draft.pages = out;
  return validatePages(draft, target);
}
export function entityOf(layout: PageLayout, tile: PageTile): string {
  const content = tile.content;
  if (content.kind === "entity") return content.entityId;
  if (content.kind === "builtin") return `screen.${content.name}`;
  if (content.kind === "plugin") return pluginTileId(content.plugin, content.tile);
  const index = layout.pages.findIndex((page) => page.id === destination(layout, content.target));
  if (index < 0) throw new Error(t("addon.errors.pages.page_missing"));
  return `screen.page_${index + 1}`;
}
/** A bedside clock's key (app 0.4.12) as the tile it is, and back as the child its clock keeps in the document. */
const KEY_APPEARANCE = ["icon", "overlay"] as const, KEY_INTERACTION = ["tap", "action", "guard"] as const;
export function keyTile(child: ChildTile, holder: string, key: number): Tile {
  const options: TileOptions = {};
  for (const field of KEY_APPEARANCE) if (child.appearance[field] !== undefined) options[field] = clone(child.appearance[field]);
  for (const field of KEY_INTERACTION) if (child.interaction[field] !== undefined) Object.assign(options, { [field]: clone(child.interaction[field]) });
  return { id: child.id, entity: child.content.entityId, name: child.appearance.label, slot: -1, in: holder, key,
    ...(Object.keys(options).length ? { options } : {}) };
}
export function childOf(tile: Tile, id: string): ChildTile {
  const options = tile.options || {}, appearance: ChildTile["appearance"] = { label: tile.name ?? "" }, interaction: ChildTile["interaction"] = {};
  for (const field of KEY_APPEARANCE) if (options[field] !== undefined) Object.assign(appearance, { [field]: clone(options[field]) });
  for (const field of KEY_INTERACTION) if (options[field] !== undefined) Object.assign(interaction, { [field]: clone(options[field]) });
  return { id, content: { kind: "entity", entityId: tile.entity }, appearance, interaction };
}
const appearanceKeys = { display: "display", icon: "icon", background: "background", historyHours: "history_hours", refresh: "refresh", subtitle: "sub", labelScroll: "name_scroll", subtitleScroll: "sub_scroll", fit: "fit", overlay: "overlay",
  mapEntities: "map", mapFraming: "framing", mapDistance: "distance",
  mapFollow: "follow", mapMarkers: "markers", mapNames: "names", mapZones: "zones", mapStreets: "streets", mapLook: "look",
  energyFlow: "flow", textTemplate: "template",
  calendarStyle: "style", calendarEntities: "calendars", calendarPlaces: "places", calendarWords: "words", calendarHideWords: "hide_words",
  calendarAllDay: "all_day", calendarTentative: "tentative", calendarPrivate: "private", calendarAhead: "ahead", calendarSoon: "soon",
  calendarStartView: "start_view", calendarWeekStart: "week_start", calendarHours: "hours", calendarWeekNumbers: "week_numbers",
  calendarBookOn: "book_on", calendarBookPlace: "book_place", calendarBookTitle: "book_title",
  todoOrder: "todo_order", todoCompleted: "todo_completed", todoDue: "todo_due", todoAdd: "todo_add", todoSuggest: "todo_suggest", todoClear: "todo_clear",
  meterStyle: "meter", meterMin: "min", meterMax: "max", meterSegments: "segments", meterColors: "colors", meterThresholds: "thresholds" } as const;

/** A render view, never a second saved or editable layout. */
export function projectLayout(layout: PageLayout, grid: PageGrid): Layout {
  const titles = layout.pages.map((page) => page.topbar.title.source === "text" ? page.topbar.title.text : "");
  while (titles.length && !titles.at(-1)) titles.pop();
  return {
    title: layout.title, pages: layout.pages.length,
    ...(titles.length ? { page_titles: titles } : {}),
    ...(layout.pages.some((page) => page.sections?.length) ? { sections: sectionBlocks(layout) } : {}),
    tiles: layout.pages.flatMap((page, index) => placedTiles(page).map(({ tile, row, column }): Tile => {
      const options: TileOptions = { ...clone(tile.interaction) }, size = footprintSize(tile, grid);
      for (const [key, wire] of Object.entries(appearanceKeys)) {
        const value = tile.appearance[key as keyof typeof appearanceKeys];
        if (value !== undefined) Object.assign(options, { [wire]: clone(value) });
      }
      if (size !== "single") options.size = size;
      if (tile.content.kind === "plugin" && tile.content.options) options.plugin = clone(tile.content.options);
      // A plugin tile that belongs to an entity (its manifest's `entity`): the entity travels beside its options.
      if (tile.content.kind === "plugin" && tile.content.entityId) options.plugin_entity = tile.content.entityId;
      return { id: tile.id, entity: entityOf(layout, tile), name: tile.appearance.label,
        slot: index * grid.columns * grid.rows + row * grid.columns + column,
        ...(Object.keys(options).length ? { options } : {}) };
    })).sort((a, b) => a.slot - b.slot).concat(layout.pages.flatMap((page) => placedTiles(page).flatMap(({ tile }) =>
      (tile.children || []).map((child, key) => keyTile(child, entityOf(layout, tile), key))))),
  };
}

// `before`: the document an edit starts from. A tile it already had, unchanged, is not refused over its options: the
// add-on checked it when it was saved, so an edit elsewhere on the screen, or deleting it, never waits on it. A tile
// that is refused is named, with its page.
export function validatePages(layout: PageLayout, grid: PageGrid, before?: PageLayout): PageLayout {
  const kept = new Map((before?.pages ?? []).flatMap((page) => allTiles(page).map((tile) => [tile.id, JSON.stringify(tile)] as const)));
  validatePageShape(layout, grid.plugins === true);
  if (![grid.columns, grid.rows].every((n) => Number.isInteger(n) && n > 0) || grid.columns * grid.rows > 64)
    throw new Error(t("editor.pages.wait_grid"));
  if (!layout.pages.length || layout.pages.length > pageLimit(grid)) throw new Error(t("addon.errors.pages.pages_full"));
  if (!layout.pages.some((page) => page.id === layout.homePageId)) throw new Error(t("addon.errors.pages.home_invalid"));
  const ids = new Set<string>(), entities = new Set<string>();
  const identity = (id: string, page = false) => {
    if (typeof id !== 'string' || id.match(page ? /^[0-9a-f]{16}$/ : /^[a-zA-Z0-9_-]{1,64}$/)?.[0] !== id || ids.has(id)) throw new Error(t("addon.errors.pages.identity"));
    ids.add(id);
  };
  for (const page of layout.pages) identity(page.id, true);
  for (const page of layout.pages) {
    const bar = page.topbar;
    if (typeof page.navigation.excludeFromPagination !== "boolean" || !["boolean", "undefined"].includes(typeof page.navigation.showInDock))
      throw new Error(t("addon.errors.pages.navigation"));
    if (bar.leading.length > 1 || bar.trailing.length > barLimit(grid)) throw new Error(t("addon.errors.top_bar.full", barLimit(grid)));
    if (bar.title.source !== "screen" && (bar.title.source !== "text" || !bar.title.text.trim() || byteLength(bar.title.text) > 96))
      throw new Error(t("addon.errors.layout.page_title"));
    for (const item of bar.leading) {
      identity(item.id);
      if (item.kind !== "home") throw new Error(t("addon.errors.top_bar.unknown_item"));
    }
    for (const item of bar.trailing) identity(item.id);
    const occupied = new Set<number>(), blocked = new Set<number>();
    if (page.sections !== undefined) {
      if (!Array.isArray(page.sections) || page.sections.length > SECTIONS_MAX) throw new Error(t("addon.errors.pages.sections_full"));
      for (const section of page.sections) {
        identity(section.id);
        if (typeof section.title !== "string" || !section.title.trim() || byteLength(section.title) > SECTION_TITLE_BYTES)
          throw new Error(t("addon.errors.pages.section_title"));
        if (section.contrast !== undefined && typeof section.contrast !== "boolean") throw new Error(t("addon.errors.pages.fields"));
        if (section.contrastTiles !== undefined && (typeof section.contrastTiles !== "boolean" || !section.contrast))
          throw new Error(t("addon.errors.pages.fields"));
        const { row, column, columns, rows } = section.placement;
        if (![row, column, columns, rows].every(Number.isInteger) || row < 0 || column < 0 || columns < 1 || rows < 1 ||
            row + rows > grid.rows || column + columns > grid.columns) throw new Error(t("addon.errors.layout.position"));
        for (let y = row; y < row + rows; y++) for (let x = column; x < column + columns; x++) {
          if (blocked.has(y * grid.columns + x)) throw new Error(t("addon.errors.pages.section_overlap"));
          blocked.add(y * grid.columns + x);
        }
      }
      // A tile stands wholly in one section's block or wholly outside every block, never across an edge; and a tile
      // that fills its page stands in none.
      for (const tile of page.tiles) {
        const { row, column, columns, rows } = tile.placement;
        if (![row, column, columns, rows].every(Number.isInteger)) continue;   // refused below, with the other tiles
        if (sectionOf(page, tile)) {
          if (tile.appearance.presentation === "full") throw new Error(t("addon.errors.pages.section_tiles"));
          continue;
        }
        for (let y = row; y < row + rows; y++) for (let x = column; x < column + columns; x++)
          if (blocked.has(y * grid.columns + x)) throw new Error(t("addon.errors.pages.section_overlap"));
      }
    }
    for (const { tile, row, column } of placedTiles(page)) {
      identity(tile.id);
      const { columns, rows } = tile.placement;
      if (![row, column, columns, rows].every(Number.isInteger) || row < 0 || column < 0 || columns < 1 || rows < 1 ||
          row + rows > grid.rows || column + columns > grid.columns) throw new Error(t("addon.errors.layout.position"));
      footprintSize(tile, grid);
      for (let y = row; y < row + rows; y++) for (let x = column; x < column + columns; x++) {
        const cell = y * grid.columns + x;
        if (occupied.has(cell)) throw new Error(t("addon.errors.layout.same_spot"));
        occupied.add(cell);
      }
      const entity = entityOf(layout, tile);
      try {
        validateCardOptions(tile, entity, footprintSize(tile, grid));
        // The bedside clock fills its page, always (page_layout.validate_document, GitHub #475).
        if (entity === "screen.nightstand" && footprintSize(tile, grid) !== "full") throw new Error(t("addon.errors.pages.bedside_full"));
      }
      catch (error: any) {
        if (kept.get(tile.id) !== JSON.stringify(tile))
          throw new Error(t("addon.errors.pages.on_tile", { page: layout.pages.indexOf(page) + 1,
            tile: tile.appearance.label || entity, problem: error.message }), { cause: error });
      }
      // Any entity may stand on several tiles (firmware 0.16.0+; the add-on asks an older screen to update first), but
      // a clock with keys: its keys name it by its entity.
      if (entity in rules.keyHolders) {
        if (entities.has(entity)) throw new Error(t("addon.errors.layout.once"));
        entities.add(entity);
      }
      // A key is a tile on the screen too, with its own id (app 0.4.12).
      for (const child of tile.children || []) identity(child.id);
    }
  }
  return layout;
}

// What the editor takes out of a tile whose options do not pass, instead of refusing the edit (0.4.92): first what it
// can put in its own form (a light's presets, a name without spaces at its ends), then the one option that does not
// fit, then as many as it takes; a tile that still does not pass leaves its page. One note per tile, in the person's
// words. A name too long for the screen is the person's to shorten: that tile stays and its edit is refused.
export function repairPages(layout: PageLayout, grid: PageGrid): string[] {
  const notes: string[] = [];
  const tooLong = t("addon.errors.layout.tile_name");
  layout.pages.forEach((page, index) => {
    keepTiles(page, (tile) => {
      const entity = entityOf(layout, tile);
      let footprint: string | null = null;
      try { footprint = footprintSize(tile, grid); } catch { /* a footprint is no option: validatePages names it */ }
      if (footprint === null) return true;
      const size: string = footprint;
      const problem = () => { try { validateCardOptions(tile, entity, size); return null; } catch (error: any) { return String(error.message); } };
      const first = problem();
      if (first === null || first === tooLong || !tile.appearance || !tile.interaction) return true;
      const name = (typeof tile.appearance.label === "string" && tile.appearance.label.trim()) || entity;
      if (typeof tile.appearance.label === "string") tile.appearance.label = tile.appearance.label.trim();
      const gone: string[] = [];
      if (Array.isArray(tile.interaction.presets)) {
        const kept = tile.interaction.presets.map(cleanPreset).filter((item): item is Preset => item !== null).slice(0, PRESETS_MAX);
        if (kept.length) tile.interaction.presets = kept;
        else { delete tile.interaction.presets; gone.push("presets"); }
      }
      const parts = [tile.interaction, tile.appearance] as Record<string, unknown>[];
      const options = parts.flatMap((part) => Object.keys(part).filter((key) => part !== tile.appearance || key !== "label")
        .map((key) => [part, key] as const));
      for (const [part, key] of options) {
        if (problem() === null) break;
        const value = part[key];
        delete part[key];
        if (problem() === null) gone.push(key);
        else part[key] = value;
      }
      for (const [part, key] of options) {
        if (problem() === null) break;
        if (key in part) { delete part[key]; gone.push(key); }
      }
      if (problem() !== null) { notes.push(t("editor.pages.repaired_tile", { page: index + 1, tile: name })); return false; }
      if (gone.length) notes.push(t("editor.pages.repaired", { page: index + 1, tile: name, what: gone.join(", ") }));
      return true;
    });
  });
  return notes;
}
/** The draft after `apply`, checked; with `repairs`, a tile that does not pass is put right first (repairPages), and
 * what was taken out is said in `repairs`. */
export function changePages(layout: PageLayout, grid: PageGrid, apply: (draft: PageLayout) => void, repairs?: string[]): PageLayout {
  const draft = clone(layout);
  apply(draft);
  rehomeSections(draft);
  if (repairs) repairs.push(...repairPages(draft, grid));
  return validatePages(draft, grid, layout);
}
export function reorderPage(layout: PageLayout, grid: PageGrid, pageId: string, to: number) {
  return changePages(layout, grid, (draft) => {
    const from = draft.pages.findIndex((page) => page.id === pageId);
    if (from < 0 || !Number.isInteger(to) || to < 0 || to >= draft.pages.length) throw new Error(t("addon.errors.pages.order"));
    draft.pages.splice(to, 0, ...draft.pages.splice(from, 1));
  });
}
export function deletePage(layout: PageLayout, grid: PageGrid, pageId: string) {
  return changePages(layout, grid, (draft) => {
    if (draft.pages.length === 1 || !draft.pages.some((page) => page.id === pageId)) throw new Error(t("addon.errors.pages.delete"));
    draft.pages = draft.pages.filter((page) => page.id !== pageId);
    if (draft.homePageId === pageId) draft.homePageId = draft.pages[0].id;
    for (const page of draft.pages) keepTiles(page, (tile) => tile.content.kind !== "navigation" ||
      tile.content.target.kind !== "page" || tile.content.target.pageId !== pageId);
  });
}
export function duplicatePage(layout: PageLayout, grid: PageGrid, pageId: string, empty = false) {
  return changePages(layout, grid, (draft) => {
    const index = draft.pages.findIndex((page) => page.id === pageId);
    if (index < 0) throw new Error(t("addon.errors.pages.page_missing"));
    const source = draft.pages[index], copy = emptyPage(source.topbar);
    if (!empty) {
      copy.navigation = clone(source.navigation);
      const copied = (tile: PageTile) => {
        const next = { ...clone(tile), id: instanceId() };
        // A key under a copied tile is a new key too: every tile and key has an id of its own.
        if (next.children) next.children = next.children.map((child) => ({ ...child, id: instanceId() }));
        if (next.content.kind === "navigation" && next.content.target.kind === "page" && next.content.target.pageId === pageId)
          next.content.target.pageId = copy.id;
        return next;
      };
      copy.tiles = source.tiles.map(copied);
      if (source.sections?.length)
        copy.sections = source.sections.map((section) => ({ ...clone(section), id: instanceId() }));
    }
    draft.pages.splice(index + 1, 0, copy);
  });
}
export function replaceBar(layout: PageLayout, grid: PageGrid, source: string, targets: string[], whole = true) {
  return changePages(layout, grid, (draft) => {
    const bar = draft.pages.find((page) => page.id === source)?.topbar;
    if (!bar) throw new Error(t("addon.errors.pages.page_missing"));
    for (const id of targets) {
      const page = draft.pages.find((item) => item.id === id);
      if (!page) throw new Error(t("addon.errors.pages.page_missing"));
      if (id !== source) {
        const copy = copyBar(bar);
        if (whole) page.topbar = copy;
        else page.topbar.trailing = copy.trailing;
      }
    }
  });
}

/** Apply existing card-placement calculations as one document operation.
 * Instance IDs, not entity names or array indexes, identify existing tiles.
 */
export function arrangeTiles(layout: PageLayout, grid: PageGrid, entries: { tile: Tile; slot: number }[], blocks?: SectionBlock[]) {
  return changePages(layout, grid, (draft) => {
    const cells = grid.columns * grid.rows, existing = new Map(draft.pages.flatMap((page) => allTiles(page).map((tile) => [tile.id, tile] as const)));
    // Keys have no cell: they go back under their clock below. A holder whose keys are not among the entries keeps them.
    const keys = entries.filter(({ tile }) => tile.in !== undefined).map(({ tile }) => tile);
    entries = entries.filter(({ tile }) => tile.in === undefined);
    const returned = new Set(entries.map(({ tile }) => tile.id).filter(Boolean));
    if ([...existing.keys()].some((id) => !returned.has(id))) throw new Error(t("addon.errors.pages.arrangement"));
    const required = Math.max(draft.pages.length, ...entries.map(({ slot }) => Math.floor(slot / cells) + 1));
    if (required > pageLimit(grid)) throw new Error(t("addon.errors.pages.pages_full"));
    while (draft.pages.length < required) draft.pages.push(emptyPage(draft.pages.at(-1)!.topbar));
    // The sections keep their blocks, or take the ones given (a section moved, made, made wider or taken away). The
    // tiles come back from the entries below, at their cells: each is its section's by where it stands.
    if (blocks) for (const page of draft.pages) delete page.sections;
    for (const block of blocks ?? []) {
      const page = draft.pages[block.page];
      if (!page) throw new Error(t("addon.errors.pages.page_missing"));
      (page.sections ??= []).push(sectionOfBlock(block));
    }
    for (const page of draft.pages) page.tiles = [];
    for (const { tile, slot } of entries) {
      if (!Number.isInteger(slot) || slot < 0) throw new Error(t("addon.errors.layout.position"));
      const old = tile.id ? existing.get(tile.id) : undefined, options = tile.options || {};
      if (tile.id && !old) throw new Error(t("addon.errors.pages.tile_missing"));
      const target = /^screen\.page_([1-9][0-9]?)$/.exec(tile.entity);
      let content: PageTile["content"];
      if (target) {
        const page = draft.pages[Number(target[1]) - 1];
        if (!page) throw new Error(t("addon.errors.pages.page_missing"));
        content = old?.content.kind === "navigation" && old.content.target.kind === "home" && entityOf(layout, old) === tile.entity
          ? clone(old.content) : { kind: "navigation", target: { kind: "page", pageId: page.id } };
      } else if (BUILTIN_CARDS.includes(tile.entity)) {
        content = { kind: "builtin", name: tile.entity.slice(7) as BuiltinName };
      } else if (PLUGIN_TILE.test(tile.entity)) {
        const [, plugin, kind] = PLUGIN_TILE.exec(tile.entity)!;
        content = { kind: "plugin", plugin, tile: kind, ...(options.plugin_entity ? { entityId: options.plugin_entity } : {}),
          ...(options.plugin ? { options: clone(options.plugin) } : {}) };
      } else content = { kind: "entity", entityId: tile.entity };
      const size = options.size ?? "single";
      if (!isSize(size)) throw new Error(t("addon.errors.pages.size"));
      const appearance: PageTile["appearance"] = { label: tile.name };
      if (size !== "single") appearance.presentation = size as Size;
      for (const [key, wire] of Object.entries(appearanceKeys)) {
        if (options[wire] !== undefined) Object.assign(appearance, { [key]: clone(options[wire]) });
      }
      const interaction: PageTile["interaction"] = {};
      for (const key of ["tap", "inline", "controls", "action", "guard", "play", "speaker", "shuffle", "repeat", "tilt_open", "presets", "preset_levels"] as const) {
        if (options[key] !== undefined) Object.assign(interaction, { [key]: clone(options[key]) });
      }
      // A key keeps its id: an edit of one key is not a new key.
      const mine = keys.filter((key) => key.in === tile.entity).sort((a, b) => (a.key ?? 0) - (b.key ?? 0));
      const children = mine.length ? mine.map((key) => childOf(key, key.id || instanceId())) : old?.children;
      draft.pages[Math.floor(slot / cells)].tiles.push({ id: old?.id || instanceId(), content, appearance, interaction,
        ...(children?.length ? { children: clone(children) } : {}),
        placement: { row: Math.floor((slot % cells) / grid.columns), column: slot % grid.columns,
          ...dimensions(size as Size, grid) } });
    }
  });
}

/** A section taken away (docs/PAGES.md "Sections"): its tiles stay where they stand, loose, or go with it. */
export function removeSection(layout: PageLayout, grid: PageGrid, id: string, withTiles = false) {
  return changePages(layout, grid, (draft) => {
    const page = draft.pages.find((item) => item.sections?.some((section) => section.id === id));
    const section = page?.sections?.find((item) => item.id === id);
    if (!page || !section) throw new Error(t("addon.errors.pages.fields"));
    if (withTiles) page.tiles = page.tiles.filter((tile) => !inside(tile.placement, section.placement));
    page.sections = page.sections!.filter((item) => item !== section);
  });
}
export function remapLayout(layout: PageLayout, grid: PageGrid) {
  const result = clone(layout), ids = new Map(result.pages.map((page) => [page.id, instanceId()]));
  result.homePageId = ids.get(result.homePageId)!;
  for (const page of result.pages) {
    page.id = ids.get(page.id)!;
    page.topbar = copyBar(page.topbar);
    for (const section of sectionsOf(page)) section.id = instanceId();
    for (const tile of allTiles(page)) {
      tile.id = instanceId();
      for (const child of tile.children || []) child.id = instanceId();
      if (tile.content.kind === "navigation" && tile.content.target.kind === "page") {
        const id = ids.get(tile.content.target.pageId);
        if (!id) throw new Error(t("addon.errors.pages.page_missing"));
        tile.content.target.pageId = id;
      }
    }
  }
  return validatePages(result, grid);
}

export type PageConnection = { tileId: string; from: string; to: string; home: boolean };
export function connections(layout: PageLayout): PageConnection[] {
  return layout.pages.flatMap((page) => allTiles(page).flatMap((tile) => tile.content.kind === "navigation"
    ? [{ tileId: tile.id, from: page.id, to: destination(layout, tile.content.target), home: tile.content.target.kind === "home" }] : []));
}
export function initialPositions(layout: PageLayout): Record<string, { x: number; y: number }> {
  const routes = connections(layout), levels = new Map([[layout.homePageId, 0]]), queue = [layout.homePageId];
  for (let i = 0; i < queue.length; i++) {
    const id = queue[i];
    for (const route of routes.filter((route) => route.from === id)) if (!levels.has(route.to)) {
      levels.set(route.to, levels.get(id)! + 1); queue.push(route.to);
    }
  }
  const orphanRow = Math.max(...levels.values()) + 1, columns = new Map<number, number>();
  return Object.fromEntries([layout.pages.find((page) => page.id === layout.homePageId)!, ...layout.pages.filter((page) => page.id !== layout.homePageId)]
    .map((page) => {
      const y = levels.get(page.id) ?? orphanRow, x = columns.get(y) ?? 0;
      columns.set(y, x + 1);
      return [page.id, { x, y }];
    }));
}

/** Shared top-bar edit while old firmware is connected, still independent copies. */
export function setBarItems(layout: PageLayout, grid: PageGrid, pageId: string, items: HeaderItem[], allPages = false) {
  return changePages(layout, grid, (draft) => {
    for (const page of draft.pages) if (allPages || page.id === pageId) {
      const owned = new Set(page.topbar.trailing.map((item) => item.id));
      page.topbar.trailing = items.map((item) => ({ ...clone(item), id: item.id && owned.has(item.id) ? item.id : instanceId() }));
    }
  });
}
