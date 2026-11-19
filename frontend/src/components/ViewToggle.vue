<script setup lang="ts">
import { icons, SegmentedPicker } from '@inator/ui-kit/v2'
import { computed } from 'vue'
import type { ThingView } from '../lib/view'

// `iconOnly="phone"`: on a phone the segments are their icons alone, each
// named and titled by its view (a toolbar with no room for the words).
const props = withDefaults(defineProps<{ table?: boolean; iconOnly?: boolean | 'phone' }>(), {
  table: false,
  iconOnly: false,
})
const view = defineModel<ThingView>({ required: true })
const options = computed(() => [
  { value: 'rows' as const, label: 'Rows', icon: icons.rowsView },
  { value: 'cards' as const, label: 'Cards', icon: icons.cardsView },
  ...(props.table ? [{ value: 'table' as const, label: 'Table', icon: icons.tableView }] : []),
])
</script>

<template>
  <SegmentedPicker
    v-model="view"
    :options="options"
    :aria-label="table ? 'Rows, cards or table' : 'Rows or cards'"
    :icon-only="iconOnly"
    size="small"
    fit="content"
    class="t-view-toggle"
  />
</template>

<style scoped>
.t-view-toggle {
  flex: none;
  width: auto;
}
</style>
