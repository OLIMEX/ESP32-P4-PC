<script setup lang="ts">
// A choice that is on or off in a menu (Reka UI's checkbox item): a tick, what it is, and on the right a short hint (a
// count). Choosing it leaves the menu open, so several can be chosen in a row.
import { DropdownMenuCheckboxItem, DropdownMenuItemIndicator } from "reka-ui";
import Icon from "./Icon.vue";
defineProps<{ hint?: string; disabled?: boolean }>();
const on = defineModel<boolean>({ default: false });
</script>

<template>
  <DropdownMenuCheckboxItem v-model="on" class="ui-menu-item ui-menu-check" :disabled="disabled" @select="(e: Event) => e.preventDefault()">
    <span class="ui-menu-tick"><DropdownMenuItemIndicator><Icon name="check" /></DropdownMenuItemIndicator></span>
    <span class="ui-menu-text"><slot /></span>
    <small v-if="hint" class="ui-menu-end">{{ hint }}</small>
  </DropdownMenuCheckboxItem>
</template>
