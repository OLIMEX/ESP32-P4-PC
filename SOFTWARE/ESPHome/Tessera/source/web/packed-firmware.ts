// How the editor's build packs the firmware preview's binary (vite.config.ts packedFirmware): gzip, by fflate, in
// JavaScript, never by node's zlib. zlib's output differs between machines (another zlib on the Linux runner than on a
// Mac, 2026-11-29), and the bundle in Git must be the very bytes CI builds ("Editor: bundle in Git is fresh"). No time
// in the header, a fixed level and memory: the same bytes on every machine (tests/packed-firmware.spec.ts holds a hash).
import { gzipSync } from "fflate";

export const packFirmware = (bytes: Uint8Array): Uint8Array => gzipSync(bytes, { level: 9, mem: 12, mtime: 0 });
