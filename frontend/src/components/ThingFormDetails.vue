<script setup lang="ts">
import { computed } from 'vue'
import { Field, FormGrid, FormSection, NumberInput, TextInput } from '@inator/ui-kit/v2'
import { clearedText } from '../lib/builtin'
import type { ThingDraft } from '../lib/thingForm'
import { filledCount, type BlockField } from '../lib/thingFormBlocks'
import ClassFieldInput from './ClassFieldInput.vue'

// The Thing form's Details block; it fills the form's draft and field values.
const props = defineProps<{
  draft: ThingDraft
  values: Record<string, string>
  /** The workspace's custom fields of Details. */
  fields: BlockField[]
  shows: (column: string) => boolean
  quantityError?: string
  removed: boolean
  lit: boolean
}>()
const emit = defineEmits<{ remove: []; undo: [] }>()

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
    remove-label="Remove from this thing"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <FormGrid>
      <Field v-if="shows('manufacturer')" label="Manufacturer" optional data-focus="manufacturer">
        <TextInput v-model="draft.manufacturer" maxlength="200" placeholder="Sony" />
      </Field>
      <Field v-if="shows('model')" label="Model" optional data-focus="model">
        <TextInput v-model="draft.model" maxlength="200" placeholder="ILCE-7M3" />
      </Field>
      <Field
        v-if="shows('serial_number')"
        label="Serial number"
        optional
        data-focus="serial_number"
      >
        <TextInput v-model="draft.serial_number" maxlength="200" placeholder="S/N" />
      </Field>
      <Field label="Quantity" :error="quantityError" data-focus="quantity">
        <NumberInput
          :model-value="draft.quantity"
          :min="1"
          :precision="0"
          stepper
          @update:model-value="(value) => (draft.quantity = value ?? 0)"
        />
      </Field>
      <ClassFieldInput
        v-for="field in fields"
        :key="field.id"
        v-model="values[field.id]"
        :field="field"
      />
    </FormGrid>
  </FormSection>
</template>
