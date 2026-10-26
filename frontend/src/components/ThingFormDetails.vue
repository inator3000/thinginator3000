<script setup lang="ts">
import { computed } from 'vue'
import { NInput, NInputNumber } from 'naive-ui'
import { FormField } from '@inator/ui-kit'
import { clearedText } from '../lib/builtin'
import type { ThingDraft } from '../lib/thingForm'
import { filledCount, type BlockField } from '../lib/thingFormBlocks'
import ClassFieldInput from './ClassFieldInput.vue'
import ThingFormGrid from './ThingFormGrid.vue'
import ThingFormSection from './ThingFormSection.vue'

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
  <ThingFormSection
    name="details"
    title="Details"
    :lit="lit"
    :removed="removed"
    :cleared="cleared"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <ThingFormGrid>
      <FormField
        v-if="shows('manufacturer')"
        label="Manufacturer"
        optional
        surface
        data-focus="manufacturer"
      >
        <n-input v-model:value="draft.manufacturer" maxlength="200" placeholder="Sony" />
      </FormField>
      <FormField v-if="shows('model')" label="Model" optional surface data-focus="model">
        <n-input v-model:value="draft.model" maxlength="200" placeholder="ILCE-7M3" />
      </FormField>
      <FormField
        v-if="shows('serial_number')"
        label="Serial number"
        optional
        surface
        data-focus="serial_number"
      >
        <n-input v-model:value="draft.serial_number" maxlength="200" placeholder="S/N" />
      </FormField>
      <FormField label="Quantity" :error="quantityError" surface data-focus="quantity">
        <n-input-number v-model:value="draft.quantity" :min="1" :precision="0" placeholder="" />
      </FormField>
      <ClassFieldInput
        v-for="field in fields"
        :key="field.id"
        v-model="values[field.id]"
        :field="field"
      />
    </ThingFormGrid>
  </ThingFormSection>
</template>
