<script setup lang="ts">
import { computed } from 'vue'
import { AddOutline, CreateOutline } from '@vicons/ionicons5'
import { ToneChip } from '@inator/ui-kit'
import {
  Card,
  CardAction,
  CardContent,
  CardHeader,
  CardRows,
  Row,
  RowTile,
} from '@inator/ui-kit/v2'
import type { AppliedClass, SlotState, ThingField } from '../api/contracts'
import { slotCount, slotGroups, valueText } from '../lib/classes'
import { useEditMode } from '../lib/editMode'
import type { ThingFormFocus } from '../lib/thingForm'
import type { ThingView } from '../lib/view'
import ThingRow from './ThingRow.vue'
import ThingTile from './ThingTile.vue'

type SlotField = ThingField & { slot: SlotState }

// A class the Thing carries: a card like Details, its values as tiles and its
// slots as rows. The pencil and an empty tile open the Thing form at the
// class; the slots' own numbers are set from there too.
const props = defineProps<{ block: AppliedClass; view: ThingView }>()
// What is recorded always shows; the empty required values, the slots' add
// rows and placeholders, and the not-recorded tiles are edit mode's.
const edit = useEditMode()
const emit = defineEmits<{
  fill: [field: SlotField]
  edit: [focus: ThingFormFocus]
}>()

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
const missingCount = computed(() => props.block.fields.filter((field) => field.missing).length)
const hint = computed(() => {
  const recorded = filled.value.length + groups.value.shown.filter((f) => f.slot.count).length
  return `${recorded} recorded`
})
const blockFocus = computed<ThingFormFocus>(() => `class:${props.block.id}`)

function offClass(field: SlotField, id: string): string {
  if (!field.slot.off_class_ids.includes(id) || !field.slot.accepts_class) return ''
  return `not a ${field.slot.accepts_class.name}`
}

function freeText(field: SlotField): string {
  const free = field.slot.free
  return free === null ? '' : `${free} free`
}
</script>

<template>
  <Card class="c-block">
    <CardHeader
      :title="block.name"
      :hint="missingCount ? '' : hint"
      :badge="missingCount ? `${missingCount} required missing` : ''"
    >
      <template v-if="edit" #actions>
        <CardAction :label="`Edit ${block.name}`" @click="emit('edit', blockFocus)">
          <CreateOutline />
        </CardAction>
      </template>
    </CardHeader>

    <CardContent v-if="shownValues.length">
      <div class="t-specs">
        <template v-for="field in shownValues" :key="field.id">
          <div v-if="field.value !== null" class="t-spec">
            <span class="t-spec__label">{{ field.name }}</span>
            <span class="t-spec__value">{{ valueText(field) }}</span>
          </div>
          <button
            v-else
            type="button"
            class="t-spec t-spec--empty"
            :class="{ 't-spec--required': field.required }"
            :aria-label="`${field.name}: ${field.required ? 'required, ' : ''}tap to set`"
            @click="emit('edit', `field:${field.id}`)"
          >
            <span class="t-spec__label">{{ field.name }}</span>
            <span class="t-spec__value t-spec__value--empty"
              ><span v-if="field.required" class="t-set__required">required</span>
              tap to set</span
            >
          </button>
        </template>
      </div>
    </CardContent>

    <section v-for="field in groups.shown" :key="field.id" class="c-slot">
      <header class="c-slot__head">
        <span class="c-slot__name">{{ field.name }}</span>
        <span class="c-slot__count t-mono">{{ slotCount(field.slot) }}</span>
        <ToneChip v-if="field.slot.overridden" compact>this thing</ToneChip>
        <button
          v-if="edit && field.slot.max === null && !field.slot.missing"
          type="button"
          class="c-slot__add"
          @click="emit('fill', field)"
        >
          + Add
        </button>
      </header>
      <CardContent v-if="view === 'cards' && field.slot.children.length">
        <div class="t-tiles">
          <ThingTile
            v-for="child in field.slot.children"
            :key="child.id"
            :thing="child"
            :badge="offClass(field, child.id)"
          />
        </div>
      </CardContent>
      <CardRows v-else-if="field.slot.children.length">
        <ThingRow
          v-for="child in field.slot.children"
          :key="child.id"
          :thing="child"
          :flag="offClass(field, child.id)"
        />
      </CardRows>
      <CardRows v-if="edit && field.slot.missing">
        <Row
          v-for="n in Math.min(field.slot.missing, PLACEHOLDERS_SHOWN)"
          :key="`missing-${n}`"
          class="c-slot__placeholder"
          @activate="emit('fill', field)"
        >
          <template #leading>
            <RowTile dashed><AddOutline /></RowTile>
          </template>
          <span class="t-line t-strong">
            {{ field.name }} <span class="c-slot__required">required</span>
          </span>
          <span class="t-meta"
            ><span class="t-line">{{
              field.slot.accepts_class
                ? `Pick a ${field.slot.accepts_class.name} or add a new one`
                : 'Pick an existing thing or add a new one'
            }}</span></span
          >
        </Row>
      </CardRows>
      <p v-if="edit && field.slot.missing > PLACEHOLDERS_SHOWN" class="c-slot__more">
        {{ field.slot.missing - PLACEHOLDERS_SHOWN }}
        more required
      </p>
      <CardRows v-if="edit && field.slot.max !== null && !field.slot.missing && field.slot.free">
        <Row class="c-slot__free" @activate="emit('fill', field)">
          <template #leading>
            <RowTile dashed><AddOutline /></RowTile>
          </template>
          <span class="t-line t-brand">Add</span>
          <span class="t-meta"><span class="t-line">{{ freeText(field) }}</span></span>
        </Row>
      </CardRows>
    </section>

    <CardContent v-if="edit && groups.quiet.length" class="c-block__quiet">
      <div class="t-specs">
        <button
          v-for="field in groups.quiet"
          :key="field.id"
          type="button"
          class="t-spec t-spec--empty"
          @click="emit('fill', field)"
        >
          <span class="t-spec__label">{{ field.name }}</span>
          <span class="t-spec__value t-spec__value--empty">tap to add</span>
        </button>
      </div>
    </CardContent>
  </Card>
</template>

<style scoped>
/* A slot group: its name as a small heading over its rows, parted from what
   is above by a line. */
.c-slot {
  border-top: 1px solid var(--color-border);
}
.c-slot__head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px var(--ik-card-inset, 20px) 2px;
}
.c-slot__name {
  color: var(--color-text-muted);
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.c-slot__count {
  color: var(--color-text-dim);
  font-size: 12px;
}
.c-slot__add {
  display: inline-flex;
  align-items: center;
  min-height: 32px;
  margin: -6px -8px -6px auto;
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
.c-slot__required {
  margin-left: 6px;
  color: var(--color-brand);
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.c-slot__more {
  margin: 0 var(--ik-card-inset, 20px) 10px;
  color: var(--color-brand);
  font-size: 12.5px;
}
.c-block__quiet {
  border-top: 1px solid var(--color-border);
}
</style>
