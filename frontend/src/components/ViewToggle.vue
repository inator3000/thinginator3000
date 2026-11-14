<script setup lang="ts">
import { GridOutline, ListOutline, ReorderFourOutline } from '@vicons/ionicons5'
import { SegmentedPicker } from '@inator/ui-kit/v2'
import { computed } from 'vue'
import type { ThingView } from '../lib/view'

const props = withDefaults(defineProps<{ table?: boolean }>(), { table: false })
const view = defineModel<ThingView>({ required: true })
const options = computed(() => [
  { value: 'rows' as const, label: 'Rows', icon: ReorderFourOutline },
  { value: 'cards' as const, label: 'Cards', icon: GridOutline },
  ...(props.table ? [{ value: 'table' as const, label: 'Table', icon: ListOutline }] : []),
])
</script>

<template>
  <SegmentedPicker
    v-model="view"
    :options="options"
    :aria-label="table ? 'Rows, cards or table' : 'Rows or cards'"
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
