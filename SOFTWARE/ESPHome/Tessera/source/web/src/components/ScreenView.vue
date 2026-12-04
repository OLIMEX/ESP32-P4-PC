<script setup lang="ts">
// One screen: the head with its name, the Layout, Settings and Plugins tabs, one pill for its state (ScreenStatus.vue)
// and the one filled key, Save & send, while something is unsaved; under it the tab's view and the inspector in a column
// on the right (docs/PAGES.md, "The head and the toolbar").
import { useEventListener, useFileDialog } from "@vueuse/core";
import { computed, provide, ref, watch } from "vue";
import { t } from "../i18n";
import { needsUpdate, restarting, restartingText } from "../model/screen-status";
import { isEditableTarget } from "../composables/isEditableTarget";
import { useConfirm } from "../composables/useConfirm";
import LayoutBotKey from "./LayoutBotKey.vue";
import LayoutView from "./LayoutView.vue";
import SettingsTab from "./SettingsTab.vue";
import ScreenStatus from "./ScreenStatus.vue";
import ScreenPluginsTab from "./ScreenPluginsTab.vue";
import Drawer from "./Drawer.vue";
import FeedbackPanel from "./FeedbackPanel.vue";
import PluginRatingCard from "./PluginRatingCard.vue";
import PluginSuggestCard from "./PluginSuggestCard.vue";
import BoardStepCard from "./BoardStepCard.vue";
import BoardStepDialog from "./steps/BoardStepDialog.vue";
import { KINDS as STEP_KINDS } from "./steps/kinds";
import Icon from "./ui/Icon.vue";
import UiMenu from "./ui/UiMenu.vue";
import UiMenuItem from "./ui/UiMenuItem.vue";
import UiMenuLabel from "./ui/UiMenuLabel.vue";
import UiMenuSeparator from "./ui/UiMenuSeparator.vue";
import UiMenuSub from "./ui/UiMenuSub.vue";
import { useUiStore } from "../stores/ui";
import { useBuildsStore } from "../stores/builds";
import { usePluginsStore } from "../stores/plugins";
import { useScreenStore } from "../stores/screen";
import { useSessionStore } from "../stores/session";
import { useInventoryStore } from "../stores/inventory";
import { removeTile } from "../editor/tiles";
import { copiedTiles, copyChosen, cutChosen, pasteCopied, removeTiles, selectPage } from "../editor/clipboard";
import { useDocumentStore } from "../stores/document";
import { useInspectorStore } from "../stores/inspector";

const ui = useUiStore();
// The library stands in a pane of its own under the page: LayoutView.vue moves it into this view's dock.
provide("libraryDock", true);
// A part of the Settings tab is in the address (`?settings=<part>`): an address with one opens the tab, and leaving the
// tab takes the part out of the address again, in place, so Back does not walk through it.
watch(() => ui.screenSettingsPart, (part) => { if (part) ui.tab = "settings"; }, { immediate: true });
watch(() => ui.tab, (tab) => { if (tab !== "settings" && ui.screenSettingsPart) ui.openScreenSettings(null, { replace: true }); });
const builds = useBuildsStore();
const plugins = usePluginsStore();
const scr = useScreenStore();
const session = useSessionStore();
const inv = useInventoryStore();
const doc = useDocumentStore();
const insp = useInspectorStore();

const screen = computed(() => scr.currentScreen!);
const statusText = computed(() => screen.value.virtual ? t("editor.preview.virtual") : screen.value.online
  ? `${screen.value.delivery} · ${screen.value.status}`
  : restarting(screen.value, builds.building(screen.value)) ? restartingText() : t("editor.screen_view.offline"));
// The pill says whether the screen is there in one word; the details of its delivery stay in its tooltip.
// A screen away because its update restarts it says so (model/screen-status.ts restarting), not "offline".
const away = computed(() => !screen.value.online && !restarting(screen.value, builds.building(screen.value)));
const statusKind = computed(() => away.value ? "off" : !screen.value.online ? "update" : screen.value.in_sync ? "good" : "update");
const statusWord = computed(() => away.value ? t("editor.common.offline") : !screen.value.online ? t("editor.update.restarting_short") : screen.value.in_sync ? t("editor.common.online") : t("editor.screen_view.sending"));
const updateReady = computed(() => needsUpdate(screen.value) && screen.value.online && screen.value.update?.profile && screen.value.update?.host);
const others = computed(() => inv.inventory.screens.filter((s) => s.id !== screen.value.id && s.layout?.tiles?.length));
function closeMenu() { ui.menuOpen = false; }
// The board's own steps (docs/BOARD_STEPS.md): each in the menu, done or not, and the one that is open in its window.
// The window keeps its step while it is open, so one that turns done under it shows its last page.
const boardSteps = computed(() => (screen.value.steps || []).filter((step) => STEP_KINDS[step.kind]));
const stepOpen = ref(false), stepShown = ref<string | null>(null);
const stepInWindow = computed(() => boardSteps.value.find((step) => step.id === stepShown.value) || null);
function openStep(id: string) { stepShown.value = id; stepOpen.value = true; }
function openOverride() {
  closeMenu();
  ui.openOverride(screen.value.update?.profile || null);
}
function openReport() {
  closeMenu();
  ui.openReport(screen.value.id);
}
function inspectAll() {
  closeMenu();
  doc.selectedTileId = null;
  insp.inspector = { kind: "inspect" };
}
const { confirm, prompt, question } = useConfirm();
async function copyFrom(id: string) {
  closeMenu();
  if (doc.dirty && !(await confirm(t("editor.screen_view.confirm.copy"), { confirm: t("editor.confirm.replace_layout"), danger: true }))) return;
  doc.copyLayoutFrom(id);
}
// Import: the browser's file chooser for a layout file, the same file again as often as it is chosen.
const chooser = useFileDialog({ accept: "application/json,.json", multiple: false, reset: true });
chooser.onChange(async (files) => {
  const file = files?.[0];
  if (!file) return;
  if (doc.dirty && !(await confirm(t("editor.screen_view.confirm.import"), { confirm: t("editor.confirm.replace_layout"), danger: true }))) return;
  doc.importLayout(await file.text());
});
function pickFile() { closeMenu(); chooser.open(); }
// The phone's menu (app 0.4.40) holds what the toolbar and the tabs hold on a wider page.
function phoneBack() {
  if (ui.tab !== "layout") { ui.tab = "layout"; return; }
  session.goHome();
}
const phoneStatus = computed(() => away.value ? t("editor.common.offline") : !screen.value.online ? t("editor.update.restarting_short")
  : doc.dirty ? t("editor.phone.not_sent") : screen.value.in_sync ? t("editor.phone.on_screen") : t("editor.screen_view.sending"));
function phoneSettings() { closeMenu(); insp.closeInspector(); ui.tab = "settings"; }
async function phoneRename() {
  closeMenu();
  const name = await prompt(t("editor.sidebar.rename.label"), screen.value.name, { confirm: t("editor.sidebar.rename.button") });
  if (name && name.trim() && name.trim() !== screen.value.name) scr.renameScreen(screen.value, name.trim());
}
const full = computed(() => (doc.layout?.tiles.length || 0) >= doc.tileLimit);
function phoneAdd() { insp.forgetCell(); insp.closeInspector(); ui.addSheet = true; }
// Escape belongs to the innermost thing open (app 0.4.32): a list of choices or a menu closes and the inspector under it
// stays. Whether one was open is read before it closes, in the capture phase, since it is gone by the time the key
// reaches this handler.
let popoverEscape = false;
function beforeKey(e: KeyboardEvent) {
  popoverEscape = e.key === "Escape" && Boolean(document.querySelector(".ui-popover"));
}
function onKey(e: KeyboardEvent) {
  // A question of the editor's (ConfirmDialog) keeps every key to itself until it is answered.
  if (question.value) return;
  if (e.key === "Escape") {
    if (popoverEscape) return;
    if (ui.menuOpen) closeMenu();
    else if (ui.palette) return;
    // In the inspector Escape goes one step out (stores/inspector.ts escape): an open icon choice, a tile's actions or
    // another entity first, also from their search.
    else if (insp.inspector && (insp.iconPickerOpen || insp.actionPickerOpen || insp.entityPickerOpen || !(e.target as HTMLElement)?.closest?.(".picker"))) insp.escape();
  } else if ((e.key === "Delete" || e.key === "Backspace") && !e.defaultPrevented && insp.chosenTiles.length && !isEditableTarget(e.target) && !inMenu(e)) {
    // The selected tile goes, as a selected object does in Keynote (app 0.4.32), and so do several chosen together; Undo
    // brings them back.
    e.preventDefault();
    if (insp.inspector?.kind === "tiles") removeTiles(insp.chosenTiles);
    else removeTile(insp.chosenTiles[0]);
  } else if (clipboardKey(e)) {
    // Copy, cut and paste tiles, and every tile of the page chosen, as in Keynote: on the layout, never in a field, and a
    // copy only while no text of the page is selected, which the browser copies instead.
    const key = e.key.toLowerCase(), chosen = insp.chosenTiles.length > 0, text = Boolean(window.getSelection()?.toString());
    if (key === "c" && chosen && !text) { e.preventDefault(); copyChosen(); }
    else if (key === "x" && chosen && !text) { e.preventDefault(); cutChosen(); }
    else if (key === "v") { e.preventDefault(); void pasteCopied(); }
    else if (key === "a") { e.preventDefault(); selectPage(); }
  } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") {
    e.preventDefault();
    if (doc.dirty) doc.save();
  } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "z" && !isEditableTarget(e.target)) {
    e.preventDefault();
    if (e.shiftKey) doc.redo(); else doc.undo();
  }
}
const inMenu = (e: KeyboardEvent) => Boolean((e.target as HTMLElement)?.closest?.("select, [role='menu'], dialog"));
// ⌘ or Ctrl with C, X, V or A, meant for the tiles: on the layout, with no field, menu or question in the way.
function clipboardKey(e: KeyboardEvent) {
  return (e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && ["c", "x", "v", "a"].includes(e.key.toLowerCase()) && !e.defaultPrevented
    && ui.tab === "layout" && !ui.route && !ui.palette && Boolean(doc.layout) && (!isEditableTarget(e.target) || pasteOverSearch(e)) && !inMenu(e);
}
// A cell marked on the page puts the cursor in the library's search, to find a tile for it (DevicePage.vue pickCell).
// ⌘V there, while nothing is typed in it, is meant for that cell or for the tiles chosen on the page (GitHub #474): the
// copied tiles are pasted, not the text. Once something is typed, the field takes the paste as any field does.
const pasteOverSearch = (e: KeyboardEvent) => e.key.toLowerCase() === "v" && (e.target as HTMLElement | null)?.id === "search" && !ui.search
  && (insp.insertAt >= 0 || insp.chosenTiles.length > 0) && Boolean(copiedTiles());
useEventListener(document, "keydown", beforeKey, { capture: true });
useEventListener(document, "keydown", onKey);
</script>

<template>
  <!-- Three panes on the app's ground (docs/PAGES.md, "The panes"): the page, the library under it (LayoutView.vue puts
       it in its dock) and the inspector beside both. -->
  <div class="screen-shell">
  <section class="pane">
  <header class="main-head">
    <span v-if="ui.phone" class="phone-lead">
      <button type="button" class="icon-btn phone-menu-key" id="phone-menu" :aria-label="t('editor.phone.menu')" @click="ui.sideOpen = true"><Icon name="menu" /></button>
      <button type="button" class="phone-back" @click="phoneBack">
        <Icon name="chevron-left" />{{ ui.tab !== "layout" ? t("editor.screen_view.tabs.layout") : t("editor.phone.screens") }}
      </button>
    </span>
    <div class="head-title">
      <h1 id="screen-name">{{ screen.name }}</h1>
      <p v-if="ui.phone" class="phone-status" :class="{ dirty: doc.dirty }" :title="statusText"><span class="dot" :class="statusKind"></span>{{ phoneStatus }}</p>
    </div>
    <div v-if="!ui.phone" class="seg tabs" role="tablist" :aria-label="screen.name">
      <!-- A tab's word is a part of its own: where the head is too narrow for the three words beside the screen's state,
           the tabs are their icons (.tab-word in app.css), and the word stays the tab's name and its tip. -->
      <button type="button" id="tab-layout" role="tab" :aria-pressed="ui.tab === 'layout' ? 'true' : 'false'" :aria-selected="ui.tab === 'layout'"
        :aria-label="t('editor.screen_view.tabs.layout')" :title="t('editor.screen_view.tabs.layout')" @click="ui.tab = 'layout'">
        <Icon name="view-dashboard-outline" /><span class="tab-word">{{ t("editor.screen_view.tabs.layout") }}</span>
      </button>
      <button v-if="!screen.virtual || doc.gridWay" type="button" id="tab-settings" role="tab" :aria-pressed="ui.tab === 'settings' ? 'true' : 'false'" :aria-selected="ui.tab === 'settings'"
        :aria-label="t('editor.screen_view.tabs.settings')" :title="t('editor.screen_view.tabs.settings')" @click="ui.tab = 'settings'; insp.closeInspector()">
        <Icon name="cog-outline" /><span class="tab-word">{{ t("editor.screen_view.tabs.settings") }}</span>
      </button>
      <button v-if="!screen.virtual && plugins.pluginsEnabled" type="button" id="tab-plugins" role="tab" :aria-pressed="ui.tab === 'plugins' ? 'true' : 'false'" :aria-selected="ui.tab === 'plugins'"
        :aria-label="t('editor.screen_view.tabs.plugins')" :title="t('editor.screen_view.tabs.plugins')" @click="ui.tab = 'plugins'; insp.closeInspector()">
        <Icon name="puzzle-outline" /><span class="tab-word">{{ t("editor.screen_view.tabs.plugins") }}</span>
        <span v-if="builds.buildOf(screen)?.by === 'plugins'" class="spin small" role="img" :aria-label="t('editor.build.plugins')"></span>
      </button>
    </div>
    <div class="head-right">
      <!-- One pill for the screen's state, the worst that is going on; the rest is behind it (ScreenStatus.vue). -->
      <ScreenStatus v-if="!ui.phone" :screen="screen" :away="away" :word="statusWord" :kind="statusKind" :detail="statusText" />
      <button v-if="doc.dirty && !ui.phone" id="save" type="button" class="btn primary" :disabled="doc.busy" title="⌘S" @click="doc.save()">
        <span v-if="doc.busy" class="spin small"></span>{{ doc.busy ? t("editor.common.saving") : t(screen.virtual ? "editor.preview.save" : "editor.common.save_send") }}
      </button>
      <UiMenu v-model:open="ui.menuOpen" width="264px">
        <template #trigger>
          <button id="more" type="button" class="icon-btn" :aria-label="t('editor.screen_view.more')"><Icon name="dots-horizontal" /></button>
        </template>
        <template v-if="ui.phone && doc.layout">
          <div class="phone-menu-row" role="group">
            <button type="button" role="menuitem" @click="closeMenu(); ui.tab = 'layout'; ui.previewOpen = true"><Icon name="play" />{{ t("editor.pages.preview") }}</button>
            <button type="button" role="menuitem" :disabled="!doc.undoCount" :title="doc.undoWhat ? t('editor.undo.undo', { what: doc.undoWhat }) : undefined" @click="doc.undo"><Icon name="undo" />{{ t("editor.common.undo") }}</button>
            <button type="button" role="menuitem" :disabled="!doc.redoCount" :title="doc.redoWhat ? t('editor.undo.redo', { what: doc.redoWhat }) : undefined" @click="doc.redo"><Icon name="redo" />{{ t("editor.pages.redo") }}</button>
          </div>
          <UiMenuItem icon="file-plus-outline" @select="ui.tab = 'layout'; ui.pageWizardOpen = true">{{ t("editor.layout.add_page") }}</UiMenuItem>
          <UiMenuItem icon="view-column-outline" @select="ui.tab = 'layout'; ui.pagesSheet = true">{{ t("editor.phone.pages_order") }}</UiMenuItem>
          <UiMenuItem icon="page-layout-header" @select="ui.tab = 'layout'; insp.openBar(0, doc.barPage)">{{ t("editor.page.edit_bar") }}</UiMenuItem>
          <UiMenuSeparator />
          <UiMenuItem v-if="!screen.virtual || doc.gridWay" icon="cog-outline" @select="phoneSettings">{{ t("editor.screen_view.tabs.settings") }}</UiMenuItem>
          <UiMenuItem v-if="!screen.virtual && plugins.pluginsEnabled" icon="puzzle-outline" @select="closeMenu(); insp.closeInspector(); ui.tab = 'plugins'">{{ t("editor.screen_view.tabs.plugins") }}</UiMenuItem>
          <UiMenuItem v-if="!screen.virtual" icon="pencil-outline" @select="phoneRename">{{ t("editor.sidebar.rename.button") }}</UiMenuItem>
          <UiMenuSeparator />
        </template>
        <UiMenuLabel>{{ t("editor.screen_view.menu.group_screen") }}</UiMenuLabel>
        <UiMenuItem id="identify" icon="monitor-eye" :hint="t('editor.screen_view.menu.identify_hint')" :disabled="!scr.canAlert(screen) || !screen.online"
          :title="scr.canAlert(screen) ? '' : t('editor.screen_view.menu.identify_needs')" @select="scr.identify(screen)">{{ t("editor.screen_view.menu.identify") }}</UiMenuItem>
        <UiMenuItem id="inspect" icon="database-search-outline" @select="inspectAll">{{ t("editor.common.read_current_data") }}</UiMenuItem>
        <UiMenuItem v-if="!screen.virtual" id="report-screen" icon="help-circle-outline" @select="openReport">{{ t("editor.report.button") }}</UiMenuItem>
        <UiMenuItem v-if="updateReady" id="update-screen" icon="update" :hint="screen.update?.target" @select="builds.startUpdate(screen)">{{ t("editor.screen_view.menu.update") }}</UiMenuItem>
        <UiMenuSeparator />
        <UiMenuLabel>{{ t("editor.screen_view.menu.group_layout") }}</UiMenuLabel>
        <UiMenuSub id="copy-layout" icon="content-copy" :label="t('editor.screen_view.menu.copy')" :disabled="!others.length"
          :hint="others.length ? t('editor.screen_view.menu.copy_screens', others.length) : t('editor.screen_view.menu.copy_none')">
          <UiMenuItem v-for="other in others" :key="other.id" icon="monitor-dashboard" :hint="t('editor.screen_view.menu.copy_tiles', other.layout.tiles.length)" @select="copyFrom(other.id)">{{ other.name }}</UiMenuItem>
        </UiMenuSub>
        <UiMenuItem id="export-layout" icon="tray-arrow-down" hint="JSON" @select="doc.exportLayout()">{{ t("editor.screen_view.menu.export") }}</UiMenuItem>
        <UiMenuItem id="import-layout" icon="tray-arrow-up" hint="JSON" @select="pickFile">{{ t("editor.screen_view.menu.import") }}</UiMenuItem>
        <UiMenuSeparator />
        <UiMenuLabel>{{ t("editor.screen_view.menu.group_advanced") }}</UiMenuLabel>
        <UiMenuItem id="open-override" icon="code-braces" :disabled="!screen.update?.profile" :title="screen.update?.profile ? '' : t('editor.screen_view.menu.override_none')" @select="openOverride">{{ t("editor.screen_view.menu.override") }}</UiMenuItem>
        <UiMenuItem icon="flash" @select="ui.go('#firmware')">{{ t("editor.nav.firmware") }}</UiMenuItem>
        <UiMenuItem v-for="step in boardSteps" :key="step.id" :id="`board-step-${step.id}`" icon="chip" :hint="step.found || t('editor.steps.not_done')" @select="openStep(step.id)">{{ t(`editor.steps.${step.id}.menu`) }}</UiMenuItem>
        <template v-if="ui.narrowPhone">
          <UiMenuSeparator />
          <UiMenuItem v-if="ui.phone" icon="monitor-dashboard" @select="ui.setFullEditor(true)">{{ t("editor.phone.full_editor") }}</UiMenuItem>
          <UiMenuItem v-else icon="cellphone" @select="ui.setFullEditor(false)">{{ t("editor.phone.simple_editor") }}</UiMenuItem>
        </template>
      </UiMenu>
    </div>
  </header>
  <FeedbackPanel v-if="screen.feedback?.available" :key="`card-${screen.id}`" :screen="screen" mode="card" />
  <!-- Stars for a plugin it runs (docs/PLUGINS.md, "Likes, ratings and counting"), never at once with the card above. -->
  <PluginRatingCard v-if="inv.pluginsEnabled" :key="`rate-${screen.id}`" :screen="screen" />
  <!-- A plugin for hardware its board has (docs/PLUGINS.md, "Plugins a board starts with"), asked once. -->
  <PluginSuggestCard v-if="inv.pluginsEnabled" :key="`suggest-${screen.id}`" :screen="screen" />
  <!-- A step of its board that is not done (docs/BOARD_STEPS.md), as a second chip that takes a firmware of its own. -->
  <BoardStepCard :key="`step-${screen.id}`" :screen="screen" @open="openStep" />
  <BoardStepDialog v-model:open="stepOpen" :step="stepInWindow" :screen="screen" />
  <div class="body" id="body">
    <div class="work">
      <LayoutView v-if="ui.tab === 'layout'" />
      <SettingsTab v-else-if="ui.tab === 'settings'" />
      <ScreenPluginsTab v-else />
    </div>
  </div>
  </section>
  <div class="library-dock" id="library-dock"></div>
  <Drawer />
  </div>
  <!-- The phone's one button (app 0.4.40): add a tile, and once something changed, send it to the screen. Layoutbot's key
       stands before it (docs/LAYOUTBOT.md). -->
  <div v-if="ui.phone && ui.tab === 'layout' && doc.layout" class="phone-dock">
    <LayoutBotKey v-if="!ui.previewOpen" docked />
    <button type="button" id="phone-add" class="btn" :class="doc.dirty ? 'soft square' : 'primary'" :disabled="full"
      :aria-label="t('editor.phone.add_tile')" :title="full ? t('editor.library.full', doc.tileLimit) : ''" @click="phoneAdd">
      <Icon name="plus" /><span v-if="!doc.dirty">{{ t("editor.phone.add_tile") }}</span>
    </button>
    <button v-if="doc.dirty" type="button" id="save" class="btn primary" :disabled="doc.busy" @click="doc.save()">
      <span v-if="doc.busy" class="spin small"></span><Icon v-else name="tray-arrow-up" />{{ doc.busy ? t("editor.common.saving") : t(screen.virtual ? "editor.preview.save" : "editor.common.save_send") }}
    </button>
  </div>
</template>
