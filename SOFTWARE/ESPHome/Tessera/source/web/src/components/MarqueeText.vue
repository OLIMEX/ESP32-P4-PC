<script setup lang="ts">
import { useResizeObserver } from '@vueuse/core';
import { computed, nextTick, onMounted, ref, watch } from 'vue';

// Measure the actual rendered text and viewport, including font and tile changes.
// A fitting title stays still. The duplicate is visual only, never read twice.
// `still`: words that never move and end in dots where they do not fit (a tile's name or second line with its roll off).
const props = defineProps<{ text: string; still?: boolean }>();
const viewport = ref<HTMLElement>();
const content = ref<HTMLElement>();
const distance = ref(0);
function measure() {
  const width = content.value?.scrollWidth || 0;
  const available = viewport.value?.clientWidth || 0;
  distance.value = !props.still && available > 0 && width > available + 1 ? width + 32 : 0;
}
const style = computed(() => ({
  '--marquee-distance': `${distance.value}px`,
  '--marquee-duration': `${Math.max(6, distance.value / 24 / .85)}s`,
}));
watch(() => [props.text, props.still], async () => { await nextTick(); measure(); });
useResizeObserver([viewport, content], measure);
onMounted(measure);
</script>

<template>
  <span ref="viewport" class="marquee" :class="{ scrolling: distance > 0, still }" :style="style" :title="still ? undefined : text">
    <span :key="text" class="marquee-track"><span ref="content" class="marquee-text">{{ text }}</span><span v-if="distance" class="marquee-copy" aria-hidden="true">{{ text }}</span></span>
  </span>
</template>

<style scoped>
.marquee { display: block; min-width: 0; overflow: hidden; white-space: nowrap; }
.marquee-track { display: flex; width: max-content; }
.marquee-text, .marquee-copy { flex: none; }
.marquee-copy { padding-left: 32px; }
.scrolling .marquee-track { animation: media-title var(--marquee-duration) linear 1.4s infinite; }
/* A rolling line ends softly, as on the glass (marquee_edges): its end fades while it waits, and its start fades in
   while it rolls and out again as the words come back to their place. */
@property --marquee-lead { syntax: '<length>'; inherits: false; initial-value: 0px; }
.scrolling { --marquee-band: 1em; mask-image: linear-gradient(to right, transparent, #000 var(--marquee-lead), #000 calc(100% - var(--marquee-band)), transparent);
  animation: marquee-lead var(--marquee-duration) linear 1.4s infinite; }
@keyframes marquee-lead { 0%, 15% { --marquee-lead: 0px; } 20%, 95% { --marquee-lead: 1em; } 100% { --marquee-lead: 0px; } }
/* Each round eases in and out as on the glass (media_card_lvgl.h marquee_ease): gently off, quickest midway, slowing to a stop. */
@keyframes media-title { 0%, 15% { transform: translateX(0); animation-timing-function: ease-in-out; } 100% { transform: translateX(calc(-1 * var(--marquee-distance))); } }
.still .marquee-track { width: 100%; }
.still .marquee-text { overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
@media (prefers-reduced-motion: reduce) {
  .scrolling .marquee-track, .scrolling { animation: none; }
  .marquee-text { overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  .marquee-track { width: 100%; }
  .marquee-copy { display: none; }
}
</style>
