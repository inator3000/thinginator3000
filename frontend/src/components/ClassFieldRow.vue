<script setup lang="ts">
import { computed } from 'vue'
import {
  ActionMenu,
  Button,
  ComboBox,
  Field,
  Icon,
  NumberInput,
  Select,
  TextInput,
  ToggleField,
} from '@inator/ui-kit/v2'
import type { FieldType } from '../api/contracts'
import {
  FIELD_TYPE_LABELS,
  type FieldDraft,
  type FieldMenuKey,
  orList,
  slotPreview,
} from '../lib/classes'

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
    /** "3 values", "2 things in it": what deleting the field touches. */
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
    /** The class's other saved fields of this one's type, that a saved field
     * may copy values from and follow; `followable` if it follows nothing. */
    sources?: { value: string; label: string; followable: boolean }[]
    /** Another field of the class follows this one: it follows nothing itself. */
    followed?: boolean
    /** The class's name, as a source is named ("Gadget → Price"). */
    className?: string
  }>(),
  {
    error: '',
    types: () => ['text', 'number', 'url', 'item'],
    typeLocked: false,
    acceptsOptions: () => [],
    usage: '',
    handleHint: undefined,
    readonly: false,
    reorderable: true,
    storedDefault: null,
    inUse: false,
    sources: () => [],
    followed: false,
    className: '',
  },
)
const field = defineModel<FieldDraft>('field', { required: true })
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
// A saved value field may take the values of another of its class once, on
// Save, where a thing leaves it empty, and may follow it from then on.
const copyable = computed(
  () =>
    !props.readonly && !!field.value.id && field.value.type !== 'item' && props.sources.length > 0,
)
const sourceOptions = computed(() => props.sources.map(({ value, label }) => ({ value, label })))
const picked = computed(() =>
  props.sources.find((source) => source.value === field.value.copyFrom?.field_id),
)
const followsPicked = computed(
  () => !!picked.value && field.value.follows?.field_id === picked.value.value,
)
function setCopy(id: string | null) {
  const source = props.sources.find((item) => item.value === id)
  const item = field.value
  // Following what was picked before goes with it; another source stays.
  if (item.copyFrom && item.follows?.field_id === item.copyFrom.field_id) item.follows = null
  item.copyFrom = source
    ? {
        field_id: source.value,
        column: null,
        name: `${props.className.trim() || 'This class'} → ${source.label}`,
      }
    : null
  item.copyValues = !!source
}
function setFollow(on: boolean) {
  const item = field.value
  if (on && item.copyFrom) item.follows = { ...item.copyFrom }
  else if (!on && followsPicked.value) item.follows = null
}
const defaultPlaceholder = computed(
  () => ({ number: '0', url: 'https://…', text: 'Empty' })[field.value.type as 'text'] ?? '',
)
const acceptsName = computed(
  () =>
    orList(
      field.value.accepts.flatMap(
        (id) => props.acceptsOptions.find((option) => option.value === id)?.label ?? [],
      ),
    ) || 'Any thing',
)

function setType(type: FieldType | null) {
  if (type === null) return
  const item = field.value
  item.type = type
  if (type !== 'item') {
    item.min = 0
    item.max = null
    item.accepts = []
  } else {
    // A slot holds Things, not values: no default, no source.
    item.required = false
    item.unit = ''
    item.default = ''
    item.follows = null
    item.copyFrom = null
    item.copyValues = false
  }
}
</script>

<template>
  <div class="c-field" :class="{ 'c-field--error': error }">
    <div class="c-field__top">
      <Field label="Field name" :error="error">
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
      <!-- A value field's Required switch, in its place and shut: a slot is
           required by its count, so the row keeps the height and the end it
           had as a value field. -->
      <ToggleField
        :model-value="false"
        disabled
        label="Required"
        description="Slots are optional"
        class="c-field__required c-field__required--off"
      />
    </div>
    <div v-else class="c-field__value">
      <Field v-if="field.type === 'number'" label="Unit" optional class="c-field__unit">
        <TextInput v-model="field.unit" maxlength="16" placeholder="GB, Hz, W" aria-label="Unit" />
      </Field>
      <Field label="Default" optional class="c-field__default">
        <TextInput
          v-model="field.default"
          maxlength="2000"
          :inputmode="field.type === 'number' ? 'decimal' : undefined"
          :placeholder="defaultPlaceholder"
          :aria-label="`${field.name.trim() || `Field ${index + 1}`} default`"
        />
      </Field>
      <ToggleField
        v-model="field.required"
        label="Required"
        description="Empty shows as needing attention"
        class="c-field__required"
      />
    </div>
    <ToggleField
      v-if="field.type !== 'item' && canFill"
      v-model="field.fillEmpty"
      label="Fill empty things too"
      description="Things of this class that leave it empty get the default, in their history"
    />
    <ToggleField
      v-if="field.type !== 'item' && !field.id && field.copyFrom"
      v-model="field.copyValues"
      :label="`Copy values from ${field.copyFrom.name}`"
      description="Each thing starts with the value it has there"
    />
    <div v-if="copyable" class="c-field__copy">
      <Field
        label="Copy values from"
        optional
        hint="Once, on Save: things that leave this field empty get the value they have there"
      >
        <Select
          :model-value="field.copyFrom?.field_id ?? null"
          :options="sourceOptions"
          clearable
          placeholder="Nothing"
          :aria-label="`${field.name.trim() || `Field ${index + 1}`} copy values from`"
          @update:model-value="setCopy"
        />
      </Field>
      <ToggleField
        v-if="picked && picked.followable && !followed"
        :model-value="followsPicked"
        :label="`Follow ${picked.label}`"
        description="A change there is written here on each thing where this field is empty or held the same value"
        @update:model-value="setFollow"
      />
    </div>
    <p v-if="field.type !== 'item' && field.follows && !followsPicked" class="c-field__follows">
      <span>
        Follows <span class="t-strong">{{ field.follows.name }}</span>: a change there is written
        here on each thing, until this field is changed by hand on it.
      </span>
      <Button v-if="!readonly" size="small" variant="quiet" @click="field.follows = null"
        >Stop following</Button
      >
    </p>

    <p class="c-field__preview">
      <span class="t-dim">A thing sees:</span>
      <span class="t-strong">{{ field.name.trim() || 'this field' }}</span>
      <span class="t-muted">
        ·
        {{
          field.type === 'item'
            ? `item · ${acceptsName} · ${slotPreview(field.min ?? 0, field.max)}`
            : `${field.type}${field.unit.trim() && field.type === 'number' ? ` · ${field.unit.trim()}` : ''}${field.required ? ' · required' : ''}${field.default.trim() ? ` · ${field.default.trim()} by default` : ''}`
        }}
      </span>
      <span v-if="usage" class="c-field__usage t-mono">{{ usage }}</span>
    </p>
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
/* The kit dims a disabled ToggleField whole, words too: here only its name
   and the switch, and why it is shut reads as the other notes do. */
.c-field__required--off {
  opacity: 1;
}
.c-field__required--off :deep(.ik-toggle-field__label),
.c-field__required--off :deep(.ik-toggle) {
  opacity: 0.6;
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
.c-field__copy {
  display: grid;
  gap: 10px;
}
.c-field__follows {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 6px 12px;
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.c-field__preview {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 6px;
  margin: 0;
  padding: 6px 10px;
  border: 1px dashed var(--color-border);
  border-radius: 8px;
  font-size: 12.5px;
}
.c-field__usage {
  margin-left: auto;
  color: var(--color-text-dim);
  font-size: 11.5px;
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
