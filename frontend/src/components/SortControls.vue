<script setup lang="ts">
import { Icon, InfoTip, SelectChip, SortDirectionButton } from '@inator/ui-kit/v2'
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
// What Custom stands for, as the search says it: in a tip a tap, a key and a
// screen reader reach too, not only a pointer's hover.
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
  <div class="t-sort" :title="term">
    <span class="t-muted t-sort__caption">Sort</span>
    <SelectChip
      :model-value="chosen"
      :options="fields"
      aria-label="Sort by"
      @update:model-value="pick"
    />
    <InfoTip v-if="term" :aria-label="`Custom sort: ${term}`">
      <template #trigger><Icon name="info" :size="16" /></template>
      <code>{{ term }}</code>
    </InfoTip>
    <SortDirectionButton v-model="sort.direction.value" />
  </div>
</template>
