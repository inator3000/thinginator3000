<script setup lang="ts">
import { SelectChip, SortDirectionButton } from '@inator/ui-kit/v2'
import { computed } from 'vue'
import type { Ref } from 'vue'
import type { StoredSort, ThingSortField } from '../lib/view'

const props = withDefaults(
  defineProps<{
    sort: StoredSort & { column?: Ref<string | null> }
    /** The header's words of the table column the list is sorted by, while it is one. */
    columnLabel?: string
    /** The search's own `sort:` terms (`sort:server.ram:desc`), while it has them: they order
     * the list, the menu says so and a pick in it takes them out (`leave-search`). */
    fromSearch?: string
  }>(),
  { columnLabel: '', fromSearch: '' },
)
const emit = defineEmits<{ 'leave-search': [] }>()

const FROM_SEARCH = 'search'
const FIELDS: { value: ThingSortField; label: string; menuLabel: string }[] = [
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'bought', label: 'Bought', menuLabel: 'Bought' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
  { value: 'warranty', label: 'Warranty', menuLabel: 'Warranty ends' },
]
const column = computed(() => props.sort.column?.value ?? null)
const fields = computed<{ value: string; label: string; menuLabel: string; disabled?: boolean }[]>(
  () => [
    ...FIELDS.filter((field) => props.sort.offered.value.includes(field.value)),
    // A table column's sort shows as one more, chosen, row.
    ...(column.value && !props.fromSearch
      ? [
          {
            value: column.value,
            label: props.columnLabel || column.value,
            menuLabel: props.columnLabel || column.value,
          },
        ]
      : []),
    // The search's sort: chosen, and only left by picking another.
    ...(props.fromSearch
      ? [{ value: FROM_SEARCH, label: 'From search', menuLabel: 'From search', disabled: true }]
      : []),
  ],
)
const chosen = computed(() =>
  props.fromSearch ? FROM_SEARCH : (column.value ?? props.sort.field.value),
)
function pick(value: string) {
  if (value === FROM_SEARCH || (!props.fromSearch && value === column.value)) return
  if (props.fromSearch) emit('leave-search')
  props.sort.pick(value as ThingSortField)
}
</script>

<template>
  <div
    class="t-sort"
    :title="fromSearch ? `Sorted by ${fromSearch} in the search` : undefined"
    :data-from-search="fromSearch || undefined"
  >
    <span class="t-muted t-sort__caption">Sort</span>
    <SelectChip
      :model-value="chosen"
      :options="fields"
      aria-label="Sort by"
      @update:model-value="pick"
    />
    <!-- The search's terms say their own direction. -->
    <SortDirectionButton v-if="!fromSearch" v-model="sort.direction.value" />
  </div>
</template>
