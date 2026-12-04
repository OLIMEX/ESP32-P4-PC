// A plugin option's text or number box keeps what is being typed (GitHub #493): the inspector is drawn again whenever
// the states refresh, and that drawing must not put the stored value over the typing before the box is left.
import { mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PluginOptions from "../src/components/PluginOptions.vue";
import type { Plugin, PluginTileOption } from "../src/model/plugins";

const stop: PluginTileOption = { id: "stop", kind: "text", label: { en: "Stop code" } } as PluginTileOption;
const limit: PluginTileOption = { id: "limit", kind: "number", label: { en: "Limit" }, min: 1, max: 500, optional: true };
const plugin = { id: "ov", name: { en: "Departures" }, icon: "F0A66", tiles: [{ id: "next", name: { en: "Next" }, options: [stop, limit] }] } as unknown as Plugin;

describe("a plugin option's box while someone types", () => {
  beforeEach(() => { vi.stubGlobal("fetch", vi.fn(() => Promise.reject(new Error("offline")))); });

  const rows = (values: Record<string, unknown>) =>
    mount(PluginOptions, { attachTo: document.body, props: { plugin, options: [stop, limit], values: values as never } });

  it("keeps the typed text over a redraw with the old stored value, and saves it on change", async () => {
    const shown = rows({ stop: "" });
    const box = shown.get<HTMLInputElement>("#plugin-option-stop");
    box.element.value = "3100";
    await box.trigger("input");
    // The states refresh: the same stored value, handed down again.
    await shown.setProps({ values: { stop: "" } as never });
    expect(box.element.value).toBe("3100");
    expect(shown.emitted("change")).toBeUndefined();
    await box.trigger("change");
    expect(shown.emitted("change")?.[0]).toEqual([stop, "3100"]);
    await shown.setProps({ values: { stop: "3100" } as never });
    await box.trigger("blur");
    expect(box.element.value).toBe("3100");
  });

  it("shows what the tile has once the box is left", async () => {
    const shown = rows({ stop: "old" });
    const box = shown.get<HTMLInputElement>("#plugin-option-stop");
    box.element.value = "new";
    await box.trigger("input");
    await box.trigger("blur");
    expect(box.element.value).toBe("old");
  });

  it("keeps a typed number over a redraw too, and saves it within the option's range", async () => {
    const shown = rows({});
    const box = shown.get<HTMLInputElement>("#plugin-option-limit");
    box.element.value = "12";
    await box.trigger("input");
    await shown.setProps({ values: {} as never });
    expect(box.element.value).toBe("12");
    box.element.value = "1200";
    await box.trigger("input");
    await box.trigger("change");
    expect(shown.emitted("change")?.[0]).toEqual([limit, 500]);
    expect(box.element.value).toBe("500");
  });
});
