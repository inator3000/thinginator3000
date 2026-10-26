<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import { NDatePicker, NInput, NInputNumber, NSelect } from 'naive-ui'
import {
  ActionButton,
  FormField,
  FormSelect,
  FormStack,
  InlineNotice,
  ModalCard,
  ModalFooter,
  SegmentedPicker,
  SoftButton,
  ToggleField,
} from '@inator/ui-kit'
import type { Thing, ThingRef, ThingStatus } from '../api/contracts'
import { clearedText } from '../lib/builtin'
import { useFormFocus } from '../lib/formFocus'
import { STATUS_LABELS } from '../lib/things'
import type { ThingDraft, ThingFormFocus } from '../lib/thingForm'
import { useThingFormState } from '../lib/thingFormState'
import ClassFieldInput from './ClassFieldInput.vue'
import FormBlock from './FormBlock.vue'

const props = withDefaults(
  defineProps<{
    /** The Thing being edited; none to add one. */
    thing?: Thing | null
    /** Where a new Thing goes ("Add inside"); none lets the form pick a place. */
    parent?: ThingRef | null
    /** Start values for a new Thing (the dashboard's quick add passes the name). */
    initial?: Partial<ThingDraft>
    /** A card's pencil: open at this field's section and focus the field. */
    focus?: ThingFormFocus | null
  }>(),
  { thing: null, parent: null, initial: () => ({}), focus: null },
)
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [thing: Thing] }>()

const {
  draft,
  currencyChoices,
  parentId,
  saving,
  failure,
  tagOptions,
  placeOptions,
  classIds,
  fieldValues,
  nextAsset,
  editing,
  errors,
  detailsShown,
  purchaseShown,
  classOptions,
  removed,
  builtinFields,
  shows,
  customFilled,
  formClasses,
  kept,
  classCleared,
  removeClassBlock,
  undoClassBlock,
  pickCurrency,
  dirty,
  save,
} = useThingFormState(props, show, (saved) => {
  emit('saved', saved)
  show.value = false
})

const title = computed(() =>
  editing.value
    ? `Edit ${props.thing?.name}`
    : props.parent
      ? `Add inside ${props.parent.name}`
      : 'Add thing',
)
const statusOptions = (['owned', 'wanted', 'gone'] as ThingStatus[]).map((value) => ({
  value,
  label: STATUS_LABELS[value],
}))

const form = useTemplateRef<HTMLFormElement>('form')
const { flashing, focusField, pointerMoved, onPointerMove } = useFormFocus(
  form,
  () => props.focus,
  show,
)

// A titled section a pencil can open the form at, lit while it is the one asked for.
function section(name: string) {
  return {
    'data-section': name,
    class: ['t-form__section', { 't-form__section--lit': flashing.value === name }],
  }
}
</script>

<template>
  <ModalCard
    v-model:show="show"
    :title="title"
    size="compact"
    :busy="saving"
    :dirty="dirty"
    @after-enter="focusField"
  >
    <form
      ref="form"
      class="t-form"
      :class="{ 't-form--resting': !pointerMoved }"
      @pointermove="onPointerMove"
      @submit.prevent="save"
    >
      <FormStack :gap="16">
        <FormStack>
          <div class="t-form__name">
            <FormField label="Name" :error="errors.name" surface>
              <n-input
                v-model:value="draft.name"
                placeholder="Sony A7 III, Garage, Box of cables…"
                maxlength="200"
                :status="errors.name ? 'error' : undefined"
              />
            </FormField>
            <FormField label="Asset ID" optional :error="errors.asset" surface>
              <n-input
                v-model:value="draft.asset"
                class="t-form__asset"
                :placeholder="editing ? 'None' : nextAsset || 'Next free'"
                inputmode="numeric"
                maxlength="12"
                :status="errors.asset ? 'error' : undefined"
              />
            </FormField>
          </div>
          <FormField v-if="!editing && !parent" label="Where it lives" optional surface>
            <FormSelect
              :value="parentId ?? ''"
              :options="placeOptions"
              filterable
              aria-label="Where it lives"
              @update:value="(value) => (parentId = value ? String(value) : null)"
            />
          </FormField>
          <FormField
            label="Classes"
            optional
            hint="Templates: a Server gets CPU, RAM and PSU slots"
            surface
          >
            <n-select
              v-model:value="classIds"
              multiple
              filterable
              :options="classOptions"
              placeholder="Server, Phone, Display…"
            />
          </FormField>
          <FormField label="Status" group>
            <SegmentedPicker v-model="draft.status" :options="statusOptions" aria-label="Status" />
          </FormField>
          <ToggleField
            v-model="draft.is_place"
            label="It is a place"
            description="A room, shelf or box: it shows under Places."
          />
        </FormStack>

        <FormBlock
          v-if="detailsShown"
          title="Details"
          :removed="removed.details"
          :cleared="clearedText(draft, 'details', customFilled('details'))"
          v-bind="section('details')"
          @remove="removed.details = true"
          @undo="removed.details = false"
        >
          <div class="t-form__grid">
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
            <FormField label="Quantity" :error="errors.quantity" surface data-focus="quantity">
              <n-input-number
                v-model:value="draft.quantity"
                :min="1"
                :precision="0"
                placeholder=""
              />
            </FormField>
            <ClassFieldInput
              v-for="field in builtinFields.details"
              :key="field.id"
              v-model="fieldValues[field.id]"
              :field="field"
            />
          </div>
        </FormBlock>

        <template v-for="block in formClasses" :key="block.id">
          <FormBlock
            v-if="kept(block) || block.applied"
            :title="block.name"
            :removed="!kept(block)"
            :cleared="classCleared(block)"
            @remove="removeClassBlock(block.id)"
            @undo="undoClassBlock(block.id)"
          >
            <FormStack :gap="12">
              <div v-if="block.fields.length" class="t-form__grid">
                <ClassFieldInput
                  v-for="field in block.fields"
                  :key="field.id"
                  v-model="fieldValues[field.id]"
                  :field="field"
                />
              </div>
              <p v-if="block.slots.length" class="t-form__slots">
                Slots {{ block.slots.join(', ') }}: filled on the thing's page.
              </p>
            </FormStack>
          </FormBlock>
        </template>

        <FormBlock
          v-if="purchaseShown"
          title="Purchase & warranty"
          :removed="removed.purchase"
          :cleared="clearedText(draft, 'purchase', customFilled('purchase'))"
          v-bind="section('purchase')"
          @remove="removed.purchase = true"
          @undo="removed.purchase = false"
        >
          <div class="t-form__grid">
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
            <FormField v-if="shows('vendor')" label="Shop" optional surface>
              <n-input
                v-model:value="draft.vendor"
                maxlength="200"
                placeholder="Where you bought it"
              />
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
                @update:value="pickCurrency"
              />
            </FormField>
            <FormField v-if="shows('warranty_until')" label="Warranty until" optional surface>
              <n-date-picker
                v-model:formatted-value="draft.warranty_until"
                type="date"
                value-format="yyyy-MM-dd"
                clearable
                placeholder="Pick a date"
              />
            </FormField>
            <ClassFieldInput
              v-for="field in builtinFields.purchase"
              :key="field.id"
              v-model="fieldValues[field.id]"
              :field="field"
            />
          </div>
        </FormBlock>

        <FormBlock title="Notes & tags" fixed :removed="false" v-bind="section('notes')">
          <FormStack :gap="12">
            <FormField label="Notes" optional surface data-focus="notes">
              <n-input
                v-model:value="draft.notes"
                type="textarea"
                :autosize="{ minRows: 3, maxRows: 8 }"
                placeholder="Anything worth remembering"
              />
            </FormField>
            <FormField label="Tags" optional surface data-focus="tags">
              <n-select
                v-model:value="draft.tags"
                multiple
                filterable
                tag
                :options="tagOptions"
                placeholder="Type a tag and press Enter"
              />
            </FormField>
          </FormStack>
        </FormBlock>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <SoftButton :disabled="saving" @click="requestClose">Cancel</SoftButton>
        <ActionButton :loading="saving" @click="save">{{
          editing ? 'Save' : 'Add thing'
        }}</ActionButton>
      </ModalFooter>
    </template>
  </ModalCard>
</template>

<style scoped>
.t-form__name {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 11rem;
  gap: 12px;
}
.t-form__asset :deep(input) {
  font-family: 'JetBrains Mono', ui-monospace, monospace;
}
.t-form__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
/* Until the pointer moves, a field under it keeps its resting border (an
   error or warning keeps its own). Temporary: ui-kit #109. */
.t-form--resting
:deep(
  .n-input:not(.n-input--focus):not(.n-input--error-status):not(.n-input--warning-status):hover
    .n-input__state-border
),
.t-form--resting
  :deep(
    .n-base-selection:not(.n-base-selection--focus):not(.n-base-selection--active):not(
        .n-base-selection--error-status
      ):not(.n-base-selection--warning-status):hover
      .n-base-selection__state-border
  ) {
  border: var(--n-border);
}
/* The section a card's pencil opened the form at, outlined for a moment; it
   scrolls in with room for the outline above its heading. */
.t-form__section {
  scroll-margin-top: 12px;
  border-radius: 12px;
  outline: 2px solid transparent;
  outline-offset: 3px;
  transition: outline-color 0.6s ease;
}
.t-form__section--lit {
  outline-color: color-mix(in srgb, var(--color-brand) 45%, transparent);
  transition: none;
}
.t-form__slots {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-form__grid :deep(.n-date-picker),
.t-form__grid :deep(.n-input-number) {
  width: 100%;
}
@media (max-width: 480px) {
  .t-form__name,
  .t-form__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
