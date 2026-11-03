<script setup lang="ts">
import { computed } from 'vue'
import { NDatePicker, NInput } from 'naive-ui'
import { FormField, FormSelect, type FormSelectOption } from '@inator/ui-kit'
import { clearedText } from '../lib/builtin'
import type { ThingDraft } from '../lib/thingForm'
import { filledCount, type BlockField } from '../lib/thingFormBlocks'
import ClassFieldInput from './ClassFieldInput.vue'
import ThingFormGrid from './ThingFormGrid.vue'
import ThingFormSection from './ThingFormSection.vue'

// The Thing form's Purchase & warranty block; it fills the form's draft and
// field values, and names a currency picked by hand.
const props = defineProps<{
  draft: ThingDraft
  values: Record<string, string>
  /** The workspace's custom fields of Purchase & warranty. */
  fields: BlockField[]
  shows: (column: string) => boolean
  errors: { price?: string; currency?: string }
  currencyChoices: FormSelectOption[]
  removed: boolean
  lit: boolean
}>()
const emit = defineEmits<{ remove: []; undo: []; currency: [value: string | number | null] }>()

const cleared = computed(() =>
  clearedText(props.draft, 'purchase', filledCount(props.fields, props.values)),
)
</script>

<template>
  <ThingFormSection
    name="purchase"
    title="Purchase & warranty"
    :lit="lit"
    :removed="removed"
    :cleared="cleared"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <ThingFormGrid>
      <FormField
        v-if="shows('purchased_at')"
        label="Bought on"
        optional
        surface
        data-focus="purchased_at"
      >
        <n-date-picker
          v-model:formatted-value="draft.purchased_at"
          type="date"
          value-format="yyyy-MM-dd"
          clearable
          placeholder="Pick a date"
        />
      </FormField>
      <FormField v-if="shows('vendor')" label="Shop" optional surface data-focus="vendor">
        <n-input v-model:value="draft.vendor" maxlength="200" placeholder="Where you bought it" />
      </FormField>
      <FormField label="Price" optional :error="errors.price" surface data-focus="price">
        <n-input v-model:value="draft.price" inputmode="decimal" placeholder="0.00" />
      </FormField>
      <FormField label="Currency" :error="errors.currency" surface>
        <FormSelect
          :value="draft.currency"
          :options="currencyChoices"
          filterable
          aria-label="Currency"
          @update:value="(value) => emit('currency', value)"
        />
      </FormField>
      <FormField
        v-if="shows('warranty_until')"
        label="Warranty until"
        optional
        surface
        data-focus="warranty_until"
      >
        <n-date-picker
          v-model:formatted-value="draft.warranty_until"
          type="date"
          value-format="yyyy-MM-dd"
          clearable
          placeholder="Pick a date"
        />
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
