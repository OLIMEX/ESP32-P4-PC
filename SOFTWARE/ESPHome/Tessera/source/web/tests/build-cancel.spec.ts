// A person cancels a build (GitHub #499): the cross on a build's row in the head's list (BuildList), the key under a
// screen's build (BuildLog) and the one in Firmware & USB ask first, then POST api/firmware/builds/{id}/cancel. The fold
// of Firmware & USB's kept logs is firmware-log.spec.ts.
import { flushPromises, mount } from "@vue/test-utils";
import { beforeEach, describe, expect, it } from "vitest";
import BuildList from "../src/components/BuildList.vue";
import BuildLog from "../src/components/BuildLog.vue";
import FirmwareView from "../src/components/FirmwareView.vue";
import { t } from "../src/i18n";
import { stepsOf } from "../src/model/build-steps";
import { useBuildsStore } from "../src/stores/builds";
import { useInventoryStore } from "../src/stores/inventory";
import { useUiStore } from "../src/stores/ui";
import type { Inventory, Screen } from "../src/types";
import { answerDialogs } from "./helpers/dialogs";
import { fakeApi, failure } from "./helpers/fake-api";
import { screenFixture } from "./helpers/fixtures";

const screen = (id: string, name: string) => screenFixture({ id, name, online: true, firmware: "0.53.0", layout: { title: name, tiles: [] } } as unknown as Screen);
function addon() {
  useInventoryStore().inventory = {
    csrf: "t", connected: true, entities: [], screens: [screen("living", "Living room"), screen("hall", "Hall")],
    builds: { living: { id: 7, by: "plugins", state: "running", stage: "compile", file: "living.yaml" }, hall: { id: 8, by: "update", state: "queued", place: 1, file: "hall.yaml" } },
    line: [{ id: 7, by: "plugins", file: "living.yaml", action: "install", state: "running", asked: 1, started: 1, finished: null },
      { id: 8, by: "update", file: "hall.yaml", action: "install", state: "queued", asked: 2, started: null, finished: null, place: 1 }],
  } as unknown as Inventory;
}
let api: ReturnType<typeof fakeApi>;
beforeEach(() => {
  addon();
  api = fakeApi({
    "POST firmware/builds/:id/cancel": (request) => ({ id: Number(request.params.id), state: "cancelled" }),
    inventory: () => useInventoryStore().inventory,
    "GET firmware": { available: true, ports: [], profiles: [{ file: "living.yaml" }], logs: Array.from({ length: 300 }, (_, i) => `INFO line ${i}`),
      job: { file: "living.yaml", action: "install", state: "running", started: 1 } },
    "GET firmware/logs": { logs: [{ key: "k0", by: "update", file: "hall.yaml", started: 1_700_000_000, state: "cancelled", size: 10 }] },
  });
});

describe("cancelling a build", () => {
  it("asks first on its row in the head's list, in red, and a no cancels nothing", async () => {
    const list = mount(BuildList);
    const cross = list.find('.builds-item[data-screen="living"] [data-action="cancel"]');
    expect(cross.attributes("aria-label")).toBe(t("editor.build.cancel.label", { name: "Living room" }));
    const asked = answerDialogs(false);
    await cross.trigger("click");
    await flushPromises();
    expect(asked).toEqual([{ kind: "confirm", message: t("editor.build.cancel.confirm_running", { name: "Living room" }), confirm: t("editor.build.cancel.go"), danger: true }]);
    expect(api.count("POST firmware/builds/:id/cancel")).toBe(0);
  });

  it("cancels a build that waits and one that runs after a yes, and says so", async () => {
    const asked = answerDialogs(true);
    const list = mount(BuildList);
    await list.find('.builds-item[data-screen="hall"] [data-action="cancel"]').trigger("click");
    await flushPromises();
    expect(asked[0]).toMatchObject({ message: t("editor.build.cancel.confirm_waiting", { name: "Hall" }) });
    await list.find('.builds-item[data-screen="living"] [data-action="cancel"]').trigger("click");
    await flushPromises();
    expect(api.asked("POST firmware/builds/:id/cancel").map((call) => call.path)).toEqual(["firmware/builds/8/cancel", "firmware/builds/7/cancel"]);
    expect(useUiStore().notice?.message).toBe(t("editor.build.cancel.done", { name: "Living room" }));
    // Opening the row is still the row's own click.
    expect(list.emitted("done")).toBeUndefined();
  });

  it("is offered under a screen's build too (a plugin install, the reporter's case), and says why when it cannot", async () => {
    api.on("POST firmware/builds/:id/cancel", failure(400, "This build has already ended."));
    answerDialogs(true);
    const log = mount(BuildLog, { props: { screen: useInventoryStore().inventory.screens[0] } });
    await log.find('[data-action="cancel"]').trigger("click");
    await flushPromises();
    expect(api.asked("POST firmware/builds/:id/cancel").map((call) => call.path)).toEqual(["firmware/builds/7/cancel"]);
    expect(useUiStore().notice?.message).toBe("This build has already ended.");
  });

  it("is offered nowhere once the build ended, and its steps say nothing failed", () => {
    const builds = useBuildsStore();
    expect(builds.canCancel({ id: 7, state: "cancelled" })).toBe(false);
    expect(builds.canCancel({ id: 7, state: "running" })).toBe(true);
    expect(stepsOf({ id: 7, by: "plugins", file: "living.yaml", action: "install", state: "cancelled", asked: 1, started: 1, finished: 2, stage: "compile" })
      .map((step) => step.state)).toEqual(["done", "skipped", "skipped", "skipped"]);
  });
});

describe("Firmware & USB", () => {
  it("names a cancelled build's kept log so", async () => {
    const view = mount(FirmwareView);
    await flushPromises();
    expect(view.find("#firmware-kept-logs .kept-list li.cancelled .kept-state").text()).toBe(t("editor.firmware.kept_state.cancelled"));
  });

  it("cancels the build that runs from beside its keys", async () => {
    answerDialogs(true);
    const view = mount(FirmwareView);
    await flushPromises();
    await view.find("#firmware-cancel").trigger("click");
    await flushPromises();
    expect(api.asked("POST firmware/builds/:id/cancel").map((call) => call.path)).toEqual(["firmware/builds/7/cancel"]);
  });
});
