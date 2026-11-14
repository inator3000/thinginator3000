<script setup lang="ts">
import { ArrowDownOutline, ArrowUpOutline } from '@vicons/ionicons5'
import { SegmentedPicker, SelectChip } from '@inator/ui-kit/v2'
import { computed } from 'vue'
import type { Ref } from 'vue'
import type { StoredSort, ThingSortDirection, ThingSortField } from '../lib/view'

const props = withDefaults(
  defineProps<{
    sort: StoredSort & { column?: Ref<string | null> }
    /** The header's words of the table column the list is sorted by, while it is one. */
    columnLabel?: string
  }>(),
  { columnLabel: '' },
)

const FIELDS: { value: ThingSortField; label: string; menuLabel: string }[] = [
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
  { value: 'warranty', label: 'Warranty', menuLabel: 'Warranty ends' },
]
const column = computed(() => props.sort.column?.value ?? null)
const fields = computed<{ value: string; label: string; menuLabel: string }[]>(() => [
  ...FIELDS.filter((field) => props.sort.offered.value.includes(field.value)),
  // A table column's sort shows as one more, chosen, row.
  ...(column.value
    ? [
        {
          value: column.value,
          label: props.columnLabel || column.value,
          menuLabel: props.columnLabel || column.value,
        },
      ]
    : []),
])
function pick(value: string) {
  if (value !== column.value) props.sort.pick(value as ThingSortField)
}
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
      :model-value="column ?? sort.field.value"
      :options="fields"
      aria-label="Sort by"
      @update:model-value="pick"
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
