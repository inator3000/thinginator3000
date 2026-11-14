<script setup lang="ts">
import { computed } from 'vue'
import {
  ColumnPicker,
  type ColumnPickerOption,
  DataTable,
  type DataTableSort,
  ToneChip,
} from '@inator/ui-kit/v2'
import type { ThingListItem } from '../api/contracts'
import { cellText, type FieldInfo, tableColumns } from '../lib/thingTable'
import { STATUS_TONES } from '../lib/things'
import ThingThumb from './ThingThumb.vue'

// The Things page's table: a row per Thing, the columns chosen above it
// (Columns), the name held at the left as it scrolls sideways. A header
// press asks the page to sort the list by that column on the server.
const props = defineProps<{
  items: readonly ThingListItem[]
  options: readonly ColumnPickerOption[]
  fields: ReadonlyMap<string, FieldInfo>
  sort: DataTableSort
}>()
const columns = defineModel<string[]>('columns', { required: true })
const emit = defineEmits<{ sort: [sort: DataTableSort] }>()

const header = computed(() => tableColumns(columns.value, props.fields))
const value = (thing: ThingListItem, column: { key: string }) =>
  cellText(thing, column.key, props.fields)
</script>

<template>
  <div class="t-table">
    <div class="t-table__bar">
      <ColumnPicker v-model="columns" :options="options" />
    </div>
    <DataTable
      :columns="header"
      :rows="items"
      :row-key="(thing) => thing.id"
      :value="value"
      :sort="sort"
      aria-label="Things"
      @update:sort="emit('sort', $event)"
    >
      <template #cell="{ row, column, value: text }">
        <RouterLink v-if="column.key === 'name'" :to="`/things/${row.id}`" class="t-table__name">
          <ThingThumb
            :name="row.name"
            :place="row.is_place"
            :dim="row.status === 'gone'"
            :cover="row.cover"
            :size="28"
          />
          <span class="t-table__name-text">{{ text }}</span>
        </RouterLink>
        <ToneChip v-else-if="column.key === 'status'" :tone="STATUS_TONES[row.status]" compact>{{
          text
        }}</ToneChip>
        <template v-else>{{ text }}</template>
      </template>
    </DataTable>
  </div>
</template>

<style scoped>
.t-table__bar {
  display: flex;
  justify-content: flex-end;
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border);
}
.t-table__name {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  max-width: 100%;
  color: var(--color-text-strong);
  font-weight: 500;
  text-decoration: none;
}
.t-table__name:hover .t-table__name-text {
  text-decoration: underline;
}
.t-table__name-text {
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
