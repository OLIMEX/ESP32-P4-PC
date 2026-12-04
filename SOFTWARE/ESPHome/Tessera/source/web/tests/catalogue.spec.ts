// The editor's tile catalogue answers as the add-on's (app 0.4.32): tests/fixtures/catalogue-conformance.json holds what
// screen_manager/app/catalogue.py answers for every type with controls, size, choice, entity and screen.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { bits, controlKeys, DOMAINS, drawable, ofType, resolveControls, roomless } from "../src/model/catalogue";
import { domains, inlineControlKind, SLIDER_DOMAINS } from "../src/model/layout";
import { availableControl } from "../src/model/tall-controls";
import { ALIAS, FILTERS } from "../src/model/library";

const cases = JSON.parse(readFileSync(resolve(process.cwd(), "../tests/fixtures/catalogue-conformance.json"), "utf8")).cases as any[];

describe("the tile catalogue in the editor", () => {
  it("has a sign with its colours and a place in the library for every type of the catalogue", () => {
    // The two tables of the editor that are written by hand per type (docs/CATALOGUE.md, "What a new type touches"):
    // a type added to catalogue/ without them shows as a grey square and cannot be filtered on.
    const types = [...DOMAINS];
    expect(types.filter((type) => !domains[type])).toEqual([]);
    expect(Object.keys(domains).filter((type) => !DOMAINS.has(type))).toEqual([]);
    const filtered = new Set<string>([...FILTERS, ...Object.values(ALIAS)]);
    expect(types.filter((type) => !filtered.has(type))).toEqual([]);
  });
  it("draws on every card what the add-on sends it", () => {
    const wrong = cases.filter((c) => c.kind === "resolve" && resolveControls(c.tile) !== c.expect)
      .map((c) => `${c.tile.entity} ${JSON.stringify(c.tile.options)}: ${resolveControls(c.tile)} instead of ${c.expect}`);
    expect(wrong.slice(0, 8)).toEqual([]);
    expect(cases.filter((c) => c.kind === "resolve").length).toBeGreaterThan(500);
  });
  it("gives every screen what the add-on gives it", () => {
    const wrong = cases.filter((c) => c.kind === "drawable" && drawable(c.domain, c.key, c.attributes, c.features === null ? null : new Set(c.features)) !== c.expect)
      .map((c) => `${c.domain} ${c.key} ${JSON.stringify(c.attributes)} ${JSON.stringify(c.features)}: not ${c.expect}`);
    expect(wrong.slice(0, 8)).toEqual([]);
  });
  it("cuts a control the screen lays out by its room as the add-on does for an older screen", () => {
    const wrong = cases.filter((c) => c.kind === "roomless" && roomless(c.domain, c.key, c.size) !== c.expect)
      .map((c) => `${c.domain} ${c.key} ${c.size}: ${roomless(c.domain, c.key, c.size)} instead of ${c.expect}`);
    expect(wrong.slice(0, 8)).toEqual([]);
    expect(cases.filter((c) => c.kind === "roomless").length).toBeGreaterThan(40);
  });
  it("draws a type's controls and its small slider where its catalogue file names them", () => {
    // availableControl and inlineControlKind ask the catalogue (controlKeys, inlineKind) as tile_controls::panel_available
    // and inline_kind ask tile_catalogue.h (tests/test_catalogue_controls.cpp): a list of types written by hand beside it
    // fails here as soon as the two differ. Every type against every control any type has, on an entity that can do all.
    const capable = { supported_features: 0xffffffff };
    const kinds = ["toggle", "run", "slider", "stepper", "speed", "position", "volume", "setpoint", "setpoint_mode", "brightness",
      "volume_playback", "map", "rooms", "routines", "map_rooms"];
    const wrong: string[] = [];
    for (const domain of DOMAINS) {
      if (domain === "screen") continue;
      for (const kind of kinds) {
        const listed = controlKeys(domain).includes(kind), drawn = availableControl(domain, kind, "on", capable) === kind;
        if (listed !== drawn) wrong.push(`${domain} ${kind}: drawn ${drawn}, catalogue ${listed}`);
      }
      const slider = ofType(domain)?.inline?.control ?? "";
      if (inlineControlKind(domain) !== slider) wrong.push(`${domain}: small slider ${inlineControlKind(domain)}, catalogue ${slider}`);
      if (slider && !(controlKeys(domain).includes(slider) && availableControl(domain, slider, "on", capable))) wrong.push(`${domain}: small slider ${slider} is no control of it`);
      if (SLIDER_DOMAINS.includes(domain) !== Boolean(slider)) wrong.push(`${domain}: offered a small slider ${SLIDER_DOMAINS.includes(domain)}`);
    }
    expect(wrong).toEqual([]);
    expect(SLIDER_DOMAINS.length).toBeGreaterThan(3);
  });
  it("names Home Assistant's feature bits as its source does", () => {
    expect(bits("climate", "TARGET_TEMPERATURE", "TARGET_TEMPERATURE_RANGE")).toBe(3);
    expect(bits("cover", "SET_POSITION")).toBe(4);
    expect(bits("media_player", "VOLUME_SET", "VOLUME_MUTE")).toBe(12);
  });
});
