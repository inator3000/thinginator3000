<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import { NInput, NSelect } from 'naive-ui'
import {
  ActionButton,
  FormField,
  FormStack,
  InlineNotice,
  ModalCard,
  ModalFooter,
  SegmentedPicker,
  SoftButton,
  ToggleField,
} from '@inator/ui-kit'
import type { Thing, ThingRef, ThingStatus } from '../api/contracts'
import { useFormFocus } from '../lib/formFocus'
import { STATUS_LABELS, STATUS_NOTE_MAX, statusNotePlaceholder } from '../lib/things'
import type { ThingDraft, ThingFormFocus } from '../lib/thingForm'
import { useThingFormState } from '../lib/thingFormState'
import PlaceField from './PlaceField.vue'
import ThingFormClassBlock from './ThingFormClassBlock.vue'
import ThingFormDetails from './ThingFormDetails.vue'
import ThingFormNotes from './ThingFormNotes.vue'
import ThingFormPurchase from './ThingFormPurchase.vue'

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
const emit = defineEmits<{
  saved: [thing: Thing]
  /** A class block's slots button: the page opens the slots dialog for that class. */
  limits: [classId: string]
}>()

const {
  draft,
  currencyChoices,
  parentId,
  saving,
  failure,
  tagOptions,
  parentPath,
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
// An edit that changes the status may say why; a new Thing's status is no change.
const statusChanged = computed(() => !!props.thing && draft.value.status !== props.thing.status)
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
            <FormField label="Name" :error="errors.name" surface data-focus="name">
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
            <PlaceField v-model="parentId" v-model:path="parentPath" />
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
          <FormField v-if="statusChanged" label="Why?" optional surface>
            <n-input
              v-model:value="draft.status_note"
              :placeholder="statusNotePlaceholder(draft.status)"
              :maxlength="STATUS_NOTE_MAX"
              aria-label="Why the status changes"
            />
          </FormField>
          <ToggleField
            v-model="draft.is_place"
            label="It is a place"
            description="A room, shelf or box: it shows under Places."
          />
        </FormStack>

        <ThingFormDetails
          v-if="detailsShown"
          :draft="draft"
          :values="fieldValues"
          :fields="builtinFields.details"
          :shows="shows"
          :quantity-error="errors.quantity"
          :removed="removed.details"
          :lit="flashing === 'details'"
          @remove="removed.details = true"
          @undo="removed.details = false"
        />

        <template v-for="block in formClasses" :key="block.id">
          <ThingFormClassBlock
            v-if="kept(block) || block.applied"
            :block="block"
            :values="fieldValues"
            :kept="kept(block)"
            :cleared="classCleared(block)"
            :lit="flashing === `class:${block.id}`"
            @remove="removeClassBlock(block.id)"
            @undo="undoClassBlock(block.id)"
            @limits="emit('limits', block.id)"
          />
        </template>

        <ThingFormPurchase
          v-if="purchaseShown"
          :draft="draft"
          :values="fieldValues"
          :fields="builtinFields.purchase"
          :shows="shows"
          :errors="errors"
          :currency-choices="currencyChoices"
          :removed="removed.purchase"
          :lit="flashing === 'purchase'"
          @remove="removed.purchase = true"
          @undo="removed.purchase = false"
          @currency="pickCurrency"
        />

        <ThingFormNotes :draft="draft" :tag-options="tagOptions" :lit="flashing === 'notes'" />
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
@media (max-width: 480px) {
  .t-form__name {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
