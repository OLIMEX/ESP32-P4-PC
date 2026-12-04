<script setup lang="ts">
// A robot vacuum's larger tile (docs/VACUUM.md, "A larger tile") on the mockup, as the screen draws it: one line at the
// bottom (the robot's icon, its name with its battery, its state, the keys) under one ground that runs to the card's
// edges (the robot's own map as the add-on draws it, the rooms as icons or words, the routines as words).
// Placed by model/vacuum-tile.ts in glass pixels in the room the card has, in the screens' own letters.
import { computedAsync, useResizeObserver } from "@vueuse/core";
import { computed, ref } from "vue";
import theme from "virtual:esp-screens-theme";
import { glyph } from "../../model/topbar";
import { dotted, textPx } from "../../model/text-fit";
import { frameOf, labelWeight } from "../../model/ui-scale";
import { vacuumLayout, type Box } from "../../model/vacuum-tile";
import type { TileCardView } from "../../composables/useTileCard";
import { useDocumentStore } from "../../stores/document";

const props = defineProps<{ card: TileCardView }>();
const card = props.card;
const doc = useDocumentStore();
const hex = (role: string) => `#${theme.roles[role].light.toString(16).padStart(6, "0")}`;
const INK = hex("INK"), MUTED = hex("MUTED"), TRACK = hex("TRACK"), ACCENT = hex("ACCENT");
const ON_ACCENT = hex("ON_ACCENT"), CARD = hex("CARD"), SLATE = hex("SLATE");

const root = ref<HTMLElement | null>(null);
const room = ref({ width: 0, height: 0 });
useResizeObserver(root, ([entry]) => { room.value = { width: entry.contentRect.width, height: entry.contentRect.height }; });
const glass = computed(() => card.glassScale || 1);
const px = (n: number) => `${(n * glass.value).toFixed(2)}px`;
// The face takes the card's content box as the glass has it: inside the board's own TILE_PAD.
const inset = computed(() => px(frameOf(doc.screenShape).tile_pad));
const place = (b: Box) => ({ left: px(b.x), top: px(b.y), width: px(b.w), height: px(b.h) });
const font = (size: number, weight = 400) => ({ fontSize: px(size), fontWeight: weight, lineHeight: px(Math.round(size * 1.172)) });

// What the robot has, as a screen with the card's module gets it (api/vacuum/preview): its map, rooms and routines.
type Preview = { map: boolean; mark: string; rooms: [string, string][]; routines: string[]; unmapped: boolean; modes: string; mode: number };
const preview = computedAsync<Preview | null>(async () => {
  try {
    const answer = await fetch(`api/vacuum/preview?entity=${encodeURIComponent(card.tile.entity)}`);
    return answer.ok ? await answer.json() : null;
  } catch { return null; }
}, null);
const state = computed(() => String(card.current?.state || ""));
const cleaning = computed(() => state.value === "cleaning");
const face = computed(() => card.face.tallControls || "map");
const docked = computed(() => state.value === "docked");
// The keys as the screen gives them (vacuum_model.h): no Dock while the robot stands in its dock.
const firstIcon = computed(() => cleaning.value ? "F03E4" : "F040A");
const secondIcon = computed(() => state.value === "returning" ? "F04DB" : "F05F8");
const battery = computed(() => {
  const level = Number(card.current?.a?.battery_level);
  return Number.isFinite(level) ? Math.round(level) : null;
});

// The words' widths in the screens' Roboto, as the screen measures its glyphs (text-fit: measured again once it arrives).
// A name is drawn in the board's name weight (bold, medium on the compact look), the rest regular.
const nameWeight = computed(() => labelWeight(doc.screenShape));
const measure = (text: string, size: number, bold = false) => Math.ceil(textPx(text, size, bold ? nameWeight.value : 400));
const frame = computed(() => frameOf(doc.screenShape));
// A word cut as the glass cuts it, with LVGL's three dots, in a box `w` glass pixels wide.
const cut = (text: string, size: number, w: number, bold = false) => dotted(text, size, bold ? nameWeight.value : 400, w);
const layout = computed(() => room.value.width > 0 ? vacuumLayout(doc.screenShape, {
  face: face.value, width: room.value.width / glass.value, height: room.value.height / glass.value,
  rooms: (preview.value?.rooms ?? []).map(([name]) => name), routines: preview.value?.routines ?? [], map: Boolean(preview.value?.map),
  second: !docked.value,
  // Beside a map alone, a word opens the rooms on the card (the screen's own word for it).
  pill: face.value === "map" && (preview.value?.rooms.length || preview.value?.unmapped) ? "By area" : "",
  state: state.value, battery: battery.value, progress: null, radius: frame.value.radius, pad: frame.value.tile_pad, measure }) : null);
const batteryIcon = computed(() => {
  const level = battery.value ?? 0;
  return docked.value ? "F0084" : level >= 85 ? "F12A3" : level >= 60 ? "F0080" : level >= 40 ? "F007E" : "F0079";
});
const batteryW = computed(() => layout.value?.battery && battery.value !== null
  ? measure(`${battery.value} %`, layout.value.fonts.small) + layout.value.fonts.watchIcon + 11 : 0);
// The map as the add-on draws it for the screen, on its ground's grey, asked in steps of 16 pixels.
const mapSrc = computed(() => {
  const b = layout.value?.map, p = preview.value;
  if (!b || !p?.map) return "";
  const scale = glass.value * (window.devicePixelRatio || 1), step = (n: number) => Math.max(16, Math.round((n * scale) / 16) * 16);
  return `api/vacuum/map?entity=${encodeURIComponent(card.tile.entity)}&w=${step(b.w)}&h=${step(b.h)}&ground=${TRACK.slice(1)}&v=${encodeURIComponent(p.mark)}`;
});
const roomName = (i: number) => preview.value?.rooms[i]?.[0] ?? "";
const roomIcon = (i: number) => glyph(preview.value?.rooms[i]?.[1] || "F0FE6");
</script>

<template>
  <div ref="root" class="vacuum-face" :style="{ inset }">
    <template v-if="layout">
      <span v-if="layout.hero" class="vc-ground" :style="place(layout.hero)"></span>
      <img v-if="mapSrc" class="vc-map" :src="mapSrc" alt="" :style="place(layout.map!)" />
      <template v-if="layout.words">
        <span v-for="tile in layout.rooms" :key="tile.index" class="vc-word" :style="{ ...place(tile), ...font(layout.fonts.small) }">{{ cut(roomName(tile.index), layout.fonts.small, tile.w - 12) }}</span>
        <span v-if="layout.more" class="vc-word more" :style="{ ...place(layout.more), ...font(layout.fonts.small) }">+{{ layout.more.count }}</span>
      </template>
      <template v-else>
        <span v-for="tile in layout.rooms" :key="tile.index" class="vc-room" :style="{ ...place(tile), ...font(layout.fonts.small) }">
          <i class="mdi" :style="{ width: px(layout.roomCircle), height: px(layout.roomCircle), fontSize: px(layout.bigIcons ? layout.fonts.icon : layout.fonts.mini) }">{{ roomIcon(tile.index) }}</i>
          <span>{{ cut(roomName(tile.index), layout.fonts.small, tile.w - 4) }}</span>
        </span>
        <span v-if="layout.more" class="vc-room more" :style="{ ...place(layout.more), ...font(layout.fonts.small) }">
          <i class="mdi" :style="{ width: px(layout.roomCircle), height: px(layout.roomCircle), fontSize: px(layout.bigIcons ? layout.fonts.icon : layout.fonts.mini) }">{{ glyph('F01D8') }}</i>
          <span>+{{ layout.more.count }}</span>
        </span>
      </template>
      <span v-for="row in layout.routines" :key="row.index" class="vc-routine" :style="{ ...place(row), ...font(layout.fonts.small) }">
        <i class="mdi" :style="{ fontSize: px(layout.fonts.mini) }">{{ glyph('F040A') }}</i><span>{{ preview?.routines[row.index] }}</span>
      </span>
      <span v-if="layout.routinesMore" class="vc-routine more" :style="{ ...place(layout.routinesMore), ...font(layout.fonts.small) }">+{{ layout.routinesMore.count }}</span>
      <span v-if="layout.circle" class="vc-circle mdi" :style="{ ...place(layout.circle), fontSize: px(layout.fonts.icon) }">{{ glyph('F070D') }}</span>
      <span class="vc-text" :style="place(layout.text)">
        <span class="vc-name">
          <b :style="font(layout.fonts.label, nameWeight)">{{ cut(card.texts.name, layout.fonts.label, layout.text.w - batteryW, true) }}</b>
          <small v-if="batteryW" :style="font(layout.fonts.small)"><i class="mdi" :style="{ fontSize: px(layout.fonts.watchIcon) }">{{ glyph(batteryIcon) }}</i>{{ battery }} %</small>
        </span>
        <small :style="font(layout.fonts.small)">{{ cut(card.texts.status, layout.fonts.small, layout.text.w) }}</small>
      </span>
      <span v-if="layout.pill" class="vc-key word" :style="{ ...place(layout.pill), ...font(layout.fonts.label, nameWeight) }">By area</span>
      <span v-if="layout.second" class="vc-key mdi" :style="{ ...place(layout.second), fontSize: px(layout.fonts.mini) }">{{ glyph(secondIcon) }}</span>
      <span class="vc-key start mdi" :style="{ ...place(layout.first), fontSize: px(layout.fonts.mini) }">{{ glyph(firstIcon) }}</span>
    </template>
  </div>
</template>

<style scoped>
/* The ground in grey out to the card's edges, the line on the card's white; blue only for the first key. */
.vacuum-face { position: absolute; color: v-bind(INK); }
.vacuum-face > * { position: absolute; box-sizing: border-box; }
.vacuum-face .mdi { font-style: normal; line-height: 1; }
.vc-ground { background: v-bind(TRACK); }
.vc-map { object-fit: contain; }
.vc-circle { display: grid; place-items: center; border-radius: 50%; background: var(--tile-circle); color: var(--tile-icon); padding: 0; }
.vc-text { display: flex; flex-direction: column; justify-content: center; align-items: flex-start; gap: 1px; min-width: 0; text-align: left; }
.vc-text b, .vc-text small { white-space: nowrap; }
.vc-text small { color: v-bind(MUTED); }
.vc-name { display: flex; align-items: center; gap: .5em; max-width: 100%; }
.vc-name small { display: flex; align-items: center; gap: .2em; }
.vc-name small i { color: v-bind(SLATE); }
.vc-room { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: .15em; }
.vc-room i { display: grid; place-items: center; border-radius: 50%; background: v-bind(CARD); color: v-bind(SLATE); flex: none; }
.vc-room span { white-space: nowrap; max-width: 100%; }
.vc-word, .vc-routine { display: flex; align-items: center; padding: 0 .4em; white-space: nowrap; overflow: hidden; }
.vc-routine { gap: .5em; }
.vc-routine i { color: v-bind(SLATE); }
.vc-room.more, .vc-word.more, .vc-routine.more { color: v-bind(MUTED); }
.vc-key { display: grid; place-items: center; border-radius: 999px; background: v-bind(TRACK); color: v-bind(INK); white-space: nowrap; }
.vc-key.start { background: v-bind(ACCENT); color: v-bind(ON_ACCENT); }
</style>
