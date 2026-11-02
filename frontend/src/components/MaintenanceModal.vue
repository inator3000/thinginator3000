<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NDatePicker, NInput } from 'naive-ui'
import {
  FormField,
  FormSelect,
  FormStack,
  InlineNotice,
  ModalCard,
  ModalFooter,
  SegmentedPicker,
  SoftButton,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { MaintenanceEntry } from '../api/contracts'
import { currencyOptions } from '../lib/currency'
import {
  draftBody,
  draftChanged,
  draftErrors,
  maintenanceDraft,
  type MaintenanceDraft,
} from '../lib/maintenance'
import { useSettingsStore } from '../stores/settings'
import ThingFormGrid from './ThingFormGrid.vue'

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
const currencyChoices = computed(() => currencyOptions(draft.value.currency))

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
  <ModalCard v-model:show="show" :title="title" size="narrow" :busy="busy" :dirty="dirty">
    <FormStack>
      <FormField label="What" :error="shownErrors.title" surface>
        <n-input
          v-model:value="draft.title"
          maxlength="200"
          placeholder="Oil change, new filter, descaling"
        />
      </FormField>
      <FormField label="State" group>
        <SegmentedPicker v-model="state" :options="stateOptions" fit="content" aria-label="State" />
      </FormField>
      <FormField v-if="draft.done" label="Done on" surface>
        <n-date-picker
          v-model:formatted-value="draft.done_on"
          type="date"
          value-format="yyyy-MM-dd"
          placeholder="Pick a date"
        />
      </FormField>
      <FormField v-else label="Due on" optional surface>
        <n-date-picker
          v-model:formatted-value="draft.scheduled_on"
          type="date"
          value-format="yyyy-MM-dd"
          clearable
          placeholder="Pick a date"
        />
      </FormField>
      <ThingFormGrid>
        <FormField label="Cost" optional :error="shownErrors.cost" surface>
          <n-input v-model:value="draft.cost" inputmode="decimal" placeholder="0.00" />
        </FormField>
        <FormField label="Currency" surface>
          <FormSelect
            :value="draft.currency"
            :options="currencyChoices"
            filterable
            aria-label="Currency"
            @update:value="(value) => (draft.currency = String(value ?? settings.defaultCurrency))"
          />
        </FormField>
      </ThingFormGrid>
      <FormField label="Notes" optional surface>
        <n-input
          v-model:value="draft.notes"
          type="textarea"
          :autosize="{ minRows: 2, maxRows: 6 }"
          placeholder="Who did it, parts used, what to watch"
        />
      </FormField>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <SoftButton :disabled="busy" @click="requestClose">Cancel</SoftButton>
        <SoftButton :loading="busy" @click="save">{{
          markDone ? 'Mark done' : entry ? 'Save' : 'Add'
        }}</SoftButton>
      </ModalFooter>
    </template>
  </ModalCard>
</template>

<style scoped>
:deep(.n-date-picker) {
  width: 100%;
}
</style>
