// The library (app 0.4.32): the entities a tile can show, as components/Library.vue lists them. What a search, a kind and
// a room leave, ranked the way Spotlight ranks; grouped by room while browsing, with the screen's own cards and the
// plugins' tiles last; the kinds and rooms the results hold with their counts; and how each entity is named and marked.
// Pure, with the words from the translations.
import { t } from "../i18n";
import { domainInfo, pageTarget } from "./layout";
import { isPluginTile } from "./plugins";
import { matchesQuery, prefixRank } from "./search";
import type { Tile } from "../types";

/** An entity the library offers: Home Assistant's, a card of the screen's own, or a plugin's tile type. */
export type Entry = { id: string; name: string; area?: string; device?: string; state?: string; tile?: boolean; words?: string;
  /** Home Assistant's entity_category: a setting ("config") or a reading for diagnosis ("diagnostic"). */
  category?: "config" | "diagnostic"; /** Hidden in Home Assistant. */ hidden?: boolean };
/** An extra of its device, as Home Assistant's device page puts it apart from the controls: a setting, a reading for
 * diagnosis, or one hidden there. The library lists it after the rest, folded. */
export const isExtra = (e: Entry) => Boolean(e.category || e.hidden);
// The domains to filter on; the label of each is editor.library.filters.<domain>, "" for no filter.
// "plugin" (second, right under All): every plugin's tiles together, which people could not find among the rooms.
export const PLUGIN_FILTER = "plugin";
export const FILTERS = [
  "", PLUGIN_FILTER, "light", "climate", "humidifier", "switch", "binary_sensor", "button", "script", "automation", "fan", "cover", "scene", "vacuum", "sensor",
  "media_player", "camera", "remote", "weather", "number", "select", "person", "timer", "screen", "alarm_control_panel", "lock", "calendar", "todo", "text",
];
// A kind that takes a second domain along: an input helper with its entity, the sun with the weather. Every type of
// the catalogue is a filter or rides along with one (web/tests/catalogue.spec.ts).
export const ALIAS: Record<string, string> = { camera: "image", switch: "input_boolean", number: "input_number", select: "input_select", weather: "sun", button: "input_button", text: "input_text" };
/** How many rows stand on the page at first, and how many more come as the list is scrolled. */
export const ROWS_AT_ONCE = 120;
/** How the library shows what a tile can show (docs/PAGES.md "The library"): on its shelf, every entity as one tile at the
 * size that suits its type best or at one size for all, or as the list of entities. */
export type ShelfView = "best" | "small" | "wide" | "large";
export type LibraryView = ShelfView | "list";
export const LIBRARY_VIEWS: LibraryView[] = ["best", "small", "wide", "large", "list"];

/** How many tiles each entity has on the screen. */
export function tileCounts(tiles: readonly Tile[]) {
  const counts = new Map<string, number>();
  for (const tile of tiles) counts.set(tile.entity, (counts.get(tile.entity) || 0) + 1);
  return counts;
}
/** Its mark: how often it is on the screen (×2), there once (✓), or to add (+). */
export const markOf = (id: string, counts: Map<string, number>) => (counts.get(id) || 0) > 1 ? `×${counts.get(id)}` : counts.has(id) ? "✓" : "+";
/** Whether an entity is of a kind, the kind's second domain included; every entity for no kind. */
export const inDomain = (id: string, filter: string) => !filter || (filter === PLUGIN_FILTER ? isPluginTile(id)
  : !isPluginTile(id) && (id.startsWith(filter + ".") || ALIAS[filter] === id.split(".")[0]));

export type LibraryFilter = {
  /** What is typed, in lower case. */
  query: string;
  /** The Go to page tiles offered: those of the pages there are and the next one. */
  pages: number;
  /** The board draws pictures: camera and image tiles, and the map tile. */
  pictures: boolean;
  /** The board draws the template tile (module text_card); left out, it does not. */
  textTiles?: boolean;
  /** The board has the module call; left out, it does not. */
  callTiles?: boolean;
  /** The screen's board has the to-do card (boards.json `modules` has todo): to-do lists are offered there only. */
  todoLists?: boolean;
  /** Leave out what is on the screen already. */
  hidePlaced: boolean;
  /** How many tiles each entity has on the screen. */
  counts: Map<string, number>;
};
/** What the search and the hide switch leave over: the rooms are counted off this, the kinds off it narrowed to the room. */
export function libraryBase(entries: readonly Entry[], filter: LibraryFilter) {
  const kinds = new Map<string, string>();
  return entries.filter((e) => e.tile !== false && pageTarget(e.id) <= filter.pages &&
    (filter.pictures || (!["camera", "image"].includes(e.id.split(".")[0]) && e.id !== "screen.map")) &&
    (filter.textTiles || e.id !== "screen.text") &&
    (filter.callTiles || e.id !== "screen.call") &&
    (filter.todoLists || !e.id.startsWith("todo.")) &&
    (!filter.hidePlaced || !filter.counts.has(e.id)) && matchesQuery(filter.query, e.name, e.id, e.device, e.area, e.words, filter.query && kindWords(e.id, kinds)));
}
// What an entity is in the words of the editor's language ("Lampen", "Klimaat"), so "kitchen lamp" finds a lamp that is
// called Ceiling. Asked once per domain in a search.
function kindWords(id: string, kinds: Map<string, string>) {
  if (isPluginTile(id)) return "";
  const domain = id.split(".")[0];
  let words = kinds.get(domain);
  if (words === undefined) kinds.set(domain, words = [domainInfo(id)[0], ...FILTERS.filter((kind) => kind && inDomain(id, kind)).map((kind) => t(`editor.library.filters.${kind}`))].join(" "));
  return words;
}
/** What a kind leaves of the room's entries: ranked by the search as Spotlight ranks (a name that starts with it first,
 * then one with a word that does), in Home Assistant's order without one. */
export function libraryMatches(pool: readonly Entry[], kind: string, query: string) {
  const found = pool.filter((e) => inDomain(e.id, kind));
  return query ? [...found].sort((a, b) => prefixRank(a.name, query) - prefixRank(b.name, query) || Number(isExtra(a)) - Number(isExtra(b))) : found;
}
const PLUGINS = "\u0002plugins", SCREEN = "\u0001screen", NONE = "\u0000none";
/** The entities under their room while browsing: the screen's own cards first, the plugins' tiles last; a search or a
 * room is one list. */
export function libraryGroups(list: readonly Entry[], grouped: boolean) {
  if (!grouped) return [{ key: "", title: "", entities: [...list] }];
  const byRoom = new Map<string, Entry[]>();
  for (const e of list) {
    const key = isPluginTile(e.id) ? PLUGINS : e.id.startsWith("screen.") ? SCREEN : e.area || NONE;
    const room = byRoom.get(key);
    if (room) room.push(e);
    else byRoom.set(key, [e]);
  }
  const order = (key: string) => key === SCREEN ? -1 : key === PLUGINS ? 3 : key === NONE ? 1 : 0;
  // In a room its extras come last, so the window of the list reaches them after the rest.
  const extrasLast = (list: Entry[]) => [...list.filter((e) => !isExtra(e)), ...list.filter(isExtra)];
  return [...byRoom.keys()].sort((a, b) => order(a) - order(b) || a.localeCompare(b)).map((key) => ({
    key, entities: extrasLast(byRoom.get(key)!),
    title: key === PLUGINS ? t("editor.library.plugins") : key === SCREEN ? t("editor.library.filters.screen") : key === NONE ? t("editor.library.no_room") : key,
  }));
}
/** The first `rows` entities of the groups, for the page: the list grows as it is scrolled. A group that has begun says
 * how many it holds in all (`count`), so a room's number is the room's and not what has come so far. */
export function libraryWindow<G extends { entities: Entry[] }>(groups: readonly G[], rows: number) {
  let left = rows;
  return groups.flatMap((group) => {
    const entities = group.entities.slice(0, Math.max(0, left));
    left -= entities.length;
    return entities.length ? [{ ...group, entities, count: group.entities.length }] : [];
  });
}
/** The kinds the results hold, each with its count; the chosen one stays even when nothing matches it any more, otherwise
 * an empty list would have nothing to explain it. */
export function kindCounts(pool: readonly Entry[], chosen: string) {
  const counts = new Map<string, number>();
  for (const e of pool) for (const d of FILTERS) if (d && inDomain(e.id, d)) counts.set(d, (counts.get(d) || 0) + 1);
  return FILTERS.filter((d) => !d || d === chosen || counts.has(d)).map((d) => [d, d ? counts.get(d) || 0 : pool.length] as [string, number]);
}
/** The rooms the results hold with their counts, in order; the chosen one stays. */
export function roomCounts(base: readonly Entry[], chosen: string) {
  const counts = new Map<string, number>();
  for (const e of base) if (e.area) counts.set(e.area, (counts.get(e.area) || 0) + 1);
  if (chosen && !counts.has(chosen)) counts.set(chosen, 0);
  return [...counts.entries()].sort(([a], [b]) => a.localeCompare(b));
}
/** The avatar's tone at a glance: lit for on, grey for an entity Home Assistant can't reach. */
export function entryTone(e: { id: string; state?: string }) {
  const domain = e.id.split(".")[0];
  if (e.state === "unavailable" || e.state === "unknown") return "gone";
  if (["light", "switch", "input_boolean", "automation", "remote", "fan", "humidifier", "calendar"].includes(domain) && e.state === "on") return "on";
  return "";
}
/** The name without its device's name in front, the way Home Assistant shows an entity on its device's card:
 * "Bedroom screen Night mode" is "Night mode" under "Bedroom screen". A name that is only the device's stays whole. */
export function shortName(e: Entry) {
  const device = e.device?.trim();
  if (!device || !e.name.toLocaleLowerCase().startsWith(device.toLocaleLowerCase() + " ")) return e.name;
  const rest = e.name.slice(device.length).trim();
  return rest.charAt(0).toLocaleUpperCase() + rest.slice(1);
}
/** Under the name: a plugin's tile its plugin, the device it was shortened by, else what it is, and its room where the list
 * doesn't already stand under it. */
export const entryDetail = (e: Entry, grouped: boolean, plugin: string) => isPluginTile(e.id) ? plugin : e.id.startsWith("screen.") ? ""
  : [shortName(e) !== e.name ? e.device : domainInfo(e.id)[0], grouped ? "" : e.area].filter(Boolean).join(" · ");
