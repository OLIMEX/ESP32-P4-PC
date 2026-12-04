// A sensor's meter on the mockup (TileMeter.vue): the firmware's plan of the card (model/meter.ts meterPlan) drawn as
// the screen paints it, in each look: the ring with its track, its value's arc and the icon's disc, the ruler's marks
// and pointer, the bar's cells, and the plan's words at their faces' sizes.
import { flushPromises, mount } from "@vue/test-utils";
import { readFileSync } from "node:fs";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { loadLayout, screenFixture } from "./helpers/fixtures";
import TileMeter from "../src/components/tile/TileMeter.vue";
import type { TileCardView } from "../src/composables/useTileCard";
import { useInventoryStore } from "../src/stores/inventory";
import { useScreenStore } from "../src/stores/screen";
import type { Inventory } from "../src/types";

const SHAPES = JSON.parse(readFileSync("../screen_manager/app/boards.json", "utf8"));
const ROOM = { width: 200, height: 120 };

function open() {
  vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new Error("offline"))));
  // The meter's box has this room.
  vi.stubGlobal("ResizeObserver", class {
    constructor(private callback: (entries: unknown[]) => void) {}
    observe(target: Element) { this.callback([{ target, contentRect: ROOM }]); }
    unobserve() {}
    disconnect() {}
  });
  useInventoryStore().inventory = {
    csrf: "t", connected: true,
    screens: [{ id: "living", name: "Living room", online: true, firmware: "0.68.0", board: "guition",
      shape: { width: 480, height: 480, columns: 2, rows: 3, dpi: SHAPES.guition.dpi, fonts: SHAPES.guition.fonts, catalog: SHAPES.guition.catalog },
      layout: { title: "Living room", tiles: [] } } as any].map(screenFixture),
    entities: [{ id: "sensor.co2", name: "Office CO2", state: "1184", area: "Office" }],
    builtin: [],
    icons: { groups: [], weather: {}, sun: {}, defaults: { sensor: "F0029" }, fallback: "F0029", builtin: {}, controls: {} },
    backgrounds: { auto: { label: "Default" } },
    controls: {},
  } as unknown as Inventory;
  useScreenStore().selected = "living";
  loadLayout({ title: "Living room", tiles: [] });
}
// What the meter reads of its card (useTileCard): the tile, what Home Assistant reports and the words the tile writes.
const cardOf = (meter: string) => ({
  tile: { entity: "sensor.co2", name: "Office CO2", slot: 0, options: { display: "meter", meter, min: 400, max: 1600, size: "wide" } },
  gone: false, current: { state: "1184", a: { unit_of_measurement: "ppm" } }, glassScale: 1, palette: { accent: "#2196f3" },
  texts: { value: "1184", status: "1184 ppm", name: "Office CO2" }, icon: "F0029",
}) as unknown as TileCardView;
const meterOf = async (meter: string) => { const view = mount(TileMeter, { props: { card: cardOf(meter) } }); await flushPromises(); return view; };

describe("a meter on the mockup", () => {
  beforeEach(open);

  it("draws the ring: its track and arc, the icon in its disc, the value and the name beside it", async () => {
    const card = await meterOf("ring");
    const face = card.get(".meter-face");
    expect(face.findAll("path")).toHaveLength(2);
    expect(face.find("circle").exists()).toBe(true);
    expect(face.find(".meter-icon").exists()).toBe(true);
    const words = face.findAll(".mv, .mn").map((w) => w.text());
    expect(words.join(" ")).toContain("1184");
    expect(words).toContain("Office CO2");
  });

  it("draws the tape: both ends and the steps between as marks, and the pointer on its rim", async () => {
    const card = await meterOf("tape");
    const rects = card.get(".meter-face").findAll("rect");
    // The marks of 400 to 1600, then the pointer's rim and the pointer.
    expect(rects.length).toBeGreaterThan(4);
    expect(card.get(".meter-face").text()).toContain("OFFICE CO2");
  });

  it("draws the bar: its cells lit up to the value", async () => {
    const card = await meterOf("bar");
    const fills = card.get(".meter-face").findAll("rect").map((r) => r.attributes("fill"));
    expect(fills.length).toBeGreaterThanOrEqual(10);
    // 1184 of 400 to 1600: lit cells in one colour, the rest a tint of it.
    expect(new Set(fills).size).toBe(2);
  });
});
