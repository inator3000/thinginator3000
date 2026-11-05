<script setup lang="ts">
import { ArrowDownOutline, ArrowUpOutline } from '@vicons/ionicons5'
import { SelectChip } from '@inator/ui-kit'
import { SegmentedPicker } from '@inator/ui-kit/v2'
import { computed } from 'vue'
import type { StoredSort, ThingSortDirection, ThingSortField } from '../lib/view'

const props = defineProps<{ sort: StoredSort }>()

const FIELDS: { value: ThingSortField; label: string; menuLabel: string }[] = [
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
  { value: 'warranty', label: 'Warranty', menuLabel: 'Warranty ends' },
]
const fields = computed(() =>
  FIELDS.filter((field) => props.sort.offered.value.includes(field.value)),
)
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
