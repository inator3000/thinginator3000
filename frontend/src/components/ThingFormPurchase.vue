<script setup lang="ts">
import { computed } from 'vue'
import {
  Button,
  ComboBox,
  DateInput,
  Field,
  FormGrid,
  FormSection,
  TextInput,
} from '@inator/ui-kit/v2'
import { clearedText } from '../lib/builtin'
import type { CurrencyChoice } from '../lib/currency'
import type { ThingDraft } from '../lib/thingForm'
import { filledCount, type BlockField } from '../lib/thingFormBlocks'
import { warrantyChoices } from '../lib/warranty'
import ClassFieldInput from './ClassFieldInput.vue'

// The Thing form's Purchase & warranty block; it fills the form's draft and
// field values, and names a currency picked by hand.
const props = defineProps<{
  draft: ThingDraft
  values: Record<string, string>
  /** The workspace's custom fields of Purchase & warranty. */
  fields: BlockField[]
  shows: (column: string) => boolean
  errors: { price?: string; currency?: string }
  currencyChoices: CurrencyChoice[]
  removed: boolean
  lit: boolean
}>()
const emit = defineEmits<{ remove: []; undo: []; currency: [value: string | number | null] }>()

// From the day it was bought, a day the form may leave out: then from today.
const warranty = computed(() =>
  warrantyChoices(props.shows('purchased_at') ? props.draft.purchased_at : null),
)

const cleared = computed(() =>
  clearedText(props.draft, 'purchase', filledCount(props.fields, props.values)),
)
</script>

<template>
  <FormSection
    name="purchase"
    title="Purchase & warranty"
    :lit="lit"
    :removed="removed"
    :cleared="cleared"
    remove-label="Remove from this thing"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <FormGrid>
      <Field v-if="shows('purchased_at')" label="Bought on" optional data-focus="purchased_at">
        <DateInput v-model="draft.purchased_at" clearable placeholder="Pick a date" />
      </Field>
      <Field v-if="shows('vendor')" label="Shop" optional data-focus="vendor">
        <TextInput v-model="draft.vendor" maxlength="200" placeholder="Where you bought it" />
      </Field>
      <Field label="Price" optional :error="errors.price" data-focus="price">
        <TextInput v-model="draft.price" inputmode="decimal" placeholder="0.00" />
      </Field>
      <Field label="Currency" :error="errors.currency">
        <!-- Some 170 codes: a list to search through by code, symbol or name. -->
        <ComboBox
          :model-value="draft.currency"
          :options="currencyChoices"
          filterable
          aria-label="Currency"
          @update:model-value="(value) => emit('currency', Array.isArray(value) ? null : value)"
        />
      </Field>
      <Field
        v-if="shows('warranty_until')"
        label="Warranty until"
        optional
        data-focus="warranty_until"
      >
        <DateInput v-model="draft.warranty_until" clearable placeholder="Pick a date" />
        <span class="t-warranty-chips">
          <Button
            v-for="choice in warranty.choices"
            :key="choice.years"
            size="small"
            :aria-label="`${choice.label}: warranty for ${choice.years} ${choice.years === 1 ? 'year' : 'years'}`"
            :aria-pressed="draft.warranty_until === choice.until"
            @click="draft.warranty_until = choice.until"
            >{{
              choice.label
            }}</Button
          >
          <span v-if="warranty.fromToday" class="t-warranty-chips__hint">{{
            shows('purchased_at') ? 'counted from today: no Bought on date' : 'counted from today'
          }}</span>
        </span>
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

<style scoped>
.t-warranty-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.t-warranty-chips__hint {
  color: var(--color-text-muted);
  font-size: var(--inator-font-caption);
}
</style>
