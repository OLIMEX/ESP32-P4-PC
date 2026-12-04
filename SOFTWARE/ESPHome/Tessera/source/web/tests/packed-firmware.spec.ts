// The firmware preview's binary ships gzipped (vite.config.ts packedFirmware) and the editor unpacks it itself
// (src/wasm/load.ts unpack): the download does not depend on what Home Assistant's ingress compresses, and the bundle
// carries a third of it. `npm run dev` and the tests hand the file as it is.
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { describe, expect, it, vi } from "vitest";
import { unpack } from "../src/wasm/load";
import { packFirmware } from "../packed-firmware";

vi.mock("../src/wasm/firmware_preview.js", () => ({ default: vi.fn() }));

const wasm = () => { const bytes = readFileSync("src/wasm/firmware_preview.wasm"); return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength); };

describe("The firmware preview's binary, packed", () => {
  it("unpacks the gzipped binary a build ships to the very bytes of the firmware", async () => {
    // The binary's first 2 MB, packed as the build packs it: all 18 MB takes seconds while the other tests run.
    const raw = new Uint8Array(wasm(), 0, 2 * 1024 * 1024);
    const packed = packFirmware(raw);
    expect(packed.byteLength).toBeLessThan(raw.byteLength / 2);
    const unpacked = new Uint8Array(await unpack(new Uint8Array(packed).buffer));
    expect(unpacked.byteLength).toBe(raw.byteLength);
    expect(Buffer.from(unpacked).equals(Buffer.from(raw))).toBe(true);
  });
  it("hands a binary that is not packed on as it is", async () => {
    const raw = wasm();
    expect(await unpack(raw)).toBe(raw);
    expect([...new Uint8Array(raw, 0, 4)]).toEqual([0x00, 0x61, 0x73, 0x6d]);
  });
  it("says so when the browser cannot unpack it", async () => {
    vi.stubGlobal("DecompressionStream", undefined);
    const packed = packFirmware(Buffer.from("firmware"));
    await expect(unpack(new Uint8Array(packed).buffer)).rejects.toThrow(/cannot unpack/);
    vi.unstubAllGlobals();
  });
  it("packs the same bytes on every machine, so the bundle in Git is the one CI builds", () => {
    // node's zlib packed differently on the Linux runner than on a Mac (2026-11-29): the packing is fflate's, in
    // JavaScript, with no time in its header. A fixed input, and the hash its packing has on any machine.
    const input = new Uint8Array(1 << 20);
    let x = 1;
    for (let i = 0; i < input.length; i++) { x = (x * 1103515245 + 12345) >>> 0; input[i] = (x >>> 24) & (i % 7 ? 0x0f : 0xff); }
    const packed = packFirmware(input);
    expect([...packed.subarray(4, 8)]).toEqual([0, 0, 0, 0]);
    expect(createHash("sha256").update(packed).digest("hex")).toBe("f498a8a17fc07706898219a17528f968e75446aaa17eb4c8a9b087fe5df9a5c3");
    expect(readFileSync("vite.config.ts", "utf8")).toContain("packFirmware(readFileSync(FIRMWARE))");
    expect(readFileSync("vite.config.ts", "utf8")).not.toContain("node:zlib");
  });
  it("builds the bundle with the binary packed, and without it unpacked", () => {
    const config = readFileSync("vite.config.ts", "utf8");
    expect(config).toMatch(/plugins: \[[^\]]*packedFirmware\(\)/);
    expect(readFileSync("src/wasm/load.ts", "utf8")).toContain('from "virtual:firmware-preview-wasm"');
  });
});
