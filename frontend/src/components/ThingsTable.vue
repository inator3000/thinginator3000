<script setup lang="ts">
import { computed, useSlots } from 'vue'
import {
  ColumnPicker,
  type ColumnPickerOption,
  Checkbox,
  DataTable,
  type DataTableSort,
  ToneChip,
} from '@inator/ui-kit/v2'
import type { ThingListItem } from '../api/contracts'
import { cellText, type FieldInfo, tableColumns, withSortColumns } from '../lib/thingTable'
import { STATUS_TONES } from '../lib/things'
import ThingThumb from './ThingThumb.vue'

// The Things page's table: a row per Thing, the columns chosen above it
// (Columns, the page's or the table's own bar), the name held at the left as it scrolls sideways. A header
// press asks the page to sort the list by that column on the server.
// A static list's table adds each Thing's note (`notes`, by Thing id) after
// the chosen columns, and its own buttons for a row (`actions`) last.
const props = withDefaults(
  defineProps<{
    items: readonly ThingListItem[]
    options: readonly ColumnPickerOption[]
    fields: ReadonlyMap<string, FieldInfo>
    sort: DataTableSort
    /** The sorts after `sort`, the ties' order: their headers show an arrow too. */
    thenBy?: readonly DataTableSort[]
    notes?: ReadonlyMap<string, string | null>
    /**
     * The Things page selecting: the ids picked. Each name has a checkbox in
     * its picture's place, and is no link while it does. Left out, nothing is picked.
     */
    picked?: ReadonlySet<string>
    /**
     * Attributes on each row's `<tr>`: a List's `useReorder` item, so a move
     * with ↑/↓ is told "position N of M".
     */
    rowAttrs?: (thing: ThingListItem, index: number) => Record<string, unknown>
    /** `false`: Columns stands in the page's own head over the table, not in a bar of the table's. */
    columnPicker?: boolean
    /** The columns the list is sorted by, shown after Name while it is (not among the chosen). */
    sorted?: readonly string[]
  }>(),
  { columnPicker: true, thenBy: () => [], sorted: () => [] },
)
const columns = defineModel<string[]>('columns', { required: true })
const emit = defineEmits<{
  sort: [sort: DataTableSort]
  /** A checkbox changed: with Shift held, the run since the last one picked. */
  pick: [thing: ThingListItem, on: boolean, range: boolean]
}>()
// Was Shift held for the checkbox's click (read before its change)?
let shift = false
function readShift(event: MouseEvent) {
  shift = event.shiftKey
}
// A shift-click picks a run; it does not select the text of the rows between.
function noTextRun(event: MouseEvent) {
  if (event.shiftKey) event.preventDefault()
}
defineSlots<{ actions?: (props: { thing: ThingListItem; index: number }) => unknown }>()
const slots = useSlots()

// Keys no column of the picker has.
const NOTE = '__note'
const ACTIONS = '__actions'
const header = computed(() => [
  ...tableColumns(withSortColumns(columns.value, props.sorted), props.fields),
  ...(props.notes ? [{ key: NOTE, label: 'Note', minWidth: '12rem' }] : []),
  ...(slots.actions ? [{ key: ACTIONS, label: 'Actions', align: 'end' as const }] : []),
])
const value = (thing: ThingListItem, column: { key: string }) => {
  if (column.key === NOTE) return props.notes?.get(thing.id) ?? null
  if (column.key === ACTIONS) return ACTIONS
  return cellText(thing, column.key, props.fields)
}
const indexOf = (thing: ThingListItem) => props.items.indexOf(thing)
</script>

<template>
  <div class="t-table">
    <div v-if="columnPicker" class="t-table__bar">
      <ColumnPicker v-model="columns" :options="options" />
    </div>
    <DataTable
      :columns="header"
      :rows="items"
      :row-key="(thing) => thing.id"
      :value="value"
      :sort="sort"
      :then-by="thenBy"
      :row-attrs="rowAttrs"
      aria-label="Things"
      @update:sort="emit('sort', $event)"
    >
      <template #cell="{ row, column, value: text }">
        <span
          v-if="column.key === 'name' && picked"
          class="t-table__pick"
          @click.capture="readShift"
          @mousedown="noTextRun"
        >
          <!-- The name is the checkbox's label: a click on it picks the row too.
               The box stands in the picture's square, so the name and every
               column keep their place as selecting starts and ends. -->
          <Checkbox
            :model-value="picked.has(row.id)"
            @update:model-value="emit('pick', row, $event, shift)"
          >
            <span class="t-table__name-text">{{ text }}</span>
          </Checkbox>
        </span>
        <RouterLink
          v-else-if="column.key === 'name'"
          :to="`/things/${row.id}`"
          class="t-table__name"
        >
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
        <span v-else-if="column.key === ACTIONS" class="t-table__actions">
          <slot name="actions" :thing="row" :index="indexOf(row)" />
        </span>
        <template v-else>{{ text }}</template>
      </template>
    </DataTable>
  </div>
</template>

<style scoped>
/* A block, as the link is, not an inline box on a line of text: the name
   centred on the cell's middle exactly as at rest. */
.t-table__pick {
  display: flex;
}
/* Checkbox internals until the kit offers them (ui-kit#266): the label no
   wider than the cell, so a long name is cut short inside it, yet asking the
   column for its whole width as the link does, so the column holds. */
.t-table__pick :deep(.ik-check__copy) {
  display: flex;
}
.t-table__pick :deep(.ik-check__label) {
  min-width: 0;
  /* The cell's line, as the link's: the kit's label line (20px) set the name
     half a pixel off and repainted it a pixel up or down as selecting began
     (ui-kit#266, item 3). */
  line-height: inherit;
}
.t-table__pick :deep(.ik-check) {
  align-items: center;
  gap: 10px;
  max-width: 100%;
}
/* The 16px box centred in the picture's 28px square (ui-kit#266). */
.t-table__pick :deep(.ik-check__box) {
  margin: 0 6px;
}
.t-table__bar {
  display: flex;
  justify-content: flex-end;
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border);
}
/* A block of its own, not an inline box on a line of text: the cell's middle
   is its middle, not a text baseline a photo stands on. */
.t-table__name {
  display: flex;
  align-items: center;
  gap: 10px;
  width: fit-content;
  max-width: 100%;
  text-decoration: none;
}
.t-table__name:hover .t-table__actions {
  display: inline-flex;
  gap: 2px;
}
/* A name reads as a name, not a row of underlined links; a mouse over it and
   keyboard focus on it underline it, so it still says it opens. */
@media (hover: hover) and (pointer: fine) {
  .t-table__name:hover .t-table__name-text {
    text-decoration: underline;
  }
}
.t-table__name:focus-visible .t-table__name-text {
  text-decoration: underline;
}
.t-table__actions {
  display: inline-flex;
  gap: 2px;
}
.t-table__name-text {
  display: block;
  overflow: hidden;
  color: var(--color-text-strong);
  font-weight: 500;
  text-overflow: ellipsis;
}
</style>
