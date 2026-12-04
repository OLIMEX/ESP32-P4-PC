// Whether the firmware preview the editor ships is older than the firmware (web/preview-age.ts): told from the commits,
// and when they say stale, from the preview's own check (a stand-in here, so the spec needs no Python).
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { type ManifestCheck, manifestCheck, previewAge } from "../preview-age";

const made: string[] = [];
afterEach(() => { for (const dir of made.splice(0)) rmSync(dir, { recursive: true, force: true }); });

function repository() {
  const root = mkdtempSync(join(tmpdir(), "preview-age-"));
  made.push(root);
  const git = (...args: string[]) => execFileSync("git", args, { cwd: root, stdio: "ignore",
    env: { ...process.env, GIT_AUTHOR_NAME: "t", GIT_AUTHOR_EMAIL: "t@example.org", GIT_COMMITTER_NAME: "t", GIT_COMMITTER_EMAIL: "t@example.org" } });
  const write = (path: string, text: string) => { mkdirSync(join(root, path, ".."), { recursive: true }); writeFileSync(join(root, path), text); };
  const commit = (message: string) => { git("add", "-A"); git("commit", "-q", "-m", message); };
  git("init", "-q");
  return { root, write, commit };
}
/** A preview, and then a commit on a path the preview is made from: what the commits alone call stale. */
function later() {
  const made = repository();
  made.write("components/smart_display/runtime_tiles.h", "1"); made.write("web/src/wasm/firmware_preview.wasm", "a");
  made.commit("firmware and its preview together");
  made.write("packages/boards/guition.yaml", "restore_mode: ALWAYS_ON"); made.commit("a board's relay, which no preview draws");
  return made;
}
/** generate_renderer_manifest.py --check, standing in: what it would say, and how often it was asked. */
function checking(says: ReturnType<ManifestCheck>) {
  const asked: string[] = [];
  const check: ManifestCheck = (root) => { asked.push(root); return says; };
  return { check, asked };
}

describe("the age of the firmware preview", () => {
  it("is current when the preview was built in the commit that last changed the firmware, or after it", () => {
    const { root, write, commit } = repository();
    write("components/smart_display/runtime_tiles.h", "1"); write("web/src/wasm/firmware_preview.wasm", "a");
    commit("firmware and its preview together");
    expect(previewAge(root).stale).toBe(false);
    write("components/smart_display/runtime_tiles.h", "2"); commit("the firmware changes");
    write("web/src/wasm/firmware_preview.wasm", "b"); commit("Firmware preview: rebuilt");
    expect(previewAge(root)).toMatchObject({ stale: false });
  });
  it("says nothing that changes from one commit to the next while the preview is current", () => {
    // The built editor carries this answer. With the commits' dates in it, the bundle in Git (built before the
    // preview's own commit existed) could never equal a build of the same sources made after it.
    const { root, write, commit } = repository();
    write("components/smart_display/runtime_tiles.h", "1"); write("web/src/wasm/firmware_preview.wasm", "a");
    commit("firmware and its preview together");
    const first = previewAge(root);
    write("components/smart_display/runtime_tiles.h", "2"); write("web/src/wasm/firmware_preview.wasm", "b");
    commit("both again, later");
    write("docs/PAGES.md", "z"); commit("a document");
    expect(previewAge(root)).toEqual(first);
    expect(first).toEqual({ stale: false, firmware: null, preview: null });
  });
  it("is stale when the firmware changed after the preview was last built", () => {
    const { root, write, commit } = repository();
    write("components/smart_display/runtime_tiles.h", "1"); write("web/src/wasm/firmware_preview.wasm", "a");
    commit("firmware and its preview together");
    write("packages/core.yaml", "x"); commit("the firmware changes, and the preview job fails");
    const age = previewAge(root, checking("stale").check);
    expect(age.stale).toBe(true);
    expect(age.preview && age.firmware).toBeTruthy();
  });
  it("is current when a later commit changed nothing the preview is built from: its own check says so", () => {
    // A board file's restore_mode, a comment in a feature file: the preview built again is the same file, so nothing
    // could ever be committed that makes the commits say "current".
    const { root } = later();
    const { check, asked } = checking("current");
    expect(previewAge(root, check)).toEqual({ stale: false, firmware: null, preview: null });
    expect(asked).toEqual([root]);
  });
  it("is stale, with both dates, when the commits and the check say so", () => {
    const { root } = later();
    const age = previewAge(root, checking("stale").check);
    expect(age.stale).toBe(true);
    expect(age.firmware).toMatch(/^\d{4}-\d\d-\d\dT/);
    expect(age.preview).toMatch(/^\d{4}-\d\d-\d\dT/);
  });
  it("leaves the commits' answer when the check cannot run", () => {
    const { root } = later();
    expect(previewAge(root, checking(null).check).stale).toBe(true);
  });
  it("asks the check only when the commits say stale", () => {
    const { root, write, commit } = later();
    write("web/src/wasm/firmware_preview.wasm", "b"); commit("Firmware preview: rebuilt");
    const { check, asked } = checking("stale");
    expect(previewAge(root, check)).toEqual({ stale: false, firmware: null, preview: null });
    expect(asked).toEqual([]);
  });
  it("runs the real check with the Python that PYTHON names, and reads its three answers", () => {
    // A script in the check's place, run by Node as its Python: what it prints and how it ends is all that is read.
    const { root, write } = repository();
    const python = process.env.PYTHON;
    const warn = console.warn, warned: string[] = [];
    console.warn = (line: string) => { warned.push(line); };
    try {
      process.env.PYTHON = process.execPath;
      write("web/wasm/generate_renderer_manifest.py", "console.log(process.argv[2])");
      expect(manifestCheck(root)).toBe("current");
      write("web/wasm/generate_renderer_manifest.py", "console.error('Stale firmware preview: run web/wasm/build.sh'); process.exit(1)");
      expect(manifestCheck(root)).toBe("stale");
      expect(warned).toEqual([]);
      write("web/wasm/generate_renderer_manifest.py", "console.error(\"ModuleNotFoundError: No module named 'yaml'\"); process.exit(1)");
      expect(manifestCheck(root)).toBeNull();
      process.env.PYTHON = join(root, "no-python-here");
      expect(manifestCheck(root)).toBeNull();
      expect(warned).toHaveLength(2);
      expect(warned[0]).toContain("No module named 'yaml'");
    } finally {
      console.warn = warn;
      if (python === undefined) delete process.env.PYTHON; else process.env.PYTHON = python;
    }
  });
  it("does not count the preview's own generated files, or what is no firmware", () => {
    const { root, write, commit } = repository();
    write("components/a.h", "1"); write("web/src/wasm/firmware_preview.wasm", "a"); commit("together");
    write("web/wasm/generated/firmware_renderer_manifest.h", "x"); write("web/src/model/pages.ts", "y"); write("docs/PAGES.md", "z");
    commit("the editor, a document and a generated file");
    expect(previewAge(root).stale).toBe(false);
  });
  it("claims nothing where git has no answer", () => {
    const root = mkdtempSync(join(tmpdir(), "preview-age-"));
    made.push(root);
    expect(previewAge(root)).toEqual({ stale: false, firmware: null, preview: null });
  });
});
