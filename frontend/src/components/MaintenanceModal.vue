<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { InlineNotice } from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import {
  Button,
  ComboBox,
  DateInput,
  Field,
  FormGrid,
  FormStack,
  Modal,
  ModalFooter,
  SegmentedPicker,
  TextArea,
  TextInput,
} from '@inator/ui-kit/v2'
import { api } from '../api/client'
import type { MaintenanceEntry } from '../api/contracts'
import { currencyChoices as currencyChoicesFor } from '../lib/currency'
import {
  draftBody,
  draftChanged,
  draftErrors,
  maintenanceDraft,
  type MaintenanceDraft,
} from '../lib/maintenance'
import { useSettingsStore } from '../stores/settings'

// Adds a maintenance entry to a Thing, edits one (``entry``), or marks a
// planned one done (``markDone``: today's date, which stays editable).
const props = defineProps<{
  thingId: string
  entry?: MaintenanceEntry | null
  markDone?: boolean
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [] }>()

const settings = useSettingsStore()
const draft = ref<MaintenanceDraft>(maintenanceDraft(null, settings.defaultCurrency))
const start = ref<MaintenanceDraft>(draft.value)
const busy = ref(false)
const failure = ref('')
const tried = ref(false)

const stateOptions = [
  { label: 'Planned', value: 'planned' },
  { label: 'Done', value: 'done' },
]
const state = computed({
  get: () => (draft.value.done ? 'done' : 'planned'),
  set: (value: string) => {
    draft.value.done = value === 'done'
    if (draft.value.done && !draft.value.done_on) {
      draft.value.done_on = maintenanceDraft(null, '', true).done_on
    }
  },
})

watch(show, async (open) => {
  if (!open) return
  await settings.load()
  const fresh = maintenanceDraft(props.entry ?? null, settings.defaultCurrency, props.markDone)
  // Closing asks first only once something was typed: marking done's own
  // day is not a change of the user's.
  start.value = { ...fresh }
  draft.value = fresh
  failure.value = ''
  tried.value = false
})

const title = computed(() =>
  props.markDone ? 'Mark done' : props.entry ? 'Edit maintenance' : 'Add maintenance',
)
const errors = computed(() => draftErrors(draft.value))
const shownErrors = computed(() => (tried.value ? errors.value : { cost: errors.value.cost }))
const dirty = computed(() => draftChanged(draft.value, start.value))
const currencyChoices = computed(() => currencyChoicesFor(draft.value.currency))

// A currency cleared in the picker falls back to the workspace's.
function pickCurrency(value: string | string[] | null) {
  draft.value.currency = typeof value === 'string' ? value : settings.defaultCurrency
}

async function save() {
  tried.value = true
  if (Object.keys(errors.value).length) return
  busy.value = true
  failure.value = ''
  const body = draftBody(draft.value)
  try {
    if (props.entry) await api.updateMaintenance(props.thingId, props.entry.id, body)
    else await api.addMaintenance(props.thingId, body)
    show.value = false
    emit('saved')
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The entry could not be saved')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal v-model:show="show" :title="title" size="narrow" :busy="busy" :dirty="dirty">
    <FormStack>
      <Field label="What" :error="shownErrors.title">
        <TextInput
          v-model="draft.title"
          maxlength="200"
          placeholder="Oil change, new filter, descaling"
        />
      </Field>
      <Field label="State" group>
        <SegmentedPicker v-model="state" :options="stateOptions" fit="content" aria-label="State" />
      </Field>
      <Field v-if="draft.done" label="Done on">
        <DateInput v-model="draft.done_on" placeholder="Pick a date" />
      </Field>
      <Field v-else label="Due on" optional>
        <DateInput v-model="draft.scheduled_on" clearable placeholder="Pick a date" />
      </Field>
      <FormGrid>
        <Field label="Cost" optional :error="shownErrors.cost">
          <TextInput v-model="draft.cost" inputmode="decimal" placeholder="0.00" />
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
      <Field label="Notes" optional>
        <TextArea
          v-model="draft.notes"
          :min-rows="2"
          :max-rows="6"
          placeholder="Who did it, parts used, what to watch"
        />
      </Field>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :loading="busy" @click="save">{{
          markDone ? 'Mark done' : entry ? 'Save' : 'Add'
        }}</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>
