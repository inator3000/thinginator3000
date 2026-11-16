<script setup lang="ts">
import { SelectChip, SortDirectionButton } from '@inator/ui-kit/v2'
import { computed } from 'vue'
import type { SortModel } from '../lib/view'

const props = defineProps<{ sort: SortModel }>()

const FIELDS: { value: string; label: string; menuLabel: string }[] = [
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'bought', label: 'Bought', menuLabel: 'Bought' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
  { value: 'warranty', label: 'Warranty', menuLabel: 'Warranty ends' },
]
const chosen = computed(() => props.sort.field.value)
const offered = computed(() =>
  FIELDS.filter((field) => props.sort.offered.value.includes(field.value)),
)
// Any other sort (a class field's, a column's) shows as one more, chosen, row: Custom.
const custom = computed(() => !offered.value.some((field) => field.value === chosen.value))
const fields = computed(() =>
  custom.value
    ? [...offered.value, { value: chosen.value, label: 'Custom', menuLabel: 'Custom' }]
    : offered.value,
)
// What Custom stands for, as the search says it: in the chip's name ("Sort by
// (sort:price:desc): Custom") and its title, not in a tip beside it, which
// widened the row when it came (Misaka 20:10).
const term = computed(() =>
  custom.value
    ? `sort:${chosen.value}${props.sort.direction.value === 'desc' ? ':desc' : ''}`
    : undefined,
)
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
      :aria-label="term ? `Sort by (${term})` : 'Sort by'"
      :title="term ? `Custom sort: ${term}` : undefined"
      @update:model-value="pick"
    />
    <SortDirectionButton v-model="sort.direction.value" />
  </div>
</template>
