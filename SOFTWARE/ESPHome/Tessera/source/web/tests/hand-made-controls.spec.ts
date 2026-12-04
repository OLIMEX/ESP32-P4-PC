// The editor's controls are Reka UI (AGENTS.md, docs/PAGES.md "Menus, lists to pick from and switches"): a value from a
// short fixed list is a UiSelect, anything picked from the user's own Home Assistant a UiPicker, and a part Reka has is
// never built by hand. These places still are: a native <select>, or a list made by hand with its own search field and
// arrow keys (role="listbox", "combobox" or "menu" outside the wrappers in components/ui/). Each needs a person's eyes
// on its view, on a phone too, before it moves to a wrapper, so they are listed here instead of converted at once.
//
// This list only shrinks. A new place, or one more in a file, fails: build it from components/ui/ instead. A place that
// moved to a wrapper fails too, until its line here goes down or goes.
import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

const KNOWN: Record<string, { select?: number; list?: number }> = {
  "components/AlertsView.vue": { select: 2 },
  "components/AppSettingsView.vue": { select: 4 },
  "components/CommandPalette.vue": { list: 2 },
  "components/FirmwareView.vue": { select: 2 },
  "components/Library.vue": { list: 1 },
  "components/PluginLink.vue": { select: 1 },
  "components/PluginSetup.vue": { select: 2 },
  "components/PluginTray.vue": { select: 1 },
  "components/TileEntityFix.vue": { list: 1 },
  "components/install/NameStep.vue": { select: 1 },
  "components/plugins/PluginOnScreen.vue": { select: 1 },
};

const SRC = "src";
function vueFiles(folder: string): string[] {
  return readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const path = join(folder, entry.name);
    return entry.isDirectory() ? vueFiles(path) : entry.name.endsWith(".vue") ? [path] : [];
  });
}
const count = (text: string, pattern: RegExp) => (text.match(pattern) ?? []).length;

describe("controls made by hand outside components/ui/", () => {
  it("are only the places listed, never more of them", () => {
    const found: Record<string, { select?: number; list?: number }> = {};
    for (const path of vueFiles(SRC)) {
      const name = relative(SRC, path).split("\\").join("/");
      if (name.startsWith("components/ui/")) continue;
      const text = readFileSync(path, "utf8");
      const select = count(text, /<select\b/g), list = count(text, /role="(?:listbox|combobox|menu)"/g);
      if (select || list) found[name] = { ...(select ? { select } : {}), ...(list ? { list } : {}) };
    }
    expect(found).toEqual(KNOWN);
  });
});
