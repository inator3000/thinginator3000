<script setup lang="ts">
import { AddOutline } from '@vicons/ionicons5'
import { Card, CardContent, CardHeader, CardRows, Row, RowTile } from '@inator/ui-kit/v2'
import type { FieldType, ThingClass } from '../api/contracts'
import { emptyField, type FieldDraft } from '../lib/classes'
import ClassFieldRow from './ClassFieldRow.vue'

type StoredField = ThingClass['fields'][number]

/** A class's fields as its editor shows them: one row each, then "Add field". */
const props = withDefaults(
  defineProps<{
    title?: string
    /** What the card says while it has no field. */
    empty: string
    errors: Record<string, string>
    types?: readonly FieldType[]
    /** The fields as saved: their counts of values and slotted Things. */
    stored?: readonly StoredField[]
    acceptsOptions?: { label: string; value: string }[]
  }>(),
  { title: 'Fields', types: undefined, stored: () => [], acceptsOptions: () => [] },
)
const fields = defineModel<FieldDraft[]>('fields', { required: true })

function known(field: FieldDraft): StoredField | undefined {
  return field.id ? props.stored.find((item) => item.id === field.id) : undefined
}

// The server refuses a new type for a field in use; the select says so first.
function typeLocked(field: FieldDraft): boolean {
  const item = known(field)
  return !!item && !!(item.values_count || item.slotted_count)
}

function usageText(field: FieldDraft): string {
  const item = known(field)
  if (!item) return ''
  if (item.slotted_count)
    return `${item.slotted_count} ${item.slotted_count === 1 ? 'thing' : 'things'} in it`
  if (item.values_count)
    return `${item.values_count} ${item.values_count === 1 ? 'value' : 'values'}`
  return ''
}

function onMenu(index: number, key: 'up' | 'down' | 'delete') {
  const list = fields.value
  if (key === 'delete') list.splice(index, 1)
  else if (key === 'up' && index > 0) list.splice(index - 1, 0, ...list.splice(index, 1))
  else if (key === 'down' && index < list.length - 1)
    list.splice(index + 1, 0, ...list.splice(index, 1))
}
</script>

<template>
  <Card>
    <CardHeader :title="title" :hint="String(fields.length)">
      <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    </CardHeader>
    <CardContent v-if="!fields.length"><p class="t-empty">{{ empty }}</p></CardContent>
    <ClassFieldRow
      v-for="(field, index) in fields"
      :key="field.key"
      v-model:field="fields[index]!"
      :index="index"
      :count="fields.length"
      :error="errors[field.key]"
      :types="types"
      :type-locked="typeLocked(field)"
      :accepts-options="acceptsOptions"
      :usage="usageText(field)"
      @menu="(key) => onMenu(index, key)"
    />
    <CardRows class="c-add">
      <Row @activate="fields.push(emptyField())">
        <template #leading>
          <RowTile dashed><AddOutline /></RowTile>
        </template>
        <span class="t-line t-brand">Add field</span>
      </Row>
    </CardRows>
  </Card>
</template>

<style scoped>
/* The field editors end with the add row under a line, as each field sits under its own. */
.c-add {
  border-top: 1px solid var(--color-border);
}
</style>
