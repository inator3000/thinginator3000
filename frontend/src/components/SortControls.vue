<script setup lang="ts">
import { ArrowDownOutline, ArrowUpOutline } from '@vicons/ionicons5'
import { SegmentedPicker, SelectChip } from '@inator/ui-kit'
import type { ThingSortDirection, ThingSortField, ThingSortState } from '../lib/view'

defineProps<{ sort: ThingSortState }>()

const fields: { value: ThingSortField; label: string; menuLabel: string }[] = [
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
]
const directions: {
  value: ThingSortDirection
  label: string
  icon: typeof ArrowUpOutline
}[] = [
  { value: 'asc', label: 'Asc', icon: ArrowUpOutline },
  { value: 'desc', label: 'Desc', icon: ArrowDownOutline },
]
</script>

<template>
  <div class="t-sort">
    <span class="t-muted t-sort__caption">Sort</span>
    <SelectChip
      :model-value="sort.field.value"
      :options="fields"
      aria-label="Sort by"
      @update:model-value="sort.pick"
    />
    <SegmentedPicker
      v-model="sort.direction.value"
      :options="directions"
      aria-label="Sort direction"
      size="small"
      fit="content"
    />
  </div>
</template>
