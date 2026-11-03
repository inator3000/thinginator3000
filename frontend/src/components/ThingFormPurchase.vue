<script setup lang="ts">
import { computed } from 'vue'
import { NDatePicker, NInput } from 'naive-ui'
import { FormField, FormSelect, type FormSelectOption, SoftButton } from '@inator/ui-kit'
import { clearedText } from '../lib/builtin'
import type { ThingDraft } from '../lib/thingForm'
import { filledCount, type BlockField } from '../lib/thingFormBlocks'
import { warrantyChoices } from '../lib/warranty'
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

// From the day it was bought, a day the form may leave out: then from today.
const warranty = computed(() =>
  warrantyChoices(props.shows('purchased_at') ? props.draft.purchased_at : null),
)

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
        <span class="t-warranty-chips">
          <SoftButton
            v-for="choice in warranty.choices"
            :key="choice.years"
            size="tiny"
            :aria-label="`${choice.label}: warranty for ${choice.years} ${choice.years === 1 ? 'year' : 'years'}`"
            :aria-pressed="draft.warranty_until === choice.until"
            @click="draft.warranty_until = choice.until"
            >{{
              choice.label
            }}</SoftButton
          >
          <span v-if="warranty.fromToday" class="t-warranty-chips__hint">{{
            shows('purchased_at') ? 'counted from today: no Bought on date' : 'counted from today'
          }}</span>
        </span>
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
