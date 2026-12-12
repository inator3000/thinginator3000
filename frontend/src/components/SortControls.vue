<script setup lang="ts">
import { SortChip } from '@inator3000/ui-kit/v2'
import { computed } from 'vue'
import { SORT_MENU, type SortModel } from '../lib/view'

const props = defineProps<{ sort: SortModel }>()

const chosen = computed(() => props.sort.field.value)
const offered = computed(() =>
  SORT_MENU.filter((field) => props.sort.offered.value.includes(field.value)),
)
// Any other sort (a class field's, a column's) shows as one more, chosen, row: Custom.
const custom = computed(() => !offered.value.some((field) => field.value === chosen.value))
const fields = computed(() =>
  custom.value
    ? [...offered.value, { value: chosen.value, label: 'Custom', menuLabel: 'Custom' }]
    : offered.value,
)
// What Custom stands for, as the search says it: in the chip's name ("Sort by
// (sort:price:desc): Custom") and the pill's title, not in a tip beside it, which
// widened the row when it came.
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
  <SortChip
    v-model:direction="sort.direction.value"
    class="t-sort"
    size="small"
    :field="chosen"
    :options="fields"
    :field-label="term ? `Sort by (${term})` : 'Sort by'"
    :title="term ? `Custom sort: ${term}` : undefined"
    @update:field="pick"
  />
</template>
