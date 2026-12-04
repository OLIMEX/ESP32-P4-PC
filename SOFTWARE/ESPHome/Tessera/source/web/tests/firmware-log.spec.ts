// Firmware & USB shows the log of the build it follows first, as tall as the window allows, and the kept logs of older
// builds folded away under it, closed until someone opens them (GitHub #473: the 40 kept logs listed in full pushed the
// live log out of sight).
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it } from "vitest";
import FirmwareView from "../src/components/FirmwareView.vue";
import { t } from "../src/i18n";
import { useInventoryStore } from "../src/stores/inventory";
import type { Inventory } from "../src/types";
import { fakeApi } from "./helpers/fake-api";

const kept = Array.from({ length: 40 }, (_, i) => ({ key: `k${i}`, by: "update", file: "hall.yaml", started: 1_700_000_000 + i, state: "success", size: 10 }));
beforeEach(() => {
  useInventoryStore().inventory = { csrf: "t", connected: true, entities: [], screens: [], builds: {}, line: [] } as unknown as Inventory;
  fakeApi({
    inventory: () => useInventoryStore().inventory,
    "GET firmware": { available: true, ports: [], profiles: [{ file: "hall.yaml" }], logs: Array.from({ length: 300 }, (_, i) => `INFO line ${i}`),
      job: { file: "hall.yaml", action: "install", state: "running", started: 1 } },
    "GET firmware/logs": { logs: kept },
  });
});

describe("Firmware & USB's logs", () => {
  it("shows the build's log first and the 40 kept logs folded under it, closed until opened", async () => {
    const view = mount(FirmwareView, { attachTo: document.body });
    await flushPromises();
    const log = view.find("#firmware-log");
    const folded = view.find("details#firmware-kept-logs");
    expect(log.text()).toContain("INFO line 299");
    expect(log.classes()).toContain("firmware-log");   // the height of the window, app.css
    expect((folded.element as HTMLDetailsElement).open).toBe(false);
    expect(folded.find("summary").text()).toContain(t("editor.firmware.kept_title"));
    expect(folded.find("summary small").text()).toBe("40");
    // The log stands before the folded list in the page.
    expect(log.element.compareDocumentPosition(folded.element) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(folded.findAll(".kept-list li")).toHaveLength(40);
    (folded.element as HTMLDetailsElement).open = true;
    expect((folded.element as HTMLDetailsElement).open).toBe(true);
    view.unmount();
  });

  it("says there is no kept log yet, inside the fold", async () => {
    fakeApi({ inventory: () => useInventoryStore().inventory, "GET firmware": { available: true, ports: [], profiles: [], logs: [] }, "GET firmware/logs": { logs: [] } });
    const view = mount(FirmwareView);
    await flushPromises();
    expect(view.find("#firmware-kept-logs summary small").exists()).toBe(false);
    expect(view.find("#firmware-kept-logs").text()).toContain(t("editor.firmware.kept_none"));
  });
});
