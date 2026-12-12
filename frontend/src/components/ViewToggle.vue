<script setup lang="ts">
import { icons, SegmentedPicker } from '@inator3000/ui-kit/v2'
import { computed } from 'vue'
import type { ThingView } from '../lib/view'

// `iconOnly="phone"`: on a phone the segments are their icons alone, each
// named and titled by its view (a toolbar with no room for the words).
// `tree`: the Things page, whose first view is the tree (rows elsewhere).
const props = withDefaults(
  defineProps<{ table?: boolean; iconOnly?: boolean | 'phone'; tree?: boolean }>(),
  {
    table: false,
    tree: false,
    iconOnly: false,
  },
)
const view = defineModel<ThingView>({ required: true })
const options = computed(() => [
  props.tree
    ? { value: 'tree' as const, label: 'Tree', icon: icons.treeView }
    : { value: 'rows' as const, label: 'Rows', icon: icons.rowsView },
  { value: 'cards' as const, label: 'Cards', icon: icons.cardsView },
  ...(props.table ? [{ value: 'table' as const, label: 'Table', icon: icons.tableView }] : []),
])
</script>

<template>
  <SegmentedPicker
    v-model="view"
    :options="options"
    :aria-label="table ? `${options[0]?.label}, cards or table` : `${options[0]?.label} or cards`"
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
