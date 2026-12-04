// A robot vacuum's larger tile in the preview (docs/VACUUM.md "A larger tile", docs/MODULES.md): the preview is built
// with the vacuum card's module, so a vacuum on a 2x2 with its map or its rooms draws the face a screen draws (the
// rooms as keys, the dock and start keys, the map asked for as the picture `vacuum:<entity>`), not the headline a
// firmware without the module falls back to, and a hold opens its card. On a glass of two inks too (docs/PAPER.md).
// Read from the firmware's layout, its frame and what it asks for, no line of it quoted.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import createModule from '../src/wasm/firmware_preview.js';
import { connection, configure } from './test_protocol.mjs';

const wasmBinary = readFileSync(new URL('../src/wasm/firmware_preview.wasm', import.meta.url));
const NOW = 1789401840, FULL = 4 | 8 | 16 | 32 | 512 | 4096 | 8192 | 16384;
const ROOMS = [['kitchen', 'Kitchen', 'F0B7C', 0], ['living_room', 'Living room', 'F04B9', 0], ['hall', 'Hallway', 'F081A', 0],
  ['bedroom', 'Bedroom', 'F02E3', 0]];
const vacuum = (slot, controls) => ({
  entity: 'vacuum.robot', name: 'Robot', state: 'docked', slot, o: { size: 'square', controls },
  a: { friendly_name: 'Robot', supported_features: FULL },
  x: { bat: 100, chg: 1, vc: { map: { e: 'image.robot_home', m: '2026-09-15T08:00:00+00:00' }, rooms: ROOMS, rt: [] } },
});

async function screen({ inks = 0, width = 800, height = 480, dpi = 124, columns = 4, rows = 4 } = {}) {
  const m = await createModule({ wasmBinary });
  if (inks) assert.equal(m._preview_inks(inks), 1);
  assert.equal(m._preview_init(width, height, dpi, columns, rows), 1);
  let ms = 0;
  const tick = (n = 8) => { for (let i = 0; i < n; i++) { ms += 64; m._preview_time(ms, NOW, 3600); m._preview_render(); } };
  configure(connection(m), 'Robot', 1, [vacuum(0, 'rooms'), vacuum(2, 'map')]);
  tick(30);
  const layout = JSON.parse(m.ccall('preview_layout', 'string', [], []));
  const asked = [];
  for (let a = m.ccall('preview_next_action', 'string', [], []); a; a = m.ccall('preview_next_action', 'string', [], [])) asked.push(JSON.parse(a));
  const p = m._preview_frame();
  const frame = new Uint8Array(m.HEAPU8.subarray(p, p + width * height * 4)).slice();
  return { m, tick, layout, asked, frame };
}

for (const inks of [0, 2]) {
  const glass = inks ? 'on a glass of two inks' : 'on a lit glass';
  const { m, tick, layout, asked, frame } = await screen({ inks });
  assert.equal(layout.cards.length, 2, `${glass}: both tiles are on the page`);
  // The module's larger tile draws both (its face is painted, not made of labels: module_vacuum_tile.cpp), where a
  // preview without the module drew the name and a word.
  assert.deepEqual(layout.cards.map((c) => c.mode), ['vacuum_tile', 'vacuum_tile'], `${glass}: both tiles are the module's larger tile`);
  // The map face asks its picture as a screen does: a vacuum's map, by its entity (vacuum_map.py answers it).
  const questions = asked.filter((a) => a.service === 'esphome.screen_camera').map((a) => JSON.stringify(a.data));
  assert.ok(questions.some((q) => q.includes('vacuum.robot')), `${glass}: the map face asks for the robot's map (${questions})`);
  // Painted: the rooms face holds far more ink than a name and a word would (its room keys, Dock and Start).
  const box = layout.objects.find((o) => o.id === layout.cards[0].object);
  let marked = 0;
  for (let y = box.y1; y <= box.y2; ++y) for (let x = box.x1; x <= box.x2; ++x) {
    const i = (y * 800 + x) * 4;
    if (frame[i] + frame[i + 1] + frame[i + 2] < 3 * 160) ++marked;
  }
  assert.ok(marked > 2500, `${glass}: the rooms face is painted (${marked} dark pixels)`);
  if (inks) {
    const greys = new Set(); let coloured = 0;
    for (let i = 0; i < frame.length; i += 4) {
      if (frame[i] !== frame[i + 1] || frame[i] !== frame[i + 2]) ++coloured; else greys.add(frame[i]);
    }
    assert.equal(coloured, 0, 'the vacuum tiles print in ink');
    assert.deepEqual([...greys].sort((a, b) => a - b), [0, 255], 'black and white only');
  }
  // A hold opens the vacuum's card, as on the screen.
  assert.ok(m._preview_card(0) >= 0, `${glass}: the tile opens its card`);
  tick(20);
  const open = JSON.parse(m.ccall('preview_layout', 'string', [], []));
  const card = open.objects.filter((o) => o.card < 0 && o.text).map((o) => o.text);
  assert.ok(card.includes('Robot') || card.some((t) => /Robot/.test(t)), `${glass}: the card of the robot is open (${card.slice(0, 12)})`);
}

console.log('vacuum tile: the rooms and the map faces with their keys and the map asked for, lit and in two inks, and its card opens');
