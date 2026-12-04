<script setup lang="ts">
// A sensor's meter (firmware 0.56.0, docs/METER.md) on the mockup: where its value stands in its range, as a 240° ring
// with the tile's icon, a still ruler with one pointer, or a bar of cells filling the card. The firmware's own plan of
// the card (model/meter.ts meterPlan, meter_card.h ported) in the board's faces, in glass pixels, drawn as the screen
// paints it (meter_paint.h); its colours are the tile's own or its segments', Home Assistant's.
import { computedAsync, useResizeObserver } from "@vueuse/core";
import { computed, ref } from "vue";
import theme from "virtual:esp-screens-theme";
import { glyph } from "../../model/topbar";
import { numberText } from "../../i18n";
import { ownWords } from "../../model/tile-text";
import { GRAPH_FILL } from "../../model/history-preview";
import { lineOf, textWidth, uiScale } from "../../model/ui-scale";
import { arcPath, barCells, endWords, graphPoints, meterFaces, meterMeasure, meterPlan, meterRange, meterSegments, meterStyle, POINTER, rulerMarks,
  rulerPointer, share, tint, zoneColor, type PlanText } from "../../model/meter";
import type { TileCardView } from "../../composables/useTileCard";
import { useDocumentStore } from "../../stores/document";
import { useEntitiesStore } from "../../stores/entities";
import { useRegionStore } from "../../stores/region";

const props = defineProps<{ card: TileCardView }>();
const card = props.card;
const doc = useDocumentStore();
const entities = useEntitiesStore();
const region = useRegionStore();

const hex = (role: string) => `#${theme.roles[role].light.toString(16).padStart(6, "0")}`;
const CARD = hex("CARD"), TRACK = hex("TRACK"), SUBTLE = hex("SUBTLE"), MUTED = hex("MUTED"), INK = hex("INK"), OFF = hex("OFF"), WHITE = "#ffffff";

const root = ref<HTMLElement | null>(null);
const room = ref({ width: 0, height: 0 });
useResizeObserver(root, ([entry]) => { room.value = { width: entry.contentRect.width, height: entry.contentRect.height }; });

const shape = computed(() => doc.screenShape);
const px = computed(() => uiScale(shape.value).px);
const faces = computed(() => meterFaces(shape.value));
const options = computed(() => card.tile.options);
const style = computed(() => meterStyle(options.value));
const range = computed(() => meterRange(options.value));
const value = computed(() => (card.gone ? NaN : Number(card.current?.state)));
const known = computed(() => Number.isFinite(value.value));
// A duration's own words carry their units (tile-text ownWords); a value that is no number has none.
const unit = computed(() => (!known.value || ownWords("sensor", card.current) ? "" : String(card.current?.a?.unit_of_measurement ?? "")));
const glass = computed(() => card.glassScale || 1);
// The card's content in glass pixels, as the firmware plans it.
const size = computed(() => ({ width: Math.round(room.value.width / glass.value), height: Math.round(room.value.height / glass.value) }));
// The colour of the value: its segment's, or the tile's own; a tape's pointer is deep orange unless the tile has colours.
const own = computed(() => card.palette.accent);
const color = computed(() => (known.value ? zoneColor(value.value, options.value, own.value) : OFF));
const pointerColor = computed(() => (known.value && (meterSegments(options.value) > 1 || Array.isArray(options.value?.colors)) ? color.value : POINTER));
const fraction = computed(() => (known.value ? share(value.value, range.value) : 0));
const end = (n: number) => numberText(endWords(n), region.numberMarks);

// The last 24 hours beside a ring on a roomy wide card: asked only for such a card (and kept a minute by the store).
const wantsLine = computed(() => style.value === "ring" && size.value.width >= px.value(360) && size.value.width > Math.trunc((size.value.height * 13) / 10));
const history = computedAsync(async () => {
  if (!wantsLine.value) return null;
  try { return await entities.loadHistory(card.tile.entity, 24); } catch { return null; }
}, null);
const samples = computed(() => history.value?.values ?? []);

// The browser's own widths of the words, in the card's letters at the value's weight: a hidden word of the face is
// measured (the estimate where nothing is drawn, as in the tests).
const ruler = ref<HTMLElement | null>(null);
function measure(text: string, size: number) {
  const el = ruler.value;
  if (!el) return null;
  el.textContent = text;
  const width = el.getBoundingClientRect().width;
  return width > 0 ? Math.ceil((width / 100) * 1.03 * size) : null;
}
const plan = computed(() => {
  if (!(size.value.width > 0 && size.value.height > 0)) return null;
  const m = meterMeasure(shape.value, ruler.value ? (text, at) => measure(text, at) ?? textWidth(text, at) : undefined);
  const [low, high] = range.value, f = Math.fround;
  return meterPlan(m, {
    number: card.texts.value, unit: unit.value, words: card.texts.status, name: card.texts.name, icon: card.icon,
    low: end(low), high: end(high), percent: unit.value === "%", graph: samples.value.filter((v) => v !== null && Number.isFinite(v)).length >= 2,
  }, style.value, size.value.width, size.value.height, f(f(high) - f(low)), px.value);
});

const g = (n: number) => n * glass.value;
const textStyle = (t: PlanText) => ({ left: `${g(t.x)}px`, top: `${g(t.y)}px`, width: `${g(t.w)}px`, fontSize: `${g(faces.value[t.face])}px`,
  lineHeight: `${g(lineOf(faces.value[t.face]))}px`, textAlign: t.align === "centre" ? "center" as const : t.align, color: t.role === "ink" ? INK : MUTED });

// ---- The ring: the track from 150° round to 390°, the value's arc on it (a dot at the start for nothing yet) ----
const ring = computed(() => {
  const p = plan.value;
  if (!p?.ring) return null;
  const r = p.d / 2 - p.thick / 2, start = (150 * Math.PI) / 180;
  const dot = known.value && fraction.value * 240 < 1 ? { x: p.cx + Math.round(r * Math.cos(start)), y: p.cy + Math.round(r * Math.sin(start)) } : null;
  const icon = faces.value[p.icon];
  return { cx: p.cx, cy: p.cy, r, thick: p.thick, disc: p.disc / 2, dot, filled: known.value && !dot,
    icon: { size: icon, y: p.cy - Math.trunc(lineOf(icon) / 2) } };
});
const line = computed(() => {
  const p = plan.value;
  if (!p?.graph) return null;
  const points = graphPoints(p, samples.value, px.value);
  if (points.length < 2) return null;
  const path = points.map((q, i) => `${i ? "L" : "M"}${q.x.toFixed(1)} ${q.y.toFixed(1)}`).join(" ");
  const base = p.line.y + p.line.h;
  return { path, fill: `${path} L${points.at(-1)!.x.toFixed(1)} ${base} L${points[0].x.toFixed(1)} ${base} Z`, stroke: p.stroke };
});

// ---- The tape: the marks on the ruler's bottom edge, long in ink and short ones quieter, and the pointer ----
const marks = computed(() => (plan.value?.tape ? rulerMarks(plan.value, range.value) : []));
const pointer = computed(() => (plan.value?.tape && known.value ? rulerPointer(plan.value, fraction.value) : null));

// ---- The bar: lit cells in the colour of their place, unlit ones a tint of it ----
const cells = computed(() => {
  const p = plan.value;
  if (!p?.bar) return [];
  const [low, high] = range.value, segments = meterSegments(options.value) > 1;
  return barCells(p, fraction.value).map((c) => {
    const paint = !known.value ? OFF : segments ? zoneColor(low + c.middle * (high - low), options.value, own.value) : color.value;
    return { ...c, fill: known.value && c.lit ? paint : tint(paint, WHITE, 30 / 255) };
  });
});
</script>

<template>
  <div ref="root" class="meter-face" :class="`meter-${style}`">
    <i ref="ruler" class="meter-ruler" aria-hidden="true"></i>
    <template v-if="plan">
      <svg class="meter-svg" :viewBox="`0 0 ${size.width} ${size.height}`" preserveAspectRatio="none" aria-hidden="true">
        <template v-if="ring">
          <path :d="arcPath(ring.cx, ring.cy, ring.r, 0, 1)" :stroke="TRACK" :stroke-width="ring.thick" fill="none" stroke-linecap="round" />
          <path v-if="ring.filled" :d="arcPath(ring.cx, ring.cy, ring.r, 0, Math.max(fraction, 0.005))" :stroke="color" :stroke-width="ring.thick" fill="none" stroke-linecap="round" />
          <circle v-if="ring.dot" :cx="ring.dot.x" :cy="ring.dot.y" :r="ring.thick / 2" :fill="color" />
          <circle :cx="ring.cx" :cy="ring.cy" :r="ring.disc" :fill="known ? tint(color, WHITE, 45 / 255) : TRACK" />
          <template v-if="line">
            <path :d="line.fill" :fill="color" :fill-opacity="GRAPH_FILL" stroke="none" />
            <path :d="line.path" :stroke="color" :stroke-width="line.stroke" fill="none" stroke-linejoin="round" stroke-linecap="round" />
          </template>
        </template>
        <template v-else-if="plan.tape">
          <rect v-for="(mark, i) in marks" :key="i" :x="mark.x" :y="plan.ruler.y + plan.ruler.h - mark.h" width="1" :height="mark.h" :fill="mark.long ? INK : SUBTLE" />
          <template v-if="pointer">
            <rect :x="pointer.x - 1" :y="pointer.y" :width="pointer.w + 2" :height="pointer.h" :rx="pointer.w / 2 + 1" :fill="CARD" />
            <rect :x="pointer.x" :y="pointer.y" :width="pointer.w" :height="pointer.h" :rx="pointer.w / 2" :fill="pointerColor" />
          </template>
        </template>
        <template v-else-if="plan.bar">
          <rect v-for="(c, i) in cells" :key="i" :x="c.x" :y="c.y" :width="c.w" :height="c.h" :fill="c.fill" />
        </template>
      </svg>
      <span v-if="ring && card.icon" class="mdi meter-icon" :style="{ left: `${g(ring.cx - ring.disc)}px`, top: `${g(ring.icon.y)}px`, width: `${g(2 * ring.disc)}px`,
        fontSize: `${g(ring.icon.size)}px`, lineHeight: `${g(lineOf(ring.icon.size))}px`, color: known ? color : OFF }">{{ glyph(card.icon) }}</span>
      <span v-for="(t, i) in plan.texts" :key="i" :class="t.role === 'ink' ? 'mv' : 'mn'" :style="textStyle(t)">{{ t.s }}</span>
    </template>
  </div>
</template>

<style scoped>
.meter-face { position: relative; flex: 1 1 auto; align-self: stretch; min-width: 0; min-height: 0; width: 100%; }
.meter-ruler { position: absolute; left: 0; top: 0; visibility: hidden; white-space: nowrap; font-size: 100px; font-weight: 600; font-style: normal; line-height: 1; pointer-events: none; }
.meter-svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.meter-face > span { position: absolute; white-space: nowrap; overflow: visible; }
.meter-icon { text-align: center; font-style: normal; }
.mv { font-weight: 600; letter-spacing: -0.01em; }
.mn { font-weight: 500; }
</style>
