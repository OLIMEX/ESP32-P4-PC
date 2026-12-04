<script setup lang="ts">
// A page's settings (app 0.3.19): what stands above it, how you get to it, its top bar, and on the map where it
// stands and which tiles lead to it. At the head the page itself in small (app 0.4.89): its top bar, which opens the
// bar's own inspector (the way back leads here), the page, and on a board with the Dock its place in the Dock; under it
// only the part chosen there, and an icon picked for the Dock shows in the small Dock at once. The title of a page lives here and only here; the screen's own title, which every
// page without one says, waits behind a link under it.
import { computed, nextTick, ref, watch } from "vue";
import { t } from "../i18n";
import { connections, titleOf } from "../model/pages";
import { useTextDraft } from '../composables/useTextDraft';
import TopbarSvg from "./TopbarSvg.vue";
import Segmented from "./Segmented.vue";
import Icon from "./ui/Icon.vue";
import InspectorHead from "./ui/InspectorHead.vue";
import Section from "./ui/Section.vue";
import SwitchRow from "./ui/SwitchRow.vue";
import HelpTip from "./HelpTip.vue";
import DockField, { type DockMode } from "./DockField.vue";
import { useScreenStore } from "../stores/screen";
import { useTopbarStore } from "../stores/topbar";
import { duplicateEditorPage, pageCopyable, pageTitleShown, movePage, pageTitle, removePage, screenTitle, setHomePage, setPageExcluded, setPageDock, setPageHomeControl, setPageTitle, setScreenTitle } from "../editor/pages";
import { useDocumentStore } from "../stores/document";
import { useInspectorStore } from "../stores/inspector";
import { useEntitiesStore } from "../stores/entities";
import { useUiStore } from "../stores/ui";
import { glyph } from "../model/topbar";
import { allTiles } from "../model/page-tiles";

const scr = useScreenStore();
const topbar = useTopbarStore();
const doc = useDocumentStore();
const insp = useInspectorStore();
const entities = useEntitiesStore();
const ui = useUiStore();
// The page's id as text on the page: what a copy selects where the clipboard is not offered (plain http).
const idText = ref<HTMLElement | null>(null);

const props = defineProps<{ id: string }>();
const page = computed(() => doc.document?.pages.find((item) => item.id === props.id));
const dockMode = computed<DockMode>(() => (page.value?.navigation.showInDock === false ? "hidden" : page.value?.icon ? "icon" : "picture"));
const index = computed(() => doc.document?.pages.findIndex((item) => item.id === props.id) ?? -1);
const count = computed(() => doc.document?.pages.length || 0);
const home = computed(() => doc.document?.homePageId === props.id);
const point = computed(() => doc.workspacePositions()[props.id] || { x: 0, y: 0 });
const routes = computed(() => doc.document ? connections(doc.document).filter((route) => route.from === props.id || route.to === props.id) : []);
const name = (id: string) => { const page = doc.document?.pages.find((item) => item.id === id); return page ? titleOf(doc.document!, page) : ""; };
const canCopy = computed(() => pageCopyable(page.value ? allTiles(page.value) : undefined));
function editRoute(tileId: string) { const tile = doc.layout?.tiles.find((item) => item.id === tileId); if (tile) insp.openTile(tile); }
// One page and the screen's title are one thing: a single field. A page that kept a title of its own from a longer
// row keeps its own field, so nothing is set that nobody can see.
const ownTitle = computed(() => count.value > 1 || !!pageTitle(index.value));
// Firmware 0.17.0+ takes a screen without a title: an empty field leaves the home key alone in the top bar.
const titleDraft = useTextDraft(screenTitle, setScreenTitle, () => !scr.noTitle);
// A page's own title keeps the spaces you type while you type, and is saved without the ones at its ends (app 0.4.2).
const pageTitleDraft = useTextDraft(() => page.value?.topbar.title.source === 'text' ? page.value.topbar.title.text : '', (value) => setPageTitle(index.value, value));
const screenTitleOpen = ref(false);
// Asked to rename this page (its menu, a double click on its title): the title field takes the focus, selected.
watch(() => insp.naming, async (asked) => {
  if (!asked || asked.kind !== "page" || asked.id !== props.id) return;
  insp.naming = null;
  await nextTick();
  const field = document.querySelector<HTMLInputElement>("#owned-page-title, #screen-title");
  field?.focus();
  field?.select();
}, { immediate: true });
const orders = computed(() => (doc.document?.pages || []).map((_, at) => [at, String(at + 1)] as [number, string]));
const barItems = computed(() => topbar.topbarItems(index.value));
const tiles = computed(() => (page.value ? allTiles(page.value).length : 0));
// The Dock, on a board that has it, for a page of the swipe: a detail page is never in it.
const hasDock = computed(() => Boolean(scr.currentScreen?.dock && page.value && !page.value.navigation.excludeFromPagination));
const part = computed(() => (hasDock.value && insp.pagePart === "dock" ? "dock" : "page"));
// The pages the Dock shows, in their order: each its own icon, or its picture.
const docked = computed(() => (doc.document?.pages || []).filter((item) => !item.navigation.excludeFromPagination && item.navigation.showInDock !== false)
  .map((item) => ({ id: item.id, glyph: item.icon ? entities.iconNamed(item.icon)?.cp : undefined })));
const cells = computed(() => Math.min(12, (doc.documentGrid?.columns || 2) * (doc.documentGrid?.rows || 3)));
</script>

<template>
  <template v-if="page">
    <InspectorHead kind="page" :title="t('editor.page.label', { page: index + 1 })" :icon="home ? 'home' : 'view-column-outline'"
      :crumbs="[{ text: scr.currentScreen?.name || '' }, { text: name(id) }]" />
    <div class="dr-body page-body">
      <!-- The page in small: its parts are the way to their settings. -->
      <div class="page-anchor">
        <div class="mini-page" role="tablist" :aria-label="t('editor.page.label', { page: index + 1 })" :style="{ '--cols': doc.documentGrid?.columns || 2 }">
          <button type="button" class="mini-bar" id="page-edit-topbar" :aria-label="t('editor.pages.edit_topbar')" :title="t('editor.pages.edit_topbar')" @click="insp.openBar(-1, index)">
            <span class="bar-preview"><TopbarSvg :items="barItems" :name-text="pageTitleShown(index)" :home="topbar.homeKeyShown(index)" /></span>
            <Icon name="chevron-right" />
          </button>
          <button type="button" role="tab" class="mini-tiles" id="page-part-page" :aria-selected="part === 'page' ? 'true' : 'false'" :title="t('editor.pages.part_page')" @click="insp.pagePart = 'page'">
            <i v-for="n in cells" :key="n"></i>
          </button>
          <button v-if="hasDock" type="button" role="tab" class="mini-dock" id="page-part-dock" :aria-selected="part === 'dock' ? 'true' : 'false'" :title="t('editor.pages.in_dock')" @click="insp.pagePart = 'dock'">
            <span v-for="item in docked" :key="item.id" class="dock-chip" :class="{ me: item.id === id }"><span v-if="item.glyph" class="mdi">{{ glyph(item.glyph) }}</span><span v-else class="dock-pic"><i></i><i></i><i></i><i></i></span></span>
            <span v-if="!docked.length" class="dock-empty">{{ t('editor.pages.dock_mode_hidden') }}</span>
          </button>
        </div>
        <div class="bar-cap">
          <span class="bar-cap-av"><Icon :name="part === 'dock' ? 'view-dashboard-outline' : home ? 'home' : 'view-column-outline'" /></span>
          <span class="bar-cap-tx"><b>{{ part === 'dock' ? t('editor.pages.in_dock') : name(id) }}</b><small>{{ part === 'dock' ? t('editor.pages.in_dock_hint') : t('editor.pages.part_page_hint') }}</small></span>
        </div>
      </div>

      <div v-if="part === 'dock'" class="bar-part">
        <DockField :mode="dockMode" :icon="page.icon" :disabled="!scr.pageReady" @change="(value) => setPageDock(id, value.mode, value.icon)" />
      </div>
      <template v-else>
      <Section :title="t('editor.pages.sections.title')" icon="format-title">
        <div v-if="ownTitle" class="f">
          <span class="f-label"><label for="owned-page-title">{{ t('editor.pages.title') }}</label><HelpTip :text="t('editor.pages.title_hint')" /></span>
          <input id="owned-page-title" :value="pageTitleDraft.value.value" :placeholder="doc.document?.title"
            maxlength="60" @focus="doc.beginFieldEdit(`page:${id}`); pageTitleDraft.focus()" @blur="doc.endFieldEdit(); pageTitleDraft.blur()"
            @input="pageTitleDraft.input(($event.target as HTMLInputElement).value)" />
          <button type="button" class="disclosure" :aria-expanded="screenTitleOpen ? 'true' : 'false'" @click="screenTitleOpen = !screenTitleOpen">
            <Icon :name="screenTitleOpen ? 'chevron-down' : 'chevron-right'" />{{ t('editor.topbar.screen_name') }}
          </button>
        </div>
        <div v-if="!ownTitle || screenTitleOpen" class="f" :class="{ nested: ownTitle }">
          <span class="f-label"><label for="screen-title">{{ ownTitle ? t('editor.topbar.screen_name') : t('editor.topbar.name') }}</label><HelpTip v-if="ownTitle" id="screen-title-hint" :text="t('editor.topbar.screen_name_hint')" /></span>
          <input id="screen-title" :value="titleDraft.value.value" maxlength="60" :placeholder="t('editor.topbar.name_placeholder')"
            @focus="doc.beginFieldEdit('screen-title'); titleDraft.focus()" @blur="doc.endFieldEdit(); titleDraft.blur()"
            @input="titleDraft.input(($event.target as HTMLInputElement).value)" />
          <small v-if="scr.noTitle" class="help">{{ t('editor.topbar.no_title_hint') }}</small>
        </div>
      </Section>

      <Section :title="t('editor.pages.sections.navigation')" icon="gesture-swipe-horizontal">
        <div class="switch-row">
          <span class="sr-text"><span class="sr-label"><b>{{ t('editor.pages.is_home') }}</b><HelpTip :text="t('editor.pages.home_hint')" /></span></span>
          <span v-if="home" class="chip good"><Icon name="check" />{{ t('editor.pages.home_chip') }}</span>
          <button v-else type="button" class="btn quiet mini" :disabled="!scr.pageReady" @click="setHomePage(id)"><Icon name="home-outline" />{{ t('editor.pages.set_home') }}</button>
        </div>
        <SwitchRow class="page-check" :label="t('editor.pages.include_navigation')" :description="t('editor.pages.include_navigation_hint')"
          :model-value="!page.navigation.excludeFromPagination" :disabled="!scr.pageReady" @update:model-value="(on) => setPageExcluded(id, !on)" />
        <SwitchRow class="home-control" :label="t('editor.pages.home_control')" :description="t('editor.pages.home_control_hint')"
          :model-value="!!page.topbar.leading.length" :disabled="!scr.pageReady" @update:model-value="(on) => setPageHomeControl(id, on)" />
        <div v-if="count > 1" class="f">
          <span class="f-label"><span id="page-order-label">{{ t('editor.pages.order') }}</span><HelpTip :text="t('editor.pages.order_hint')" /></span>
          <Segmented id="page-order" :choices="orders" :value="index" aria-labelledby="page-order-label" @pick="(to) => movePage(index, Number(to))" />
        </div>
        <!-- The page's own id (docs/PAGES.md "A page's id"): what an automation names the page by, since its number is only its place. -->
        <div class="f page-id">
          <span class="f-label"><span>{{ t('editor.pages.automation_id') }}</span><HelpTip :text="t('editor.pages.automation_id_hint')" /></span>
          <div class="page-id-row">
            <code ref="idText" class="page-id-text">{{ id }}</code>
            <button type="button" class="btn quiet mini page-id-copy" @click="ui.copyText(id, idText, 'page_id')"><Icon name="content-copy" />{{ t('editor.pages.copy_id') }}</button>
          </div>
        </div>
      </Section>

      <Section v-if="doc.editorMode === 'advanced'" :title="t('editor.pages.view_map')" icon="sitemap-outline">
        <div class="f">
          <span class="f-label">{{ t('editor.pages.routes') }}</span>
          <button v-for="route in routes" :key="route.tileId" class="route-row" type="button" @click="editRoute(route.tileId)">
            <span class="route-page">{{ name(route.from) }}</span><Icon name="arrow-right" /><span class="route-page">{{ name(route.to) }}</span>
            <Icon name="chevron-right" class="route-end" />
          </button>
          <small v-if="!routes.length" class="help">{{ t('editor.pages.no_routes') }}</small>
        </div>
        <div class="switch-row">
          <span class="sr-text"><b>{{ t('editor.pages.map_position') }}</b></span>
          <span class="map-move" role="group" :aria-label="t('editor.pages.map_position')">
            <button v-for="[dx, dy, key, icon] in ([[-1, 0, 'left', 'chevron-left'], [0, -1, 'up', 'chevron-up'], [0, 1, 'down', 'chevron-down'], [1, 0, 'right', 'chevron-right']] as const)"
              :key="key" class="icon-btn" type="button" :aria-label="t(`editor.pages.${key}`)"
              @click="doc.moveWorkspacePage(id, point.x + dx, point.y + dy)"><Icon :name="icon" /></button>
          </span>
        </div>
        <button type="button" class="btn quiet" @click="doc.focusedPageId = id; doc.selectedPageId = id"><Icon name="pencil-outline" />{{ t('editor.pages.edit_page') }}</button>
      </Section>

      <div class="insp-actions">
        <button v-if="canCopy" class="btn quiet" type="button" @click="duplicateEditorPage(id, false)"><Icon name="content-duplicate" />{{ t('editor.pages.duplicate') }}</button>
        <button class="btn quiet" type="button" @click="duplicateEditorPage(id, true)"><Icon name="file-plus-outline" />{{ t('editor.pages.empty_copy') }}</button>
      </div>
      </template>
    </div>
    <div class="dr-foot">
      <button class="btn danger" type="button" :disabled="count < 2" @click="removePage(index)"><Icon name="delete-outline" />{{ t('editor.page.remove') }}</button>
      <span class="spacer"></span>
      <small v-if="tiles && count > 1" class="help">{{ t('editor.pages.tiles_go', tiles) }}</small>
    </div>
  </template>
</template>

<style scoped>
.nested { padding-left: 12px; border-left: 2px solid var(--line); }
.bar-preview { flex: 1; min-width: 0; border-radius: 6px; padding: 1px 2px; display: block; }
.bar-preview :deep(svg) { display: block; width: 100%; height: auto; }
.map-move { display: inline-flex; gap: 2px; padding: 2px; border-radius: 9px; background: var(--seg); }
.map-move .icon-btn { width: 28px; height: 28px; }
.route-row { display: flex; align-items: center; gap: 6px; padding: 7px 8px; border-radius: 8px; background: var(--surface-2); text-align: left; font-size: 12.5px; color: var(--ink-2); }
.route-row:hover { background: var(--seg); color: var(--ink); }
.route-row > .ui-icon { color: var(--accent); }
.route-page { padding: 1px 7px; border-radius: 6px; background: var(--surface); border: 1px solid var(--line); color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 40%; }
.route-end { margin-left: auto; color: var(--muted) !important; }
.page-id-row { display: flex; align-items: center; gap: 8px; min-width: 0; }
.page-id-text { flex: 1; min-width: 0; padding: 6px 8px; border-radius: 8px; background: var(--surface-2); color: var(--ink-2); font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; user-select: all; }
</style>
