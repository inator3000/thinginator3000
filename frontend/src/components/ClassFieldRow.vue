<script setup lang="ts">
import { computed } from 'vue'
import { NInput, NInputNumber } from 'naive-ui'
import { ActionMenu, FormField, FormSelect, ToggleField } from '@inator/ui-kit'
import type { FieldType } from '../api/contracts'
import { FIELD_TYPE_LABELS, type FieldDraft, slotPreview } from '../lib/classes'

/** One field of a class (or of a built-in class) as its editor shows it. */
const props = withDefaults(
  defineProps<{
    index: number
    count: number
    error?: string
    types?: readonly FieldType[]
    /** The server refuses a new type for a field in use; the select says so first. */
    typeLocked?: boolean
    /** Classes an item slot may ask for. */
    acceptsOptions?: { label: string; value: string }[]
    /** "3 values", "2 things in it": what deleting the field touches. */
    usage?: string
  }>(),
  {
    error: '',
    types: () => ['text', 'number', 'item'],
    typeLocked: false,
    acceptsOptions: () => [],
    usage: '',
  },
)
const field = defineModel<FieldDraft>('field', { required: true })
const emit = defineEmits<{ menu: [key: 'up' | 'down' | 'delete'] }>()

const typeOptions = computed(() =>
  props.types.map((value) => ({ value, label: FIELD_TYPE_LABELS[value] })),
)
const menu = computed(() => [
  { key: 'up', label: 'Move up', disabled: props.index === 0 },
  { key: 'down', label: 'Move down', disabled: props.index === props.count - 1 },
  { key: 'delete', label: 'Delete field' },
])
const acceptsName = computed(
  () =>
    props.acceptsOptions.find((option) => option.value === (field.value.accepts ?? ''))?.label ??
    'Any thing',
)

function setType(type: FieldType) {
  const item = field.value
  item.type = type
  if (type !== 'item') {
    item.min = 0
    item.max = null
    item.accepts = null
  } else {
    item.required = false
    item.unit = ''
  }
}
</script>

<template>
  <div class="c-field" :class="{ 'c-field--error': error }">
    <div class="c-field__top">
      <FormField label="Field name" :error="error" surface>
        <n-input
          v-model:value="field.name"
          maxlength="80"
          placeholder="Capacity, Hostname, RAM…"
          :status="error ? 'error' : undefined"
          :aria-label="`Field ${index + 1} name`"
        />
      </FormField>
      <FormField label="Type" surface class="c-field__type">
        <FormSelect
          :value="field.type"
          :options="typeOptions"
          :disabled="typeLocked"
          :aria-label="`Field ${index + 1} type`"
          @update:value="(value) => setType(value as FieldType)"
        />
      </FormField>
      <div class="c-field__menu">
        <ActionMenu
          :options="menu"
          aria-label="Field actions"
          @select="(key) => emit('menu', key as 'up' | 'down' | 'delete')"
        />
      </div>
    </div>

    <div v-if="field.type === 'item'" class="c-field__slot">
      <FormField label="Required" group surface>
        <n-input-number
          :value="field.min"
          :min="0"
          placeholder="0"
          :max="100"
          :precision="0"
          button-placement="both"
          aria-label="Required count"
          @update:value="(value) => (field.min = value ?? 0)"
        />
      </FormField>
      <FormField label="Max" group surface>
        <n-input-number
          v-model:value="field.max"
          :min="Math.max(1, field.min)"
          :max="1000"
          :precision="0"
          clearable
          placeholder="No limit"
          button-placement="both"
          aria-label="Maximum count"
        />
      </FormField>
      <FormField label="Accepts" surface class="c-field__accepts">
        <FormSelect
          :value="field.accepts ?? ''"
          :options="acceptsOptions"
          filterable
          aria-label="Accepted class"
          @update:value="(value) => (field.accepts = value ? String(value) : null)"
        />
      </FormField>
    </div>
    <div v-else class="c-field__value">
      <FormField v-if="field.type === 'number'" label="Unit" optional surface>
        <n-input
          v-model:value="field.unit"
          maxlength="16"
          placeholder="GB, Hz, W"
          aria-label="Unit"
        />
      </FormField>
      <ToggleField
        v-model="field.required"
        size="small"
        label="Required"
        description="Empty shows as needing attention"
        class="c-field__required"
      />
    </div>

    <p class="c-field__preview">
      <span class="t-dim">A thing sees:</span>
      <span class="t-strong">{{ field.name.trim() || 'this field' }}</span>
      <span class="t-muted">
        ·
        {{
          field.type === 'item'
            ? `item · ${acceptsName} · ${slotPreview(field.min, field.max)}`
            : `${field.type}${field.unit.trim() && field.type === 'number' ? ` · ${field.unit.trim()}` : ''}${field.required ? ' · required' : ''}`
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
  padding: 14px var(--inator-page-card-padding, 20px);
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
/* The menu sits level with the inputs, below the fields' labels. */
.c-field__menu {
  display: flex;
  align-items: center;
  height: 34px;
  margin-top: 25px;
}
.c-field__slot {
  display: grid;
  grid-template-columns: 150px 150px minmax(0, 1fr);
  align-items: start;
  gap: 10px 12px;
}
/* ui-kit 1.0.0: a group FormField's legend ignores the flex gap; give it the
   6 px the label variant has, so these captions sit like "Field name". */
.c-field__slot :deep(legend.inator-form-field__label) {
  padding-bottom: 6px;
}
.c-field__slot :deep(.n-input-number) {
  width: 100%;
}
.c-field__value {
  display: grid;
  grid-template-columns: 170px minmax(0, 1fr);
  align-items: end;
  gap: 10px 12px;
}
.c-field__value > :only-child {
  grid-column: 1 / -1;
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
  .c-field__slot {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .c-field__accepts {
    grid-column: 1 / -1;
  }
  .c-field__value {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
