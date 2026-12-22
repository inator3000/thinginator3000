<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from 'vue'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import {
  Button,
  Checkbox,
  ComboBox,
  createLatestRequestGate,
  DateInput,
  Field,
  FormGrid,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  SegmentedPicker,
  TextInput,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { Purchase, PurchaseSaved, ThingDocument } from '../api/contracts'
import { currencyChoices as currencyChoicesFor } from '../lib/currency'
import {
  addBody,
  editPurchaseDraft,
  newPurchaseDraft,
  otherPriceText,
  patchBody,
  type PurchaseDraft,
  purchaseErrors,
} from '../lib/purchases'
import { useSaveShortcut } from '../lib/saveShortcut'
import { useSettingsStore } from '../stores/settings'

/**
 * One purchase of a Thing: a new one ("Buy more", from the Thing's latest
 * purchase: its vendor, link, price of one and currency) or one to edit.
 * A new one may add its quantity to the Thing's; an edit never changes the
 * Thing's quantity, the stock is set apart.
 */
const props = defineProps<{
  thingId: string
  thingQuantity: number
  /** The purchase to edit; none: a new one. */
  purchase?: Purchase | null
  /** A new one starts from it. */
  latest?: Purchase | null
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [saved: PurchaseSaved] }>()

const settings = useSettingsStore()
const draft = ref<PurchaseDraft>(newPurchaseDraft(null, settings.defaultCurrency))
const start = ref<PurchaseDraft>(draft.value)
const documents = ref<ThingDocument[]>([])
const busy = ref(false)
const failure = ref('')
const tried = ref(false)

const editing = computed(() => !!props.purchase)

const freshDraft = () =>
  props.purchase
    ? editPurchaseDraft(props.purchase, settings.defaultCurrency)
    : newPurchaseDraft(props.latest ?? null, settings.defaultCurrency)
const opening = createLatestRequestGate()
async function readCurrency(opened: { isCurrent: () => boolean }) {
  await settings.load()
  // The workspace's currency may come late: only it changes, and only while
  // the one the form opened with stands.
  if (!opened.isCurrent() || draft.value.currency !== start.value.currency) return
  const { currency } = freshDraft()
  start.value.currency = currency
  draft.value.currency = currency
}
async function readDocuments(opened: { isCurrent: () => boolean }) {
  documents.value = []
  const found = await api.documents(props.thingId).catch(() => null)
  if (found && opened.isCurrent()) documents.value = found.items
}
watch(
  show,
  (open) => {
    const opened = opening.start()
    if (!open) return
    const fresh = freshDraft()
    start.value = { ...fresh }
    draft.value = fresh
    failure.value = ''
    tried.value = false
    void readCurrency(opened)
    void readDocuments(opened)
  },
  { immediate: true },
)

const basisOptions = [
  { label: 'Each', value: 'unit' },
  { label: 'Total', value: 'total' },
]
const errors = computed(() => purchaseErrors(draft.value))
const shownErrors = computed(() =>
  tried.value ? errors.value : { price: errors.value.price, link: errors.value.link },
)
const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(start.value))
const currencyChoices = computed(() => currencyChoicesFor(draft.value.currency))
const other = computed(() => otherPriceText(draft.value))
const receiptOptions = computed(() => [
  { label: 'None', value: '' },
  ...documents.value.map((document) => ({ label: document.name, value: document.id })),
])
const stockText = computed(() => {
  const quantity = Number(draft.value.quantity.trim())
  if (!Number.isSafeInteger(quantity) || quantity < 1) return 'Add to the quantity'
  return `Add ${quantity} to the quantity (${props.thingQuantity} → ${props.thingQuantity + quantity})`
})

// A currency cleared in the picker falls back to the workspace's.
function pickCurrency(value: string | string[] | null) {
  draft.value.currency = typeof value === 'string' ? value : settings.defaultCurrency
}
function pickReceipt(value: string | string[] | null) {
  draft.value.receipt_file_id = typeof value === 'string' && value ? value : null
}

// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut({
  active: () => show.value && editing.value,
  ready: () => dirty.value,
  save: () => save(),
  within: () => saveButton.value,
})

async function save() {
  tried.value = true
  if (Object.keys(errors.value).length) return
  busy.value = true
  failure.value = ''
  try {
    const saved = props.purchase
      ? await api.updatePurchase(props.thingId, props.purchase.id, patchBody(draft.value))
      : await api.addPurchase(props.thingId, addBody(draft.value))
    show.value = false
    emit('saved', saved)
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The purchase could not be saved')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="editing ? 'Edit purchase' : 'Buy more'"
    size="narrow"
    :busy="busy"
    :dirty="dirty"
  >
    <FormStack>
      <FormGrid>
        <Field label="Bought" optional>
          <DateInput v-model="draft.purchased_at" clearable placeholder="Pick a date" />
        </Field>
        <Field label="Quantity" :error="shownErrors.quantity">
          <TextInput v-model="draft.quantity" inputmode="numeric" maxlength="7" />
        </Field>
      </FormGrid>
      <Field label="Vendor" optional>
        <TextInput v-model="draft.vendor" maxlength="200" placeholder="Shop or seller" />
      </Field>
      <Field label="Link" optional :error="shownErrors.link">
        <TextInput v-model="draft.link" inputmode="url" maxlength="2000" placeholder="https://" />
      </Field>
      <Field label="Price" optional group>
        <SegmentedPicker
          v-model="draft.basis"
          :options="basisOptions"
          fit="content"
          aria-label="Price of"
        />
      </Field>
      <FormGrid>
        <Field
          :label="draft.basis === 'unit' ? 'Price of one' : 'Price of all'"
          :error="shownErrors.price"
          :hint="other"
        >
          <TextInput v-model="draft.price" inputmode="decimal" placeholder="0.00" />
        </Field>
        <Field label="Currency">
          <ComboBox
            :model-value="draft.currency"
            :options="currencyChoices"
            filterable
            aria-label="Currency"
            @update:model-value="pickCurrency"
          />
        </Field>
      </FormGrid>
      <Field v-if="documents.length" label="Receipt" optional>
        <ComboBox
          :model-value="draft.receipt_file_id ?? ''"
          :options="receiptOptions"
          aria-label="Receipt"
          @update:model-value="pickReceipt"
        />
      </Field>
      <Checkbox v-if="!editing" v-model="draft.add_to_stock">{{ stockText }}</Checkbox>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button
          ref="saveButton"
          v-bind="saveKeys"
          variant="primary"
          :loading="busy"
          @click="save"
          >{{
            editing ? 'Save' : 'Add purchase'
          }}</Button
        >
      </ModalFooter>
    </template>
  </Modal>
</template>
