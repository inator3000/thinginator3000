<script setup lang="ts">
import { computed, watch } from 'vue'
import {
  ActionMenu,
  Button,
  ComboBox,
  DateInput,
  Field,
  Icon,
  NumberInput,
  Select,
  TextInput,
  ToggleField,
} from '@inator3000/ui-kit/v2'
import type { FieldType } from '../api/contracts'
import {
  CONVERTING_TYPES,
  emptyOption,
  FIELD_TYPE_LABELS,
  FIELD_TYPES,
  type FieldDraft,
  type FieldMenuKey,
  slotMax,
} from '../lib/classes'
import { BOOLEAN_OPTIONS } from '../lib/fieldValues'
import ChoiceOptionsEditor from './ChoiceOptionsEditor.vue'

/** One field of a class (or of a built-in class) as its editor shows it. */
const props = withDefaults(
  defineProps<{
    index: number
    count: number
    error?: string
    types?: readonly FieldType[]
    /** The server refuses a new type for a field in use; the select says so first. */
    typeLocked?: boolean
    /** Classes an item slot may ask for (none picked = any thing). */
    acceptsOptions?: { label: string; value: string }[]
    /** "3 values", "2 things in it": how much of it things use, beside the name. */
    usage?: string
    /** The id of what says how the handle moves the field. */
    handleHint?: string
    /** Read, not changed (a viewer): no handle and no menu. */
    readonly?: boolean
    /** Moved here (a handle, Move up and down), or in another place (a built-in class's Order). */
    reorderable?: boolean
    /** The default as saved: a new one may be written into the Things left empty. */
    storedDefault?: string | null
    /** Things carry the class: a new default may fill their empty fields. */
    inUse?: boolean
  }>(),
  {
    error: '',
    types: () => FIELD_TYPES,
    typeLocked: false,
    acceptsOptions: () => [],
    usage: '',
    handleHint: undefined,
    readonly: false,
    reorderable: true,
    storedDefault: null,
    inUse: false,
  },
)
const field = defineModel<FieldDraft>('field', { required: true })
// A slot is required while its count asks for any (a cleared count is none).
const slotRequired = computed(() => (field.value.min ?? 0) > 0)
// What the slot's count asks, its Max included as the save keeps it (never
// below Required): "Needs 2 or more", "Needs exactly 2", "Needs 2 to 5".
// "Or more" beside a Max of 2 would contradict it. The longest of these
// ("Needs 100 to 1000") is no wider than "Needs 100 or more", so the row
// keeps its one line where "Needs 100, no more" would wrap.
const slotCaption = computed(() => {
  const min = field.value.min ?? 0
  if (min <= 0) return 'May stay empty'
  const max = slotMax(min, field.value.max)
  if (max == null) return `Needs ${min} or more`
  return max === min ? `Needs exactly ${min}` : `Needs ${min} to ${max}`
})
const emit = defineEmits<{
  menu: [key: FieldMenuKey]
  /** A key on the handle (↑ ↓ move the field); the kit's reorder hears its press. */
  handleKey: [event: KeyboardEvent]
}>()

const typeOptions = computed(() =>
  props.types.map((value) => ({ value, label: FIELD_TYPE_LABELS[value] })),
)
const menu = computed(() => [
  ...(props.reorderable
    ? [
        { key: 'up', label: 'Move up', disabled: props.index === 0 },
        { key: 'down', label: 'Move down', disabled: props.index === props.count - 1 },
      ]
    : []),
  // Where its values come from, set in a dialog: a value field's, saved or new.
  ...(field.value.type !== 'item' ? [{ key: 'source', label: 'Copy or follow…' }] : []),
  { key: 'duplicate', label: 'Duplicate field' },
  { key: 'delete', label: 'Delete field' },
])
// A default new or changed on a saved field of a class in use: Save may write
// it into the Things that leave the field empty, too.
const canFill = computed(
  () =>
    props.inUse &&
    !!field.value.id &&
    !!field.value.default.trim() &&
    field.value.default.trim() !== (props.storedDefault ?? ''),
)
// The values it copies once, on Save (a duplicate's, or Copy or follow's).
const copies = computed(() => (field.value.copyValues ? field.value.copyFrom : null))
function stopCopying() {
  field.value.copyFrom = null
  field.value.copyValues = false
}
const defaultPlaceholder = computed(
  () => ({ number: '0', url: 'https://…', text: 'Empty' })[field.value.type as 'text'] ?? '',
)
// A date's, a choice's and a yes/no's default is picked, not typed: empty is none.
const pickedDefault = computed({
  get: () => field.value.default || null,
  set: (next: string | null) => {
    field.value.default = next ?? ''
  },
})
const defaultChoices = computed(() =>
  field.value.options
    .map((option) => option.text.trim())
    .filter(Boolean)
    .map((text) => ({ value: text, label: text })),
)
const defaultName = computed(
  () => `${field.value.name.trim() || `Field ${props.index + 1}`} default`,
)

// A choice's default is one of its options: it follows that option's new
// name as it is typed, and goes when the option goes.
watch(
  () => field.value.options.map((option) => [option.key, option.text.trim()] as const),
  (now, before) => {
    const item = field.value
    if (item.type !== 'choice' || !item.default) return
    const key = before.find(([, text]) => text === item.default)?.[0]
    if (key === undefined) return
    item.default = now.find(([other]) => other === key)?.[1] ?? ''
  },
)

function setType(type: FieldType | null) {
  if (type === null || type === field.value.type) return
  const item = field.value
  // A default typed for one of these may be no value of the other.
  if (CONVERTING_TYPES.includes(type) || CONVERTING_TYPES.includes(item.type)) item.default = ''
  item.type = type
  if (type === 'choice' && !item.options.length) item.options = [emptyOption()]
  // A source is of its follower's type: another type drops what the field
  // copied or followed (the save would refuse it), a slot's too.
  item.follows = null
  item.copyFrom = null
  item.copyValues = false
  if (type !== 'item') {
    item.min = 0
    item.max = null
    item.accepts = []
  } else {
    // A slot holds Things, not values: no default.
    item.required = false
    item.unit = ''
    item.default = ''
  }
}
</script>

<template>
  <div class="c-field" :class="{ 'c-field--error': error }">
    <div class="c-field__top">
      <!-- How many things have a value here ("6 values"), beside the caption. -->
      <Field label="Field name" :hint="usage || undefined" :error="error">
        <TextInput
          v-model="field.name"
          maxlength="80"
          placeholder="Capacity, Hostname, RAM…"
          :aria-label="`Field ${index + 1} name`"
        />
      </Field>
      <Field label="Type" class="c-field__type">
        <Select
          :model-value="field.type"
          :options="typeOptions"
          :disabled="typeLocked"
          :aria-label="`Field ${index + 1} type`"
          @update:model-value="setType"
        />
      </Field>
      <div v-if="!readonly" class="c-field__menu">
        <button
          v-if="reorderable"
          type="button"
          class="c-field__handle ik-reorder-handle"
          :aria-label="`Move ${field.name.trim() || `field ${index + 1}`}`"
          aria-roledescription="drag handle"
          :aria-describedby="handleHint"
          title="Drag, or press ↑ ↓, to move"
          @keydown="emit('handleKey', $event)"
        >
          <Icon name="drag" :size="18" />
        </button>
        <!-- A row's action shown as its icon: quiet, frameless at rest. -->
        <ActionMenu
          :options="menu"
          variant="quiet"
          aria-label="Field actions"
          @select="(key) => emit('menu', key as FieldMenuKey)"
        />
      </div>
    </div>

    <div v-if="field.type === 'item'" class="c-field__slot">
      <Field label="Required" class="c-field__min">
        <NumberInput
          v-model="field.min"
          :min="0"
          placeholder="0"
          :max="100"
          :precision="0"
          stepper
          aria-label="Required count"
        />
      </Field>
      <Field label="Max" class="c-field__max">
        <NumberInput
          v-model="field.max"
          :min="Math.max(1, field.min ?? 0)"
          :max="1000"
          :precision="0"
          placeholder="No limit"
          stepper
          aria-label="Maximum count"
        />
      </Field>
      <Field label="Accepts" class="c-field__accepts">
        <ComboBox
          :model-value="field.accepts"
          :options="acceptsOptions"
          multiple
          placeholder="Any thing"
          aria-label="Accepted classes"
          @update:model-value="
            (value) => (field.accepts = Array.isArray(value) ? value.map(String) : [])
          "
        />
      </Field>
      <!-- A value field's Required switch, in its place: a slot is required
           by its count, and the switch is the count's, both ways. On while it
           asks for any; switched on it asks for one, off for none. The row
           keeps the height and the end it had as a value field. -->
      <ToggleField
        :model-value="slotRequired"
        label="Required"
        :description="slotCaption"
        class="c-field__required"
        @update:model-value="(on: boolean) => (field.min = on ? 1 : 0)"
      />
    </div>
    <div v-else class="c-field__value">
      <Field v-if="field.type === 'number'" label="Unit" optional class="c-field__unit">
        <TextInput v-model="field.unit" maxlength="16" placeholder="GB, Hz, W" aria-label="Unit" />
      </Field>
      <Field label="Default" optional class="c-field__default">
        <DateInput
          v-if="field.type === 'date'"
          v-model="pickedDefault"
          clearable
          placeholder="None"
          :aria-label="defaultName"
        />
        <Select
          v-else-if="field.type === 'choice' || field.type === 'boolean'"
          v-model="pickedDefault"
          :options="field.type === 'choice' ? defaultChoices : [...BOOLEAN_OPTIONS]"
          clearable
          placeholder="None"
          :aria-label="defaultName"
        />
        <TextInput
          v-else
          v-model="field.default"
          maxlength="2000"
          :inputmode="field.type === 'number' ? 'decimal' : undefined"
          :placeholder="defaultPlaceholder"
          :aria-label="defaultName"
        />
      </Field>
      <ToggleField
        v-model="field.required"
        label="Required"
        description="Empty shows as needing attention"
        class="c-field__required"
      />
    </div>
    <ChoiceOptionsEditor
      v-if="field.type === 'choice'"
      v-model="field.options"
      :field-name="field.name.trim() || `Field ${index + 1}`"
      :readonly="readonly"
      class="c-field__options"
    />
    <ToggleField
      v-if="field.type !== 'item' && canFill"
      v-model="field.fillEmpty"
      label="Fill empty things too"
      description="Things of this class that leave it empty get the default, in their history"
    />
    <!-- Where its values come from, in a line each: set in its ⋮'s Copy or follow.
         One grid for both notes: the words wrap in the first column, the
         buttons share the second and line up with each other (a kit button
         keeps to one line). -->
    <div v-if="field.type !== 'item' && (copies || field.follows)" class="c-field__sources">
      <p v-if="copies" class="c-field__follows">
        <span>
          Copies values from <span class="t-strong">{{ copies.name }}</span> on Save, where a thing
          leaves this field empty.
        </span>
        <Button v-if="!readonly" size="small" variant="quiet" @click="stopCopying"
          >Stop copying</Button
        >
      </p>
      <p v-if="field.follows" class="c-field__follows">
        <span>
          Follows <span class="t-strong">{{ field.follows.name }}</span>: a change there is written
          here on each thing, until this field is changed by hand on it.
        </span>
        <Button v-if="!readonly" size="small" variant="quiet" @click="field.follows = null"
          >Stop following</Button
        >
      </p>
    </div>
  </div>
</template>

<style scoped>
.c-field {
  display: grid;
  gap: 10px;
  padding: 14px var(--ik-card-inset, 20px);
  border-top: 1px solid var(--color-border);
}
.c-field--error {
  background: color-mix(in srgb, var(--color-brand) 5%, transparent);
}
.c-field__top {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 170px auto;
  align-items: start;
  gap: 8px;
}
/* The handle and the menu sit level with the inputs, below the fields' labels. */
.c-field__menu {
  display: flex;
  align-items: center;
  gap: 2px;
  height: 34px;
  margin-top: 25px;
}
/* A finger's target (34px square); it takes no touch scroll, so a drag
   that starts on it carries the field and not the page. */
.c-field__handle {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  padding: 0;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--color-text-muted);
  cursor: grab;
  touch-action: none;
}
.c-field__handle:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: -2px;
}
@media (hover: hover) {
  .c-field__handle:hover {
    background: var(--color-surface-2);
    color: var(--color-text);
  }
}
/* Lifted by the kit's reorder: the copy under the pointer is held. */
.ik-reorder-lifted .c-field__handle {
  cursor: grabbing;
}
.c-field__slot {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px 12px;
}
/* The slot's numbers, its classes and the shut switch in one line wherever
   a number field's unit, default and switch are. */
/* Wide enough for its stepper's two buttons and a three-digit count between them. */
.c-field__min {
  flex: 0 1 130px;
  min-width: 130px;
}
.c-field__max {
  flex: 0 1 150px;
  min-width: 150px;
}
.c-field__accepts {
  flex: 1 1 80px;
  min-width: 0;
}
.c-field__slot .c-field__required {
  flex: 1 1 170px;
}
.c-field__value {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px 12px;
}
.c-field__unit,
.c-field__default {
  flex: 0 1 170px;
  min-width: 120px;
}
.c-field__required {
  flex: 1 1 220px;
}
.c-field__sources {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px 12px;
  color: var(--color-text-muted);
  font-size: 13px;
}
/* Each note is a row of the grid above: its words, then its button. */
.c-field__follows {
  display: contents;
}
.c-field__follows > span {
  grid-column: 1;
  min-width: 0;
}
@media (max-width: 600px) {
  .c-field__top {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .c-field__type {
    grid-column: 1 / -1;
    grid-row: 2;
  }
  .c-field__min,
  .c-field__max {
    flex: 1 1 0;
  }
  .c-field__accepts,
  .c-field__slot .c-field__required {
    flex: 1 1 100%;
  }
  .c-field__value {
    flex-direction: column;
    align-items: stretch;
  }
  .c-field__unit,
  .c-field__default,
  .c-field__required {
    flex: none;
  }
}
</style>
