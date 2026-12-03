<script setup lang="ts">
import { computed, ref, useId, useTemplateRef } from 'vue'
import {
  Card,
  CardAction,
  CardContent,
  CardHeader,
  CardRows,
  Icon,
  icons,
  InfoTip,
  Row,
  RowTile,
  ToneChip,
} from '@inator/ui-kit/v2'
import type { AppliedClass, SlotState, ThingField } from '../api/contracts'
import { orList, slotCount, slotGroups, valueText } from '../lib/classes'
import { useEditMode } from '../lib/editMode'
import { useHeaderFit } from '../lib/headerFit'
import { type DraggedThing, dropZone, useThingDrag } from '../lib/thingDrag'
import type { ThingFormFocus } from '../lib/thingForm'
import { type StoredSort, sortFigure, sortThings, type ThingView } from '../lib/view'
import ThingRow from './ThingRow.vue'
import LinkValue from './LinkValue.vue'
import SpecValue from './SpecValue.vue'
import SortControls from './SortControls.vue'
import ThingTile from './ThingTile.vue'
import ViewToggle from './ViewToggle.vue'

type SlotField = ThingField & { slot: SlotState }

// A field the class has from the class it extends is named alone on its tile:
// "from Zigbee device" beside every one only repeated the class and cut the
// names short. Where it comes from is said once for the card, in a tip on the
// class's name's line (hover, a tap, the keyboard), and on each tile: its tooltip for
// a mouse, and a line only a screen reader reads (inside a tile; for a button
// tile, whose label is its own, its description).
const uid = useId()
const originId = (field: ThingField) => `${uid}-from-${field.id}`
const fromText = (field: ThingField) => (field.from_class ? `from ${field.from_class.name}` : '')
/** A tile's tooltip; a button tile's description too. */
function origin(field: ThingField, button = false) {
  if (!field.from_class) return {}
  const title = `From ${field.from_class.name}`
  return button ? { title, 'aria-describedby': originId(field) } : { title }
}

// A class the Thing carries: a card like Details, its values as tiles and its
// slots as rows. The pencil and an empty tile open the Thing form at the
// class; the slots' own numbers are set from there too. A slot's Things
// follow the page's view and sort, as Inside's do, and show the same figure;
// the first card that lists Things has the page's control for both.
const props = withDefaults(
  defineProps<{
    block: AppliedClass
    sort: StoredSort
    /** The page's view and sort control is in this card's header. */
    controls?: boolean
    /** The control offers the sort: some list on the page has more than one Thing. */
    sortable?: boolean
  }>(),
  { controls: false, sortable: false },
)
const view = defineModel<ThingView>('view', { required: true })
// What is recorded always shows; the empty required values, the slots' add
// rows and placeholders, and the not-recorded tiles are edit mode's.
const edit = useEditMode()
const emit = defineEmits<{
  fill: [field: SlotField]
  edit: [focus: ThingFormFocus]
  /** A Thing of the page dragged onto a slot (from Inside, or from another slot). */
  drop: [field: SlotField, dragged: DraggedThing]
}>()

// A slot takes a dragged Thing that is not in it already while it has room;
// not of its class is allowed, flagged, as the fill sheet allows it. Its row
// says so while the drag is on, and lights up with the Thing over it.
const drag = useThingDrag()
const over = ref<string | null>(null)
function takes(field: SlotField, dragged: DraggedThing): boolean {
  return edit.value && dragged.slotFieldId !== field.id && field.slot.free !== 0
}
function targeted(field: SlotField): boolean {
  const dragged = drag?.dragging.value
  return !!dragged && takes(field, dragged)
}
function dropHint(field: SlotField): { text: string; tone: 'ok' | 'no' } | null {
  const dragged = drag?.dragging.value
  if (!dragged) return null
  if (dragged.slotFieldId === field.id) return { text: 'here now', tone: 'no' }
  if (field.slot.free === 0) return { text: 'full', tone: 'no' }
  const accepts = field.slot.accepts_classes
  if (accepts.length && !accepts.some((cls) => dragged.classIds.includes(cls.id)))
    return { text: `drop here, flagged: not a ${acceptsText(field)}`, tone: 'ok' }
  return { text: 'drop here', tone: 'ok' }
}
// The slot it is over is outlined once, where it will land: the whole slot
// when its Things are rows (or it has none), the tiles when they are cards.
function landing(field: SlotField, tiles: boolean): boolean {
  if (over.value !== field.id) return false
  return tiles === (view.value === 'cards' && field.slot.children.length > 0)
}
function zone(field: SlotField) {
  return dropZone(drag, {
    zone: `slot:${field.id}`,
    takes: (dragged) => takes(field, dragged),
    onOver: (isOver) => {
      if (isOver) over.value = field.id
      else if (over.value === field.id) over.value = null
    },
    onDrop: (dragged) => emit('drop', field, dragged),
  })
}

// More dashed placeholders than this read as noise: the rest go into one line.
const PLACEHOLDERS_SHOWN = 3

const values = computed(() => props.block.fields.filter((field) => field.type !== 'item'))
const filled = computed(() => values.value.filter((field) => field.value !== null))
const emptyRequired = computed(() =>
  values.value.filter((field) => field.value === null && field.required),
)
const emptyOptional = computed(() =>
  values.value.filter((field) => field.value === null && !field.required),
)
// In edit mode every value shows: the filled, then the required empty, then the rest.
const shownValues = computed(() =>
  edit.value ? [...filled.value, ...emptyRequired.value, ...emptyOptional.value] : filled.value,
)
const groups = computed(() => slotGroups(props.block.fields))
/** The classes the shown fields come from, each with those fields' names: the header's tip. */
const origins = computed(() => {
  const shown = [
    ...shownValues.value,
    ...groups.value.shown,
    ...(edit.value ? groups.value.quiet : []),
  ]
  const byClass = new Map<string, { name: string; fields: string[] }>()
  for (const field of shown) {
    if (!field.from_class) continue
    const entry = byClass.get(field.from_class.id) ?? { name: field.from_class.name, fields: [] }
    entry.fields.push(field.name)
    byClass.set(field.from_class.id, entry)
  }
  return [...byClass.values()]
})
// The header says what a required value or slot still lacks; how many are
// recorded the block itself shows.
const missingCount = computed(() => props.block.fields.filter((field) => field.missing).length)
const blockFocus = computed<ThingFormFocus>(() => `class:${props.block.id}`)
const badge = computed(() => (missingCount.value ? `${missingCount.value} required missing` : ''))

// The page's sort and switch: in the header's row beside the pencil while
// the header holds them with the class's name whole, together on a row of
// their own under it when not, by the header's own width (the switch alone
// fits beside any name but a very long one; with the sort a 390px phone
// holds a short name, as Inside's header does). Measured wherever they stand.
const actionsEl = useTemplateRef<HTMLElement>('actionsEl')
const controlsInHeader = useHeaderFit(
  actionsEl,
  () => {
    const card = actionsEl.value?.closest('.ik-card')
    return [
      card?.querySelector<HTMLElement>('.t-sort'),
      card?.querySelector<HTMLElement>('.t-view-toggle'),
    ]
  },
  () => [
    props.block.name,
    badge.value,
    edit.value,
    props.controls,
    props.sortable,
    props.sort.field.value,
    props.sort.direction.value,
  ],
)

function offClass(field: SlotField, id: string): string {
  if (!field.slot.off_class_ids.includes(id) || !field.slot.accepts_classes.length) return ''
  return `not a ${acceptsText(field)}`
}

/** "SSD or HDD": the classes a slot asks for, as a choice. */
function acceptsText(field: SlotField): string {
  return orList(field.slot.accepts_classes.map((cls) => cls.name))
}

/** A slot's Things in the page's order. */
function children(field: SlotField) {
  return sortThings(field.slot.children, props.sort.field.value, props.sort.direction.value)
}
const figure = (child: SlotField['slot']['children'][number]) =>
  sortFigure(props.sort.field.value, child)

function freeText(field: SlotField): string {
  const free = field.slot.free
  return free === null ? '' : `${free} free`
}
</script>

<template>
  <Card class="c-block">
    <CardHeader :title="block.name" :badge="badge">
      <!-- The tip of which fields come from which class: at the right end of
           the name's line (the header's aside), under the name when the line
           has no room for both, never cut with a long name; read by a screen
           reader, as the header's icon is not. -->
      <template v-if="origins.length" #aside
        ><InfoTip
          class="c-block__origins"
          :aria-label="`Fields from ${orList(
            origins.map((one) => one.name),
            'and',
          )}`"
        >
          <template #trigger><Icon name="info" :size="15" /></template>
          <span v-for="one in origins" :key="one.name" class="c-block__origin"
            ><b>From {{ one.name }}:</b> {{ one.fields.join(', ') }}</span
          >
        </InfoTip></template
      >
      <template v-if="edit || controls" #actions>
        <span ref="actionsEl" class="t-list-controls">
          <template v-if="controls && controlsInHeader">
            <SortControls v-if="sortable" :sort="sort" />
            <ViewToggle v-model="view" icon-only="phone" />
          </template>
          <CardAction v-if="edit" :label="`Edit ${block.name}`" @click="emit('edit', blockFocus)">
            <icons.edit />
          </CardAction>
        </span>
      </template>
    </CardHeader>
    <!-- Too narrow for the heading's row, which keeps the class's name whole:
         the sort and the switch get one of their own, the switch at its right
         edge as in the header. -->
    <div v-if="controls && !controlsInHeader" class="t-list-sort--row c-block__controls">
      <SortControls v-if="sortable" :sort="sort" />
      <ViewToggle v-model="view" icon-only="phone" />
    </div>

    <CardContent v-if="shownValues.length" class="c-block__values">
      <div class="t-specs">
        <template v-for="field in shownValues" :key="field.id">
          <div v-if="field.value !== null" class="t-spec" v-bind="origin(field)">
            <span class="t-spec__label">{{ field.name }}</span>
            <span v-if="field.from_class" class="c-sr">{{ fromText(field) }}</span>
            <SpecValue :text="valueText(field)"
              ><LinkValue v-if="field.type === 'url'" :url="field.value" />
              <template v-else>{{ valueText(field) }}</template></SpecValue
            >
          </div>
          <button
            v-else
            type="button"
            class="t-spec t-spec--empty"
            :class="{ 't-spec--required': field.required }"
            :aria-label="`${field.name}: ${field.required ? 'required, ' : ''}tap to set`"
            v-bind="origin(field, true)"
            @click="emit('edit', `field:${field.id}`)"
          >
            <span class="t-spec__label">{{ field.name }}</span>
            <span v-if="field.from_class" :id="originId(field)" hidden>{{
              origin(field).title
            }}</span>
            <span class="t-spec__value t-spec__value--empty"
              ><span v-if="field.required" class="t-set__required">required</span>
              tap to set</span
            >
          </button>
        </template>
      </div>
    </CardContent>

    <!-- The slots as a list: a row per slot (its name, how full it is, what it
         still needs), the things in it under it (rows indented, or tiles in
         the cards view), then in edit mode the "required" placeholders and the
         count of the rest. -->
    <template v-for="field in groups.shown" :key="field.id">
      <CardRows
        class="c-slot"
        :class="{
          'c-slot--target': targeted(field),
          'c-slot--over': over === field.id,
          'c-slot--landing': landing(field, false),
        }"
        v-bind="zone(field)"
      >
        <Row :interactive="false" class="c-slot__row">
          <span class="c-slot__line" v-bind="origin(field)">
            <span class="t-strong">{{ field.name }}</span>
            <span v-if="field.from_class" class="c-sr">{{ fromText(field) }}</span>
            <span class="t-mono t-muted">{{ slotCount(field.slot) }}</span>
            <span v-if="field.slot.missing" class="c-slot__missing"
              >{{ field.slot.missing }}
              required missing</span
            >
            <ToneChip v-if="field.slot.overridden" compact>this thing</ToneChip>
          </span>
          <template v-if="dropHint(field)" #trailing>
            <span class="c-slot__drop" :class="`c-slot__drop--${dropHint(field)?.tone}`">{{
              dropHint(field)?.text
            }}</span>
          </template>
          <template v-else-if="edit && !field.slot.missing && field.slot.free !== 0" #trailing>
            <button type="button" class="c-slot__add" @click="emit('fill', field)">
              <span v-if="field.slot.free !== null" class="t-muted">{{ freeText(field) }} ·</span>
              + Add
            </button>
          </template>
        </Row>
        <template v-if="view !== 'cards'">
          <ThingRow
            v-for="child in children(field)"
            :key="child.id"
            :thing="child"
            :within="child.parent_id ?? undefined"
            :flag="offClass(field, child.id)"
            :figure="figure(child)"
            :indent="1"
            :draggable="edit"
          />
        </template>
      </CardRows>
      <CardContent
        v-if="view === 'cards' && field.slot.children.length"
        :class="{ 'c-slot--landing': landing(field, true) }"
        v-bind="zone(field)"
      >
        <div class="t-tiles">
          <ThingTile
            v-for="child in children(field)"
            :key="child.id"
            :thing="child"
            :within="child.parent_id ?? undefined"
            :badge="offClass(field, child.id)"
            :figure="figure(child)"
            :draggable="edit"
          />
        </div>
      </CardContent>
      <CardRows v-if="edit && field.slot.missing" class="c-slot__placeholders" v-bind="zone(field)">
        <Row
          v-for="n in Math.min(field.slot.missing, PLACEHOLDERS_SHOWN)"
          :key="`missing-${n}`"
          class="c-slot__placeholder"
          :indent="1"
          @activate="emit('fill', field)"
        >
          <template #leading>
            <RowTile dashed><icons.add /></RowTile>
          </template>
          <span class="t-line t-strong">
            {{ field.name }} <span class="c-slot__required">required</span>
          </span>
          <span class="t-meta"
            ><span class="t-line">{{
              field.slot.accepts_classes.length
                ? `Pick a ${acceptsText(field)} or add a new one`
                : 'Pick an existing thing or add a new one'
            }}</span></span
          >
        </Row>
      </CardRows>
      <p v-if="edit && field.slot.missing > PLACEHOLDERS_SHOWN" class="c-slot__more">
        {{ field.slot.missing - PLACEHOLDERS_SHOWN }}
        more required
      </p>
    </template>

    <CardContent v-if="edit && groups.quiet.length" class="c-block__quiet">
      <div class="t-specs">
        <!-- An empty slot's tile takes a dragged Thing too: the usual target on an older record. -->
        <button
          v-for="field in groups.quiet"
          :key="field.id"
          type="button"
          class="t-spec t-spec--empty"
          :class="{ 'c-quiet--target': targeted(field), 'c-quiet--over': over === field.id }"
          v-bind="{ ...zone(field), ...origin(field, true) }"
          @click="emit('fill', field)"
        >
          <span class="t-spec__label">{{ field.name }}</span>
          <span v-if="field.from_class" :id="originId(field)" hidden>{{
            origin(field).title
          }}</span>
          <span
            class="t-spec__value t-spec__value--empty"
            :class="dropHint(field) && `c-slot__drop--${dropHint(field)?.tone}`"
            >{{
              dropHint(field)?.text ?? 'tap to add'
            }}</span
          >
        </button>
      </div>
    </CardContent>
  </Card>
</template>

<style scoped>
/* The sort on the inset, the switch where the header's row would put it:
   at the right edge, reaching into the inset by the actions' overhang. */
.c-block__controls {
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding-right: calc(var(--ik-card-inset, 20px) - var(--ik-card-action-overhang, 0px));
}
.c-block__controls > .t-view-toggle {
  margin-left: auto;
}
/* The slots follow the values, parted from them by a line with the card's
   step on each side of it (the tiles' edge a step above it, the first row's
   text a step under it, as at the card's own edges); between slots the rows
   run on as one list, in the cards view too (a slot's tiles draw no line). */
.ik-card__content.c-block__values {
  padding-bottom: var(--ik-card-step);
}
.c-block__values + .c-slot {
  border-top: 1px solid var(--color-border);
  padding-top: calc(var(--ik-card-step) / 2);
}
/* A slot's row keeps one height whatever its end holds (a hint comes and goes
   with a drag): its text size is the row's, so the end's line is the line's. */
.c-slot__row {
  font-size: 13.5px;
}
/* A slot's one line: its name, then how full it is and what it still needs, quieter. */
.c-slot__line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
  min-width: 0;
}
.c-slot__line .t-mono {
  font-size: 12.5px;
}
.c-slot__missing {
  color: var(--color-brand);
  font-size: 12.5px;
  font-weight: 600;
}
.c-slot__add {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 32px;
  margin: -6px -8px -6px 0;
  padding: 0 8px;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--color-brand);
  font: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
}
/* Pressed: the quiet tint the kit's SoftButton shows, since the tap highlight
   is gone (ui-kit 1.24.1) and the button has no hover of its own. */
.c-slot__add:active:not(:disabled) {
  background: rgba(255, 255, 255, 0.075);
}
/* A Thing dragged about the page: every slot that can take it shows a faint
   tint on its row, the one it is over a stronger one; the row's end says
   what a drop does. */
.c-slot--target > .c-slot__row::before {
  background: color-mix(in srgb, var(--color-brand) 7%, transparent);
}
.c-slot--over > .c-slot__row::before {
  background: color-mix(in srgb, var(--color-brand) 16%, transparent);
}
/* Where it will land: outlined as the kit's reorder outlines the slot an
   item will land in, dashed in the brand, tinted. One box per slot. */
.c-slot--landing {
  border-radius: 10px;
  outline: 1.5px dashed color-mix(in srgb, var(--color-brand) 75%, transparent);
  outline-offset: -1.5px;
  background: color-mix(in srgb, var(--color-brand) 9%, transparent);
}
.c-slot__drop {
  font-size: 12.5px;
  font-weight: 600;
}
.c-slot__drop--ok {
  color: var(--color-brand);
}
.c-slot__drop--no {
  color: var(--color-text-dim);
}
.c-quiet--target {
  border-color: color-mix(in srgb, var(--color-brand) 55%, transparent);
}
.c-quiet--over {
  border-color: var(--color-brand);
  background: color-mix(in srgb, var(--color-brand) 10%, transparent);
}
.c-slot__required {
  margin-left: 6px;
  color: var(--color-brand);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.c-slot__more {
  margin: 0 var(--ik-card-inset) calc(var(--ik-card-step) / 2);
  color: var(--color-brand);
  font-size: 12.5px;
}
/* The empty slots' tiles under a line too, the step on each side of it:
   whatever comes before ends a step above it (a row's own half step and
   another half, a content's or the "more" line's own step). */
.c-slot:has(+ .c-block__quiet),
.c-slot__placeholders:has(+ .c-block__quiet) {
  padding-bottom: calc(var(--ik-card-step) / 2);
}
.c-slot__more:has(+ .c-block__quiet) {
  margin-bottom: var(--ik-card-step);
}
.ik-card__content.c-block__quiet {
  border-top: 1px solid var(--color-border);
  padding-top: var(--ik-card-step);
}
/* The header's tip: which fields come from which class. In the header's
   aside, whose mono face the tip would otherwise take for its prose: the
   page's face (the kit's body). */
.c-block__origins {
  color: var(--color-text-dim);
  font-family: Inter, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;
}
.c-block__origin {
  display: block;
}
.c-block__origin + .c-block__origin {
  margin-top: 4px;
}
/* Read by a screen reader, not drawn: where a tile's field comes from. */
.c-sr {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  padding: 0;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
  border: 0;
}
</style>
