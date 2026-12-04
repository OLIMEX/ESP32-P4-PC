// The tile catalogue in the editor (app 0.4.32): what a tile of each entity type can do, read from catalogue.json, which
// tools/generate_catalogue.py writes from catalogue/*.yaml (docs/CATALOGUE.md). The same answers as the add-on's
// screen_manager/app/catalogue.py, function for function; tests/fixtures/catalogue-conformance.json holds cases both
// must answer alike. What an entity may do at all comes from the add-on (api/capabilities, catalogue.offers there, which
// asks Home Assistant); this module answers what a card of a size draws and what a screen gets.
import data from "./catalogue.json";
import { spanOf } from "./sizes";

// `device`: what the entity's device must have (a vacuum's map, its routines); the add-on finds it there and answers it in
// the entity's capabilities, so the editor reads it from those.
type Needs = { actions?: { action: string; field?: string }[]; features?: string[]; attributes?: string[]; history?: string; unless?: Needs; device?: string[] };
type Screen = { firmware?: string; feature?: string; pictures?: boolean; else?: string };
type Option = { key: string; needs?: Needs; screen?: Screen; sizes?: { full: boolean }; wide?: boolean; rows?: number; of?: string[];
  one_row?: string; fallback?: string; range?: { when?: Needs; screen?: Screen }; room?: Screen };
// What one tile of a type keeps in the memory inside a screen's chip (firmware 0.34.0+, model/memory.ts).
export type TypeMemory = { bytes: number; extras: boolean };
type Type = { firmware: string | null; key: boolean; memory: TypeMemory; cards?: Record<string, TypeMemory>; features: Record<string, number>; actions: Record<string, string[][]>;
  displays: Option[]; controls: Option[]; inline: (Option & { control: string }) | null; toggle: Needs | null; taps: string[]; guards: string[]; tilt_open?: string[]; send_after?: string[]; picture: Record<string, unknown[]> | null;
  map: { framing: string[]; distance: string[]; overlay: string[]; follow: string[]; markers: string[]; names: string[];
    zones: string[]; streets: string[]; look: string[]; with: string[]; max: number } | null; favorite?: Option[]; energy?: { flow: string[] }; grow?: string[]; showcase?: string; shelf?: "single" | "wide" | "square" };
type Attributes = Record<string, any>;

export const TYPES = data.domains as unknown as Record<string, Type>;
export const TILE = data.tile as { taps: string[]; sizes: string[]; history_hours: number[]; memory: { action: number; line: number; page: number; bar_text: number; section: number } };
export const DOMAINS = new Set(Object.keys(TYPES));

export const ofType = (domain: string): Type | undefined => TYPES[domain];
export const controlKeys = (domain: string) => (TYPES[domain]?.controls ?? []).map((item) => item.key);
export const displayKeys = (domain: string) => (TYPES[domain]?.displays ?? []).map((item) => item.key);
/** Which of its controls the small slider beside a tile's name is (catalogue `inline: {control}`), '' for a type without
 * one (tile_controls::inline_kind). */
export const inlineKind = (domain: string) => TYPES[domain]?.inline?.control ?? "";
/** What a tile that grows suggests first, the richest first (catalogue `grow`), then the type's other sets in its order. */
export const growOrder = (domain: string) => [...new Set([...(TYPES[domain]?.grow ?? []), ...controlKeys(domain)])];
/** The face the library's Tiles view shows a tile of this type in from two cells up (catalogue `showcase`), if any. */
export const showcaseOf = (domain: string) => TYPES[domain]?.showcase;
/** The size the library's shelf shows a tile of this type at, the one that suits it best (catalogue `shelf`), if it names one. */
export const shelfOf = (domain: string) => TYPES[domain]?.shelf;
/** The parts of a control set: a pair's two, any other its own, none none. */
export const controlParts = (domain: string, key: string | null | undefined): string[] =>
  !key || key === "none" ? [] : controlOption(domain, key)?.of ?? [key];
export const controlOption = (domain: string, key: string | null | undefined) => TYPES[domain]?.controls.find((item) => item.key === key);
export const displayOption = (domain: string, key: string | null | undefined) => TYPES[domain]?.displays.find((item) => item.key === key);
/** A display that needs a card of two columns or more (`wide`: a forecast by day or by hour, the sun's path). */
export const wideDisplay = (domain: string, key: unknown) => Boolean(displayOption(domain, typeof key === "string" ? key : null)?.wide);
/** Home Assistant's feature bits of a type by their names (catalogue/_ha.json, from its source), joined. */
export const bits = (domain: string, ...names: string[]) => names.reduce((sum, name) => sum | (TYPES[domain]?.features[name] ?? 0), 0);

/** Any of these features where Home Assistant reports the entity's; `strict` (a condition) only on what it reports. */
export function featuresHold(domain: string, names: string[] | undefined, attributes: Attributes, strict = false) {
  const flags = attributes.supported_features;
  if (!names?.length) return true;
  if (typeof flags !== "number") return !strict;
  return names.some((name) => flags & (TYPES[domain]?.features[name] ?? 0));
}
function holdsStrictly(domain: string, needs: Needs, attributes: Attributes) {
  const flags = attributes.supported_features, features = TYPES[domain]?.features ?? {};
  if (needs.features?.length && !(typeof flags === "number" && needs.features.every((name) => flags & (features[name] ?? 0)))) return false;
  return (needs.attributes ?? []).every((name) => attributes[name] != null);
}
/** A variant's `when`: its features reported, its attributes present, and not its `unless`. */
export function condition(domain: string, when: Needs | undefined, attributes: Attributes) {
  if (!when) return true;
  if (!featuresHold(domain, when.features, attributes, true)) return false;
  if ((when.attributes ?? []).some((name) => attributes[name] == null)) return false;
  return !(when.unless && holdsStrictly(domain, when.unless, attributes));
}
/** Whether a screen meets `screen`; what is not known (null) is not held against it. */
/** Every feature a screen's hello may name that an option of the catalogue asks for (`screen: {feature}`). */
export function screenFeatures() {
  const found = new Set<string>();
  for (const type of Object.values(TYPES))
    for (const item of [...(type.controls ?? []), ...(type.displays ?? [])])
      for (const screen of [item.screen, item.range?.screen, item.room]) if (screen?.feature) found.add(screen.feature);
  return found;
}
/** The features of the catalogue a screen draws, as drawable takes them: none on firmware without a thermostat's range;
 * every one but the larger vacuum tile on a board without the vacuum card's module, and but a light's presets on one
 * without the light_presets module; else all (null). */
export function featuresOf(screen: { rangeless?: boolean; vacuumTile?: boolean; lightPresets?: boolean }): Set<string> | null {
  if (screen.rangeless) return new Set<string>();
  if (screen.vacuumTile !== false && screen.lightPresets !== false) return null;
  const all = screenFeatures();
  if (screen.vacuumTile === false) all.delete("vacuum_tile");
  if (screen.lightPresets === false) all.delete("light_presets");
  return all;
}
export function screenHolds(requirement: Screen | undefined, features: Set<string> | null = null) {
  return !requirement?.feature || features === null || features.has(requirement.feature);
}

/** Rows a size is high on the card: tall and square two, a span its own, the rest one. */
const sizeRows = (size: unknown) => spanOf(size)?.rows ?? (size === "tall" || size === "square" ? 2 : 1);

/** Whether a card is one cell (catalogue.one_cell): the single size, or a span of one column and one row. */
export const oneCell = (size: unknown) => size === undefined || size === null || size === "" || size === "single"
  || (spanOf(size)?.columns === 1 && spanOf(size)?.rows === 1);

/** The control set a card draws, or null (catalogue.resolve_controls): the chosen one or its type's default, and on a
 * card one row high what fits there (`one_row`). A control the screen lays out by its room (`room`, firmware 0.57.0)
 * stays whole on any card, a card of one cell included where it was chosen. */
export function resolveControls(tile: { entity: string; options?: Record<string, any> }): string | null {
  const o = tile.options || {}, domain = tile.entity.split(".")[0], keys = controlKeys(domain), size = o.size, span = spanOf(size);
  if (!keys.length || !["standard", "cover"].includes(o.display ?? "standard") || o.inline === "slider") return null;
  if (oneCell(size)) {
    const choice: string = o.controls ?? "none";
    return choice !== "none" && controlOption(domain, choice)?.room ? choice : null;
  }
  if (!["wide", "tall", "square", "full"].includes(size) && !span) return null;
  const fallback = ["tall", "full"].includes(size) || span?.columns === 1 ? "none" : keys[0];
  let choice: string = o.controls ?? fallback;
  const item = controlOption(domain, choice);
  if (item?.one_row && !item.room && sizeRows(size) === 1 && size !== "full") choice = item.one_row;
  return choice === "none" ? null : choice;
}

/** Whether a type's controls are laid out by the screen's room (`room`): they may be chosen on a card of one cell. */
export const roomControls = (domain: string) => (TYPES[domain]?.controls ?? []).some((item: Option) => Boolean(item.room));

/** What a screen without `room`'s feature draws of a control resolveControls kept whole (catalogue.roomless): nothing on
 * a card of one cell, the `one_row` part on a card one row high, the control itself elsewhere. */
export function roomless(domain: string, key: string, size: unknown): string {
  const item = controlOption(domain, key);
  if (!item?.room) return key;
  if (oneCell(size)) return "none";
  if (item.one_row && sizeRows(size) === 1 && size !== "full") return item.one_row;
  return key;
}

/** The control a screen draws for this entity in place of `key` (catalogue.drawable): the type's `fallback` where the
 * entity does not meet its features, the range's `else` where the screen draws no range, and of a pair what is left.
 * `features`: the screen's hello list (null: not known, drawn as chosen). */
export function drawable(domain: string, key: string, attributes: Attributes, features: Set<string> | null): string {
  const item = controlOption(domain, key);
  if (!item) return key;
  // A set a screen draws once it says so in its hello (a player's volume over its keys, media_rows): another before then.
  if (item.screen?.feature && item.screen.else !== undefined && !screenHolds(item.screen, features))
    return item.screen.else === "none" ? "none" : drawable(domain, item.screen.else, attributes, features);
  if (item.of) {
    const parts = item.of.map((part) => drawable(domain, part, attributes, features));
    if (parts.every((part, i) => part === item.of![i])) return key;
    const kept = item.of.filter((part, i) => parts[i] === part);
    return kept.length === 1 ? kept[0] : kept.length === 0 ? "none" : key;
  }
  if (!featuresHold(domain, item.needs?.features, attributes)) return item.fallback ?? "none";
  if (item.range && condition(domain, item.range.when, attributes) && !screenHolds(item.range.screen, features))
    return item.range.screen?.else ?? "none";
  return key;
}

/** Whether a card of this size has room for an option: a second row where it asks one (the mode keys, the slats), two
 * columns for a wide display, not the whole page where it may not stand there. */
export function fits(item: Option | undefined, size: unknown, columns = 2) {
  if (!item) return true;
  // A control the screen lays out by its room stands on any card (firmware 0.57.0); the screen draws what fits.
  if (item.room) return !(item.sizes && item.sizes.full === false && size === "full");
  if (item.rows && item.rows > 1 && sizeRows(size) < item.rows && size !== "full") return false;
  if (item.wide && !(size === "wide" || size === "square" || size === "full" || (spanOf(size)?.columns ?? 1) > 1) && columns > 1) return false;
  if (item.sizes && item.sizes.full === false && size === "full") return false;
  return true;
}

/** The taps a tile of this type may have: every tile's, and its own (an automation's run). */
export const taps = (domain: string) => [...TILE.taps, ...(TYPES[domain]?.taps ?? [])];
