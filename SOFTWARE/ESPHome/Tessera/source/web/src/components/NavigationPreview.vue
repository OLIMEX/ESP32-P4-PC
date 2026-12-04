<script setup lang="ts">
// The layout being edited, as the screen shows it: the firmware itself where the preview knows the board, else the
// editor's mockup with its page links. Nothing is saved; a tile reaches Home Assistant only when the switch says so.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { t } from '../i18n';
import { entriesOf } from '../model/layout';
import { navigationStep, titleOf, type NavigationIntent } from '../model/pages';
import { previewShapeOf } from '../model/preview';
import DevicePage from './DevicePage.vue';
import FirmwarePreview from './FirmwarePreview.vue';
import Icon from './ui/Icon.vue';
import SwitchRow from './ui/SwitchRow.vue';
import { useSettingsStore } from '../stores/settings';
import { drawsPictures, inksOf, useScreenStore } from "../stores/screen";
import { useDocumentStore } from "../stores/document";

const settings = useSettingsStore();
const scr = useScreenStore();
const doc = useDocumentStore();
const emit = defineEmits<{ close: [] }>();
const dialog = ref<HTMLDialogElement>();
// The draft's way and grid (app 0.4.85): a screen stood up in the editor shows standing, before it turned.
const live = computed(() => scr.currentScreen ? previewShapeOf({ shape: doc.screenShape }, doc.documentGrid) : null);
// The firmware went no further (it did not load, or a frame threw): the editor's drawing takes its place, and says why.
// A refresh the app refused or did not answer is not that: the preview says so itself and asks again.
const failed = ref(false);
const reason = ref('');
function stopped(message: string, last: boolean) {
  if (!last) return;
  reason.value = message; failed.value = true;
}
const controls = ref(false);
// The firmware's own pixels at their own size where the window has room, smaller where it has not.
const liveWidth = computed(() => live.value
  ? `min(${live.value.width}px, calc(100vw - 92px), calc((100dvh - 250px) * ${live.value.width / live.value.height}))` : '');
const current = ref(doc.document!.homePageId);
const page = computed(() => Math.max(0, doc.document!.pages.findIndex((page) => page.id === current.value)));
const visited = ref([current.value]);
const history = ref<string[]>([]);
const canGoBack = computed(() => navigationStep(doc.document!, current.value, history.value, { kind: 'back' }, settings.navigationSettings()).current !== current.value);
function navigate(intent: NavigationIntent) {
  const step = navigationStep(doc.document!, current.value, history.value, intent, settings.navigationSettings());
  const target = step.current; history.value = step.history;
  if (target !== current.value) { current.value = target; visited.value = [...visited.value.slice(-15), target]; }
}
const caption = computed(() => visited.value.map((id) => {
  const page = doc.document!.pages.find((page) => page.id === id);
  return page ? titleOf(doc.document!, page) : '';
}).join(' → '));
let origin: { x: number; y: number } | null = null;
let suppressClick = false;
function start(event: PointerEvent) { origin = { x: event.clientX, y: event.clientY }; }
function finish(event: PointerEvent) {
  if (!origin) return;
  const dx = event.clientX - origin.x, dy = event.clientY - origin.y; origin = null;
  if (Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 2) { suppressClick = true; navigate({ kind: dx < 0 ? 'swipe-next' : 'swipe-previous' }); }
}
function click(event: MouseEvent) { if (suppressClick) { event.preventDefault(); event.stopPropagation(); suppressClick = false; } }
const previouslyFocused = document.activeElement as HTMLElement | null;
onMounted(() => dialog.value?.showModal());
onBeforeUnmount(() => previouslyFocused?.focus());
</script>
<template>
  <dialog ref="dialog" class="navigation-preview" :class="{ running: live && !failed }" @cancel.prevent="emit('close')">
    <div class="preview-heading"><b><Icon name="play" />{{ t(live && !failed ? 'editor.pages.preview' : 'editor.pages.try_navigation') }}</b><button class="icon-btn" :aria-label="t('editor.common.close')" @click="emit('close')"><Icon name="close" /></button></div>
    <template v-if="live && !failed">
      <p>{{ t('editor.preview.hint') }}</p>
      <div class="preview-live" :style="{ width: liveWidth }">
        <FirmwarePreview :width="live.width" :height="live.height" :dpi="live.dpi" :columns="live.columns" :rows="live.rows" :pictures="drawsPictures(scr.currentScreen)" :inks="inksOf(scr.currentScreen)"
          :dark="scr.currentScreen?.settings?.values?.dark_mode === true" :screen="scr.currentScreen" :layout="doc.document" :controls="controls" @failed="stopped" />
      </div>
      <SwitchRow v-model="controls" class="preview-controls" :label="t('editor.preview.control')" :description="t('editor.preview.control_hint')" />
    </template>
    <template v-else>
      <p v-if="failed" class="preview-fallback" role="alert">{{ t('editor.preview.loading.fallback', { message: reason }) }}</p>
      <p>{{ t('editor.pages.preview_hint') }}</p>
      <div class="preview-screen" @pointerdown="suppressClick = false; start($event)" @pointerup="finish" @pointercancel="origin = null" @click.capture="click">
        <DevicePage :page="page" :entries="entriesOf(doc.layout!)" :pages="doc.document!.pages.length" :moving="null" preview :can-go-back="canGoBack" @navigate="navigate" />
      </div>
      <div v-if="settings.navigationSettings().swipe" class="preview-swipes">
        <button class="btn quiet mini" @click="navigate({ kind: 'swipe-previous' })"><Icon name="arrow-left" />{{ t('editor.pages.swipe_previous') }}</button>
        <button class="btn quiet mini" @click="navigate({ kind: 'swipe-next' })">{{ t('editor.pages.swipe_next') }}<Icon name="arrow-right" /></button>
      </div>
      <p class="preview-route" aria-live="polite">{{ caption }}</p>
    </template>
  </dialog>
</template>
<style scoped>
.navigation-preview { max-width: calc(100vw - 24px); max-height: calc(100dvh - 24px); overflow: auto; color: var(--ink); background: var(--surface); border: 1px solid var(--line); border-radius: 16px; padding: 20px 22px; box-shadow: var(--shadow); }
.navigation-preview::backdrop { background: var(--dim, rgb(10 12 18 / .55)); }
.preview-heading b { display: inline-flex; align-items: center; gap: 8px; font-size: 15px; }
.preview-heading b .ui-icon { color: var(--accent); }
.preview-heading, .preview-swipes { display: flex; justify-content: space-between; gap: 12px; align-items: center; }
.preview-screen { display: flex; justify-content: center; margin: 18px 0; touch-action: pan-y; }
p { max-width: 480px; font-size: 13px; color: var(--muted); }
.navigation-preview.running p { max-width: none; width: 0; min-width: 100%; }
.preview-route { overflow-wrap: anywhere; }
.preview-live { margin: 16px auto; border-radius: 6px; overflow: hidden; box-shadow: 0 1px 3px rgba(20, 24, 40, 0.18); }
.preview-controls { max-width: 420px; }
.navigation-preview p.preview-fallback { color: var(--danger); }
</style>
