<script setup lang="ts">
import { computed } from 'vue'
import { NIcon } from 'naive-ui'
import { AddOutline } from '@vicons/ionicons5'
import { ActionMenu, InteractiveRow, ToneChip } from '@inator/ui-kit'
import { Card, CardHeader } from '@inator/ui-kit/v2'
import type { AppliedClass, SlotState, ThingField } from '../api/contracts'
import { slotCount, slotGroups, valueText } from '../lib/classes'
import { useEditMode } from '../lib/editMode'
import type { ThingView } from '../lib/view'
import ThingRow from './ThingRow.vue'
import ThingTile from './ThingTile.vue'

type SlotField = ThingField & { slot: SlotState }

const props = defineProps<{ block: AppliedClass; view: ThingView }>()
// What is recorded always shows; the empty required values, the slots' add
// rows and placeholders, and the not-recorded tiles are edit mode's.
const edit = useEditMode()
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
</script>

<template>
  <Card class="c-block">
    <CardHeader :title="block.name">
      <template #actions>
        <span v-if="missingCount" class="c-block__missing"
          >{{ missingCount }}
          required missing</span
        >
        <span v-else class="c-block__hint t-dim">{{ hint }}</span>
        <ActionMenu :options="menu" :aria-label="`${block.name} actions`" @select="onMenu" />
      </template>
    </CardHeader>

    <div v-if="shownValues.length" class="t-specs c-block__specs">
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
          @click="emit('values')"
        >
          <span class="t-spec__label">{{ field.name }}</span>
          <span class="t-spec__value t-spec__value--empty"
            ><span v-if="field.required" class="t-set__required">required</span>
            tap to set</span
          >
        </button>
      </template>
    </div>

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
        v-for="n in Math.min(edit ? field.slot.missing : 0, PLACEHOLDERS_SHOWN)"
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
      <p v-if="edit && field.slot.missing > PLACEHOLDERS_SHOWN" class="c-slot__more">
        {{ field.slot.missing - PLACEHOLDERS_SHOWN }}
        more required
      </p>
      <button
        v-if="edit && field.slot.max !== null && !field.slot.missing && field.slot.free"
        type="button"
        class="c-slot__free"
        @click="emit('fill', field)"
      >
        <span class="t-muted">{{ freeText(field) }}</span>
        · <span class="t-brand">+ Add</span>
      </button>
    </section>

    <div v-if="edit && groups.quiet.length" class="c-block__quiet">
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
    </div>
    <div v-else class="c-block__end" />
  </Card>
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
  padding: 10px var(--inator-page-card-padding, 20px) 14px;
  border-top: 1px solid var(--color-border);
}
.c-block__end {
  height: 2px;
}
</style>
