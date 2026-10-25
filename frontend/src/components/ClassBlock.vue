<script setup lang="ts">
import { computed } from 'vue'
import { NIcon } from 'naive-ui'
import { AddOutline } from '@vicons/ionicons5'
import { ActionMenu, InteractiveRow, PageCard, SectionHeader, ToneChip } from '@inator/ui-kit'
import type { AppliedClass, SlotState, ThingField } from '../api/contracts'
import { slotCount, slotGroups, valueText } from '../lib/classes'
import type { ThingView } from '../lib/view'
import ThingRow from './ThingRow.vue'
import ThingTile from './ThingTile.vue'

type SlotField = ThingField & { slot: SlotState }

const props = defineProps<{ block: AppliedClass; view: ThingView }>()
const emit = defineEmits<{
  fill: [field: SlotField]
  values: []
  limits: []
}>()

// More dashed placeholders than this read as noise: the rest go into one line.
const PLACEHOLDERS_SHOWN = 3

const values = computed(() => props.block.fields.filter((field) => field.type !== 'item'))
const filled = computed(() => values.value.filter((field) => field.value !== null))
const emptyRequired = computed(() =>
  values.value.filter((field) => field.value === null && field.required),
)
const groups = computed(() => slotGroups(props.block.fields))
const notRecorded = computed(() => [
  ...values.value.filter((field) => field.value === null && !field.required),
  ...groups.value.quiet,
])
const missingCount = computed(() => props.block.fields.filter((field) => field.missing).length)
const hint = computed(() => {
  const recorded = filled.value.length + groups.value.shown.filter((f) => f.slot.count).length
  return `${recorded} recorded`
})
const hasSlots = computed(() => props.block.fields.some((field) => field.type === 'item'))
const menu = computed(() => [
  { key: 'values', label: 'Edit values', disabled: !values.value.length },
  ...(hasSlots.value ? [{ key: 'limits', label: 'Set slots for this thing' }] : []),
])

function onMenu(key: string | number) {
  if (key === 'values') emit('values')
  else if (key === 'limits') emit('limits')
}

function offClass(field: SlotField, id: string): string {
  if (!field.slot.off_class_ids.includes(id) || !field.slot.accepts_class) return ''
  return `not a ${field.slot.accepts_class.name}`
}

function freeText(field: SlotField): string {
  const free = field.slot.free
  return free === null ? '' : `${free} free`
}

function onQuiet(field: ThingField) {
  if (field.type === 'item' && field.slot) emit('fill', field as SlotField)
  else emit('values')
}
</script>

<template>
  <PageCard flush class="c-block">
    <SectionHeader :title="block.name" :flush="false" size="sm">
      <template #actions>
        <span v-if="missingCount" class="c-block__missing"
          >{{ missingCount }}
          required missing</span
        >
        <span v-else class="c-block__hint t-dim">{{ hint }}</span>
        <ActionMenu :options="menu" :aria-label="`${block.name} actions`" @select="onMenu" />
      </template>
    </SectionHeader>

    <div v-if="filled.length || emptyRequired.length" class="t-specs c-block__specs">
      <div v-for="field in filled" :key="field.id" class="t-spec">
        <span class="t-spec__label">{{ field.name }}</span>
        <span class="t-spec__value">{{ valueText(field) }}</span>
      </div>
      <button
        v-for="field in emptyRequired"
        :key="field.id"
        type="button"
        class="t-spec t-spec--empty c-block__required"
        @click="emit('values')"
      >
        <span class="t-spec__label">{{ field.name }}</span>
        <span class="t-spec__value t-spec__value--empty">tap to set</span>
      </button>
    </div>

    <section v-for="field in groups.shown" :key="field.id" class="c-slot">
      <header class="c-slot__head">
        <span class="c-slot__name">{{ field.name }}</span>
        <span class="c-slot__count t-mono">{{ slotCount(field.slot) }}</span>
        <ToneChip v-if="field.slot.overridden" compact>this thing</ToneChip>
        <button
          v-if="field.slot.max === null && !field.slot.missing"
          type="button"
          class="c-slot__add"
          @click="emit('fill', field)"
        >
          + Add
        </button>
      </header>
      <div v-if="view === 'cards' && field.slot.children.length" class="t-tiles c-slot__tiles">
        <ThingTile
          v-for="child in field.slot.children"
          :key="child.id"
          :thing="child"
          :badge="offClass(field, child.id)"
        />
      </div>
      <template v-else>
        <ThingRow
          v-for="child in field.slot.children"
          :key="child.id"
          :thing="child"
          :flag="offClass(field, child.id)"
        />
      </template>
      <InteractiveRow
        v-for="n in Math.min(field.slot.missing, PLACEHOLDERS_SHOWN)"
        :key="`missing-${n}`"
        class="c-slot__placeholder"
        @activate="emit('fill', field)"
      >
        <template #leading>
          <span class="c-slot__plus"
            ><n-icon :size="16"><AddOutline /></n-icon></span
          >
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
      </InteractiveRow>
      <p v-if="field.slot.missing > PLACEHOLDERS_SHOWN" class="c-slot__more">
        {{ field.slot.missing - PLACEHOLDERS_SHOWN }}
        more required
      </p>
      <button
        v-if="field.slot.max !== null && !field.slot.missing && field.slot.free"
        type="button"
        class="c-slot__free"
        @click="emit('fill', field)"
      >
        <span class="t-muted">{{ freeText(field) }}</span>
        · <span class="t-brand">+ Add</span>
      </button>
    </section>

    <p v-if="notRecorded.length" class="c-block__quiet">
      <span class="t-dim">Not recorded:</span>
      <template v-for="(field, index) in notRecorded" :key="field.id">
        <button type="button" class="c-block__quiet-name" @click="onQuiet(field)">
          {{ field.name }}</button
        ><span v-if="index < notRecorded.length - 1" class="t-dim">,</span>
      </template>
    </p>
    <div v-else class="c-block__end" />
  </PageCard>
</template>

<style scoped>
.c-block__missing {
  color: var(--color-brand);
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
}
.c-block__hint {
  font-size: 12.5px;
  white-space: nowrap;
}
.c-block__specs {
  padding: var(--inator-page-card-content-gap, 14px) var(--inator-page-card-padding, 20px);
}
.c-block__required {
  border-color: color-mix(in srgb, var(--color-brand) 55%, transparent);
}
.c-slot {
  border-top: 1px solid var(--color-border);
}
.c-slot__head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px var(--inator-page-card-padding, 20px) 4px;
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
.c-slot__tiles {
  padding: 8px var(--inator-page-card-padding, 20px) 14px;
}
.c-slot__placeholder {
  margin: 6px 12px;
  border: 1px dashed color-mix(in srgb, var(--color-brand) 60%, transparent);
  border-radius: 10px;
  background: color-mix(in srgb, var(--color-brand) 6%, transparent);
}
.c-slot__plus {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: var(--color-brand);
  color: var(--color-brand-fg, var(--color-surface-0));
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
  margin: 0 var(--inator-page-card-padding, 20px) 10px;
  color: var(--color-brand);
  font-size: 12.5px;
}
.c-slot__free {
  display: block;
  width: calc(100% - 24px);
  margin: 6px 12px 10px;
  padding: 8px 12px;
  border: 1px solid var(--color-border);
  border-radius: 9px;
  background: transparent;
  color: inherit;
  font: inherit;
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}
.c-block__quiet {
  margin: 0;
  padding: 10px var(--inator-page-card-padding, 20px) 14px;
  border-top: 1px solid var(--color-border);
  font-size: 13px;
  line-height: 1.6;
}
.c-block__quiet-name {
  position: relative;
  margin-left: 4px;
  padding: 0;
  border: 0;
  background: none;
  color: var(--color-text-muted);
  font: inherit;
  cursor: pointer;
  text-decoration: underline dotted;
  text-underline-offset: 3px;
}
/* Names in a sentence: the tap area grows to 32 px without spacing the line out. */
.c-block__quiet-name::after {
  content: '';
  position: absolute;
  inset: -6px -3px;
}
.c-block__quiet-name:hover {
  color: var(--color-brand);
}
.c-block__end {
  height: 2px;
}
</style>
