<script setup lang="ts">
import { SelectChip, SortDirectionButton } from '@inator/ui-kit/v2'
import { computed } from 'vue'
import type { SortModel } from '../lib/view'

const props = withDefaults(
  defineProps<{
    sort: SortModel
    /** The words for a sort that is none of the menu's fields (a table column's header, a class field's name). */
    label?: string
  }>(),
  { label: '' },
)

const FIELDS: { value: string; label: string; menuLabel: string }[] = [
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'bought', label: 'Bought', menuLabel: 'Bought' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
  { value: 'warranty', label: 'Warranty', menuLabel: 'Warranty ends' },
]
const chosen = computed(() => props.sort.field.value)
const fields = computed(() => {
  const offered = FIELDS.filter((field) => props.sort.offered.value.includes(field.value))
  // Any other sort shows as one more, chosen, row.
  if (offered.some((field) => field.value === chosen.value)) return offered
  const words = props.label || chosen.value
  return [...offered, { value: chosen.value, label: words, menuLabel: words }]
})
function pick(value: string) {
  if (value !== chosen.value) props.sort.pick(value)
}
</script>

<template>
  <div class="t-sort">
    <span class="t-muted t-sort__caption">Sort</span>
    <SelectChip
      :model-value="chosen"
      :options="fields"
      aria-label="Sort by"
      @update:model-value="pick"
    />
    <SortDirectionButton v-model="sort.direction.value" />
  </div>
</template>
