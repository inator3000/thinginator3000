<script setup lang="ts">
import { GridOutline, ReorderFourOutline } from '@vicons/ionicons5'
import { SegmentedPicker } from '@inator/ui-kit/v2'
import type { ThingView } from '../lib/view'

const view = defineModel<ThingView>({ required: true })
const options = [
  { value: 'rows' as const, label: 'Rows', icon: ReorderFourOutline },
  { value: 'cards' as const, label: 'Cards', icon: GridOutline },
]
</script>

<template>
  <SegmentedPicker
    v-model="view"
    :options="options"
    aria-label="Rows or cards"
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
