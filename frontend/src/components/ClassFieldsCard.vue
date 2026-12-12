<script setup lang="ts">
import {
  Card,
  CardEmpty,
  CardHeader,
  CardRows,
  Icon,
  icons,
  InfoTip,
  Row,
  RowTile,
  useReorder,
} from '@inator3000/ui-kit/v2'
import { computed, nextTick, ref, useId } from 'vue'
import type { FieldType, ThingClass } from '../api/contracts'
import {
  type BlockFields,
  builtinChoices,
  duplicateField,
  emptyField,
  type FieldDraft,
  type FieldMenuKey,
  FIELD_TYPES,
  fieldChoice,
  type SourceChoice,
  typesInUse,
} from '../lib/classes'
import ClassFieldRow from './ClassFieldRow.vue'
import FieldSourceModal, { type SourcePicked } from './FieldSourceModal.vue'

type StoredField = ThingClass['fields'][number]
/** Another class as saved, whose fields a field here may copy values from or follow. */
type OtherClass = {
  name: string
  fields: readonly Pick<StoredField, 'id' | 'name' | 'type' | 'follows'>[]
}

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
    /** How the fields work, behind an ⓘ beside the title. */
    tip?: string
    /** Read, not changed (a viewer): no handles, no menus, no "Add field". */
    readonly?: boolean
    /** Put in order here; false where another card orders them (a built-in
     * class's Order): no handles, no Move up or down. */
    reorderable?: boolean
    /** The class's name, as a source of its own is named ("Box → Height"). */
    className?: string
    /** Things carry the class: a new default may fill their empty fields. */
    inUse?: boolean
    /** The workspace's other classes, as saved: sources of Copy or follow. */
    others?: readonly OtherClass[]
    /** The built-in classes' custom fields, as saved (a built-in class's own
     * editor leaves its own out): sources too, beside their blocks' fields. */
    blocks?: readonly BlockFields[]
  }>(),
  {
    title: 'Fields',
    types: undefined,
    stored: () => [],
    acceptsOptions: () => [],
    tip: '',
    readonly: false,
    reorderable: true,
    className: '',
    inUse: false,
    others: () => [],
    blocks: () => [],
  },
)
const fields = defineModel<FieldDraft[]>('fields', { required: true })

function known(field: FieldDraft): StoredField | undefined {
  return field.id ? props.stored.find((item) => item.id === field.id) : undefined
}

// A field in use changes only to a type its values may carry into (to or
// from a date, a choice or a yes/no; the server says which values do not
// fit); a slot with things in it, or text, number and link among themselves,
// keep theirs: the select offers what the server would take.
function fieldTypes(field: FieldDraft): readonly FieldType[] {
  const offered = props.types ?? FIELD_TYPES
  const item = known(field)
  if (!item || !(item.values_count || item.slotted_count)) return offered
  if (item.slotted_count) return [item.type]
  const kept = typesInUse(item.type, offered)
  return kept.includes(field.type) ? kept : [...kept, field.type]
}

function typeLocked(field: FieldDraft): boolean {
  return fieldTypes(field).length < 2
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

// Put in order with the kit's reorder, by the handle: the field lifted under
// the pointer, a dashed slot where it will land, the others sliding aside; a
// finger at once on the handle. ↑ ↓ on a focused handle and the ⋮'s Move up
// and down are the same move, told to a screen reader as a drop is. The
// editor saves the order with the class.
const hintId = useId()
const list = ref<HTMLFieldSetElement | null>(null)
const reorder = useReorder({
  container: list,
  enabled: () => !props.readonly && props.reorderable,
  handle: '.ik-reorder-handle',
  label: (index) => fields.value[index]?.name.trim() || 'Field',
  onMove: (from, to) => {
    const moved = fields.value
    moved.splice(to, 0, ...moved.splice(from, 1))
  },
})

function onKey(event: KeyboardEvent, index: number) {
  const by = event.key === 'ArrowUp' ? -1 : event.key === 'ArrowDown' ? 1 : 0
  if (!by || event.ctrlKey || event.metaKey || event.shiftKey) return
  event.preventDefault()
  const to = index + by
  if (to < 0 || to >= fields.value.length) return
  // The row is moved in the page, and a moved node loses focus: the handle takes it back.
  const handle = event.currentTarget as HTMLElement
  reorder.move(index, to)
  void nextTick(() => handle.focus())
}

function onMenu(index: number, key: FieldMenuKey) {
  if (key === 'delete') remove(index)
  else if (key === 'duplicate') duplicate(index)
  else if (key === 'source') sourceOf.value = fields.value[index]?.key ?? null
  else reorder.move(index, key === 'up' ? index - 1 : index + 1)
}

// A field deleted is no source: the fields that followed it, or were to
// start with its values, live on their own.
function remove(index: number) {
  const [gone] = fields.value.splice(index, 1)
  if (!gone?.id) return
  for (const field of fields.value) {
    if (field.follows?.field_id === gone.id) field.follows = null
    if (field.copyFrom?.field_id === gone.id) {
      field.copyFrom = null
      field.copyValues = false
    }
  }
}

// What a value field, saved or new, may copy values from and follow: the
// fields of its type of this class (saved ones: a new one is no source yet,
// and as this editor has them), of every other class, and the built-in
// classes' own and custom ones.
function sourcesOf(field: FieldDraft): SourceChoice[] {
  if (field.type === 'item') return []
  const own = fields.value.flatMap((other) =>
    other.id && other.id !== field.id && other.type === field.type
      ? [fieldChoice({ ...other, id: other.id }, props.className, false)]
      : [],
  )
  const others = props.others.flatMap((cls) =>
    cls.fields
      .filter((other) => other.type === field.type && other.id !== field.id)
      .map((other) => fieldChoice(other, cls.name, true)),
  )
  return [...own, ...others, ...builtinChoices(field.type, props.blocks, field.id)]
}

// Another field follows it, here, in another class or in a built-in one: it
// follows nothing itself.
function followed(field: FieldDraft): boolean {
  const id = field.id
  if (!id) return false
  return (
    fields.value.some((other) => other.follows?.field_id === id) ||
    [...props.others, ...props.blocks].some((cls) =>
      cls.fields.some((other) => other.follows?.field_id === id),
    )
  )
}

// The field whose Copy or follow is open, by its key (it may move meanwhile).
const sourceOf = ref<string | null>(null)
const sourceField = computed(() => fields.value.find((field) => field.key === sourceOf.value))
const sourceShown = computed({
  get: () => !!sourceField.value,
  set: (open: boolean) => {
    if (!open) sourceOf.value = null
  },
})
function applySource(picked: SourcePicked) {
  const field = sourceField.value
  if (!field) return
  field.copyFrom = picked.copyFrom
  field.copyValues = picked.copyValues
  field.follows = picked.follows
}

// The copy lands right under its field, its name field focused to rename it.
function duplicate(index: number) {
  const source = fields.value[index]
  if (!source) return
  const names = fields.value.map((field) => field.name)
  fields.value.splice(index + 1, 0, duplicateField(source, props.className, names))
  void nextTick(() => {
    const rows = list.value?.querySelectorAll<HTMLElement>('[data-field-row]')
    rows?.[index + 1]?.querySelector<HTMLInputElement>('input')?.focus()
  })
}
</script>

<template>
  <Card>
    <CardHeader :title="title" :hint="String(fields.length)">
      <template v-if="tip" #title>
        {{ title }}
        <InfoTip class="c-tip" :aria-label="`About ${title.toLowerCase()}`">
          <template #trigger>
            <Icon name="info" :size="16" />
          </template>
          {{ tip }}
        </InfoTip>
      </template>
      <template v-if="$slots.actions" #actions><slot name="actions" /></template>
    </CardHeader>
    <CardEmpty v-if="!fields.length" :interactive="false">{{ empty }}</CardEmpty>
    <!-- Read only: every input of the fields shut; the ⓘ in the header stays open. -->
    <fieldset ref="list" class="c-fields" :disabled="readonly">
      <ClassFieldRow
        v-for="(field, index) in fields"
        :key="field.key"
        v-model:field="fields[index]!"
        :index="index"
        :count="fields.length"
        :error="errors[field.key]"
        :types="fieldTypes(field)"
        :type-locked="typeLocked(field)"
        :accepts-options="acceptsOptions"
        :usage="usageText(field)"
        :handle-hint="hintId"
        :readonly="readonly"
        :reorderable="reorderable"
        :stored-default="known(field)?.default ?? null"
        :in-use="inUse"
        v-bind="reorder.item(index)"
        data-field-row
        @menu="(key) => onMenu(index, key)"
        @handle-key="(event) => onKey(event, index)"
      />
    </fieldset>
    <FieldSourceModal
      v-if="sourceField"
      v-model:show="sourceShown"
      :field="sourceField"
      :choices="sourcesOf(sourceField)"
      :followed="followed(sourceField)"
      @apply="applySource"
    />
    <span v-if="reorderable" :id="hintId" class="c-spoken"
      >Drag, or press up or down arrow, to move the field.</span
    >
    <CardRows v-if="!readonly" class="c-add">
      <Row @activate="fields.push(emptyField())">
        <template #leading>
          <RowTile dashed><icons.add /></RowTile>
        </template>
        <span class="t-line t-brand">Add field</span>
      </Row>
    </CardRows>
  </Card>
</template>

<style scoped>
/* The field editors end with the add row under a line, as each field sits
   under its own; its text a step under the line (the row's own half step and
   another half), as at the card's edges. */
.c-add {
  border-top: 1px solid var(--color-border);
  padding-top: calc(var(--ik-card-step) / 2);
}
/* The fields one under another, as the card's own children were: the
   kit's slot (the list's ::after) is drawn in this box. */
.c-fields {
  position: relative;
  display: grid;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}
/* Words for a screen reader only. */
.c-spoken {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
/* The ⓘ beside the title, in the title's line and quieter than it. */
.c-tip {
  margin-left: 4px;
  color: var(--color-text-muted);
  vertical-align: -2px;
}
</style>
