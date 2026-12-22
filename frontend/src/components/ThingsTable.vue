<script setup lang="ts">
import { computed, useSlots, useTemplateRef } from 'vue'
import {
  ColumnPicker,
  type ColumnPickerOption,
  Checkbox,
  DataTable,
  type DataTableSort,
  ToneChip,
  type ListKeysOptions,
  type PageAutoLoadPager,
  useListKeys,
} from '@inator3000/ui-kit/v2'
import type { ThingListItem } from '../api/contracts'
import {
  cellText,
  type FieldInfo,
  ORDER_COLUMN,
  pinnedColumns,
  tableColumns,
} from '../lib/thingTable'
import { useQuantitySteps } from '../lib/quantitySteps'
import { STATUS_TONES } from '../lib/things'
import QuantitySteps from './QuantitySteps.vue'
import ThingPath from './ThingPath.vue'
import ThingThumb from './ThingThumb.vue'

// The Things page's table: a row per Thing, the columns chosen above it
// (Columns, the page's or the table's own bar), the name held at the left as it scrolls sideways,
// the columns pinned in Columns (`pins`) held after it, where they fit; the header held at the
// top as the rows scroll under it (the table its own scroll box, a screen tall). A header
// press asks the page to sort the list by that column on the server.
// A static list's table adds each Thing's note (`notes`, by Thing id) after
// the chosen columns, and its own buttons for a row (`actions`) last.
const props = withDefaults(
  defineProps<{
    items: readonly ThingListItem[]
    options: readonly ColumnPickerOption[]
    fields: ReadonlyMap<string, FieldInfo>
    /** A class every Thing shown has (the search's one): dimmed in each Class cell. */
    leftOutClass?: string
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
    /**
     * The list's pager: its next page loads as the rows' end nears the foot
     * of the table's box, "Loading more…" (or Try again) in a last row inside it.
     */
    pager?: PageAutoLoadPager | null
    /**
     * The Things page's rows can be picked: a finger held on a row (`hold`,
     * `release`) picks it, as a card is; selecting, a press anywhere on a
     * row is the page's (`press`), the checkbox's included.
     */
    pickable?: boolean
    /** `false`: Columns stands in the page's own head over the table, not in a bar of the table's. */
    columnPicker?: boolean
    /** The columns the list is sorted by, shown after Name (and the pinned) while it is (not among the chosen). */
    sorted?: readonly string[]
    /**
     * The columns pinned after Name, held at the left edge with it as the
     * table scrolls sideways; its own Columns pins them too (`update:pins`).
     * Left out, Name alone is held and Columns has no pins.
     */
    pins?: readonly string[]
    /**
     * A hand-picked list's own order: each Thing's place in it (1, 2, …),
     * shown in a leading `#` column whose header sorts by it (`sort` key
     * `ORDER_COLUMN`), as Name's sorts by name.
     */
    order?: ReadonlyMap<string, number>
    /**
     * The page's part of the rows' keys (`useListKeys`): the Things page's
     * `page` (its search, the Thing worked on last), Enter's `open`, and
     * the selection's Space and Shift+arrows. Read once, as the table is made.
     */
    keys?: Partial<ListKeysOptions>
    /**
     * A counted Thing's Qty cell has − and +, each press saved at once: the
     * reader may change the workspace's Things. Not while picking.
     */
    quantitySteps?: boolean
  }>(),
  {
    columnPicker: true,
    thenBy: () => [],
    sorted: () => [],
    pickable: false,
    pager: null,
    quantitySteps: false,
  },
)
const columns = defineModel<string[]>('columns', { required: true })
const emit = defineEmits<{
  /** Columns pinned or unpinned one (its own Columns, with `pins`). */
  'update:pins': [pins: string[]]
  sort: [sort: DataTableSort]
  /** Selecting, a click on a row or its checkbox: the page picks (a shift-click, the run since the last one). */
  press: [event: MouseEvent, thing: ThingListItem]
  /** A finger (or the pointer) went down on a row, for a long press to pick it. */
  hold: [event: PointerEvent, thing: ThingListItem]
  release: [event: PointerEvent]
}>()
const steps = useQuantitySteps()
// The checkbox does not change itself: the row's click picks, once for a
// press on the box, its label or the rest of the row (the page's own rules,
// a shift-click's run, a long press's click on lifting, a finger's tap made
// with another finger down that the browser sends no click for).
function keepBox(event: MouseEvent) {
  event.preventDefault()
}
// A long press on a phone picks the row: the name link's own menu stays shut for a finger.
let touched = false
const pickAttrs = (thing: ThingListItem) => ({
  class: 't-table__row--holdable',
  onPointerdown: (event: PointerEvent) => {
    touched = event.pointerType === 'touch'
    emit('hold', event, thing)
  },
  onPointerup: (event: PointerEvent) => emit('release', event),
  onPointercancel: (event: PointerEvent) => emit('release', event),
  onContextmenu: (event: MouseEvent) => {
    if (touched) event.preventDefault()
  },
  onClick: (event: MouseEvent) => {
    if (props.picked) emit('press', event, thing)
  },
})
const attrsOf = (thing: ThingListItem, index: number) => ({
  'data-key': thing.id,
  ...props.rowAttrs?.(thing, index),
  ...(props.pickable ? pickAttrs(thing) : {}),
})
// The keys over the rows: their name (a link, or the pick box while
// selecting) one Tab stop, ↑/↓, Home/End; Enter opens, Space picks.
useListKeys(useTemplateRef<HTMLElement>('root'), {
  selecting: () => !!props.picked,
  ...props.keys,
  items: '.t-table__name, .t-table__pick input',
  keyOf: (item, index) => item.closest<HTMLElement>('tr')?.dataset.key ?? String(index),
})
// A shift-click picks a run; it does not select the text of the rows between.
function noTextRun(event: MouseEvent) {
  if (event.shiftKey) event.preventDefault()
}
defineSlots<{ actions?: (props: { thing: ThingListItem; index: number }) => unknown }>()
const slots = useSlots()

// Keys no column of the picker has.
const NOTE = '__note'
const ACTIONS = '__actions'
// Name, the pinned, the sorted-by, the rest; with `pins` the held ones are Name and the pinned.
const shownTable = computed(() => pinnedColumns(columns.value, props.pins ?? [], props.sorted))
const held = computed(() =>
  props.pins ? (props.order ? 1 : 0) + shownTable.value.held : undefined,
)
const header = computed(() => [
  ...(props.order
    ? [{ key: ORDER_COLUMN, label: '#', sortable: true, align: 'end' as const }]
    : []),
  ...tableColumns(shownTable.value.keys, props.fields),
  ...(props.notes ? [{ key: NOTE, label: 'Note', minWidth: '12rem' }] : []),
  ...(slots.actions ? [{ key: ACTIONS, label: 'Actions', align: 'end' as const }] : []),
])
const value = (thing: ThingListItem, column: { key: string }) => {
  if (column.key === NOTE) return props.notes?.get(thing.id) ?? null
  if (column.key === ORDER_COLUMN) return String(props.order?.get(thing.id) ?? '')
  if (column.key === ACTIONS) return ACTIONS
  return cellText(thing, column.key, props.fields)
}
const indexOf = (thing: ThingListItem) => props.items.indexOf(thing)
</script>

<template>
  <div ref="root" class="t-table">
    <div v-if="columnPicker" class="t-table__bar">
      <ColumnPicker
        v-model="columns"
        :options="options"
        :pinned="pins ?? null"
        @update:pinned="emit('update:pins', $event)"
      />
    </div>
    <DataTable
      :columns="header"
      :rows="items"
      :row-key="(thing) => thing.id"
      :value="value"
      :sort="sort"
      :then-by="thenBy"
      :row-attrs="attrsOf"
      :pinned="held"
      :pager="pager"
      sticky-header
      aria-label="Things"
      @update:sort="emit('sort', $event)"
    >
      <template #cell="{ row, column, value: text }">
        <span
          v-if="column.key === 'name' && picked"
          class="t-table__pick"
          @click.capture="keepBox"
          @mousedown="noTextRun"
        >
          <!-- The name is the checkbox's label: a click on it picks the row too.
               The box stands in the picture's square, so the name and every
               column keep their place as selecting starts and ends. -->
          <Checkbox :model-value="picked.has(row.id)">
            <span class="t-table__name-text">{{ text }}</span>
          </Checkbox>
        </span>
        <RouterLink
          v-else-if="column.key === 'name'"
          :to="`/things/${row.id}`"
          class="t-table__name"
        >
          <ThingThumb :name="row.name" :dim="row.status === 'gone'" :cover="row.cover" :size="28" />
          <span class="t-table__name-text">{{ text }}</span>
        </RouterLink>
        <!-- Capped, as a card's line is: a long path gives way at its outer
             places and leaves Status and Qty in sight. -->
        <ThingPath
          v-else-if="column.key === 'place' && row.path.length"
          :path="row.path"
          class="t-table__place"
        />
        <!-- Each class as applied (what a sort by Class goes by); the one
             every row has, the search's, dimmed. -->
        <span v-else-if="column.key === 'class' && leftOutClass && text">
          <template v-for="(cls, index) in row.classes" :key="cls.id"
            >{{ index ? ', ' : ''
            }}<span :class="{ 't-table__class--all': cls.id === leftOutClass }">{{
              cls.name
            }}</span></template
          >
        </span>
        <QuantitySteps
          v-else-if="column.key === 'quantity' && quantitySteps && row.counted && !picked"
          :quantity="steps.count(row)"
          :name="row.name"
          @step="steps.step(row, $event)"
        />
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
/* A finger held on a row picks it: no callout for its link on a phone. */
:deep(.t-table__row--holdable) {
  -webkit-touch-callout: none;
}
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
.t-table__place {
  max-width: 16rem;
}
.t-table__class--all {
  color: var(--color-text-muted);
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
/* A list's table leads with its own order, so its names stand in the kit's cap
   for a pinned column (26vw): six letters on a phone. As wide there as on the
   Things page, where the name leads. */
@media (max-width: 767px) {
  .t-table :deep(.ik-data-table__fit:has(> .t-table__name)) {
    /* The lead column's cap there, less a cell's own 24px at the sides. */
    max-width: calc(min(18rem, 55vw) - 24px);
  }
}
.t-table__name-text {
  display: block;
  overflow: hidden;
  color: var(--color-text-strong);
  font-weight: 500;
  text-overflow: ellipsis;
}
</style>
