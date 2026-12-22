<script setup lang="ts">
import { computed } from 'vue'
import { Field, FormGrid, FormSection, NumberInput, TextInput } from '@inator3000/ui-kit/v2'
import { clearedText } from '../lib/builtin'
import { orderedBlock } from '../lib/builtinFields'
import type { ThingDraft } from '../lib/thingForm'
import { filledCount, type BlockField } from '../lib/thingFormBlocks'
import ClassFieldInput from './ClassFieldInput.vue'

// The Thing form's Details block; it fills the form's draft and field values.
const props = defineProps<{
  draft: ThingDraft
  values: Record<string, string>
  /** The workspace's custom fields of Details. */
  fields: BlockField[]
  /** Its fields in the workspace's order, built-in by column, custom by id. */
  order?: string[]
  /** Its custom fields' errors by field id. */
  fieldErrors: Record<string, string>
  shows: (column: string) => boolean
  quantityError?: string
  removed: boolean
  lit: boolean
}>()
const emit = defineEmits<{ remove: []; undo: [] }>()

// The block's fields as the workspace orders them, built-in and custom mixed.
const entries = computed(() => orderedBlock('details', props.fields, props.order))

const cleared = computed(() =>
  clearedText(props.draft, 'details', filledCount(props.fields, props.values)),
)
</script>

<template>
  <FormSection
    name="details"
    title="Details"
    :lit="lit"
    :removed="removed"
    :cleared="cleared"
    remove-label="Remove Details from this thing"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <FormGrid>
      <template
        v-for="entry in entries"
        :key="entry.kind === 'custom' ? entry.field.id : entry.field.column"
      >
        <ClassFieldInput
          v-if="entry.kind === 'custom'"
          v-model="values[entry.field.id]"
          :field="entry.field"
          :error="fieldErrors[entry.field.id]"
        />
        <Field
          v-else-if="entry.field.column === 'quantity'"
          label="Quantity"
          :error="quantityError"
          data-focus="quantity"
        >
          <NumberInput v-model="draft.quantity" :min="0" :precision="0" stepper />
        </Field>
        <Field
          v-else-if="entry.field.column === 'manufacturer' && shows('manufacturer')"
          label="Manufacturer"
          optional
          data-focus="manufacturer"
        >
          <TextInput v-model="draft.manufacturer" maxlength="200" placeholder="Sony" />
        </Field>
        <Field
          v-else-if="entry.field.column === 'model' && shows('model')"
          label="Model"
          optional
          data-focus="model"
        >
          <TextInput v-model="draft.model" maxlength="200" placeholder="ILCE-7M3" />
        </Field>
        <Field
          v-else-if="entry.field.column === 'serial_number' && shows('serial_number')"
          label="Serial number"
          optional
          data-focus="serial_number"
        >
          <TextInput v-model="draft.serial_number" maxlength="200" placeholder="S/N" />
        </Field>
      </template>
    </FormGrid>
  </FormSection>
</template>
