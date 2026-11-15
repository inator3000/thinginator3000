<script setup lang="ts">
import { icons, SegmentedPicker, SelectChip } from '@inator/ui-kit/v2'
import { computed } from 'vue'
import type { Ref } from 'vue'
import type { StoredSort, ThingSortDirection, ThingSortField } from '../lib/view'

const props = withDefaults(
  defineProps<{
    sort: StoredSort & {
      column?: Ref<string | null>
      sortBy?: (key: string, direction: ThingSortDirection) => void
    }
    /** The header's words of the table column the list is sorted by, while it is one. */
    columnLabel?: string
    /** Class fields offered beside the built-in sorts (`server.ram`), with their words. */
    fieldSorts?: { value: string; label: string; menuLabel: string }[]
  }>(),
  { columnLabel: '', fieldSorts: () => [] },
)

const FIELDS: { value: ThingSortField; label: string; menuLabel: string }[] = [
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'bought', label: 'Bought', menuLabel: 'Bought' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
  { value: 'warranty', label: 'Warranty', menuLabel: 'Warranty ends' },
]
const column = computed(() => props.sort.column?.value ?? null)
const fields = computed<{ value: string; label: string; menuLabel: string }[]>(() => [
  ...FIELDS.filter((field) => props.sort.offered.value.includes(field.value)),
  ...(props.sort.sortBy ? props.fieldSorts : []),
  // A table column's sort shows as one more, chosen, row.
  ...(column.value && !props.fieldSorts.some((field) => field.value === column.value)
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
  if (value === column.value) return
  // A class field sorts from the smallest, as its column's header does.
  if (props.sort.sortBy && props.fieldSorts.some((field) => field.value === value))
    props.sort.sortBy(value, 'asc')
  else props.sort.pick(value as ThingSortField)
}
const directions: {
  value: ThingSortDirection
  label: string
  icon: typeof icons.up
}[] = [
  { value: 'asc', label: 'Asc', icon: icons.up },
  { value: 'desc', label: 'Desc', icon: icons.down },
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
