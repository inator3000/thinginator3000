<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from 'vue'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import {
  Button,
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
  TextArea,
  TextInput,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { MaintenanceEntry, MaintenanceSeries } from '../api/contracts'
import { currencyChoices as currencyChoicesFor } from '../lib/currency'
import {
  doneBody,
  draftBody,
  draftChanged,
  draftErrors,
  type MaintenanceDraft,
  maintenanceDraft,
  nextPreview,
  REPEAT_OFF,
  seriesBody,
  seriesDraft,
} from '../lib/maintenance'
import type { RepeatUnit } from '../lib/recurrence'
import { useSettingsStore } from '../stores/settings'
import { useSaveShortcut } from '../lib/saveShortcut'

/**
 * One maintenance form, six jobs:
 * - `add`: a new entry, planned or done, that may repeat;
 * - `log`: History's "+ Log", something that happened ("Broke", "Repaired"):
 *   a done entry on a day (today unless another is picked), no plan;
 * - `edit`: this entry only (a series' rule changes through `repeat`);
 * - `done`: Mark done on a day, with what it cost; a series' next one shows;
 * - `postpone`: only this entry's day moves, or a series with no open entry
 *   gets its next one on that day;
 * - `repeat`: Edit repeat, the series' rule and what its next entries copy.
 */
export type MaintenanceMode = 'add' | 'log' | 'edit' | 'done' | 'postpone' | 'repeat'

const props = defineProps<{
  thingId: string
  entry?: MaintenanceEntry | null
  series?: MaintenanceSeries | null
  mode?: MaintenanceMode
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [] }>()

const settings = useSettingsStore()
const draft = ref<MaintenanceDraft>(maintenanceDraft(null, settings.defaultCurrency))
const start = ref<MaintenanceDraft>(draft.value)
const busy = ref(false)
const failure = ref('')
const tried = ref(false)

const mode = computed<MaintenanceMode>(() => props.mode ?? (props.entry ? 'edit' : 'add'))
// A new entry can repeat, and Edit repeat is nothing else; an entry's own
// edit changes that entry only.
const repeatShown = computed(() => mode.value === 'add' || mode.value === 'repeat')
const stateShown = computed(() => mode.value === 'add' || mode.value === 'edit')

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

const UNITS: { label: string; value: RepeatUnit | 'off' }[] = [
  { label: 'Off', value: 'off' },
  { label: 'Days', value: 'day' },
  { label: 'Weeks', value: 'week' },
  { label: 'Months', value: 'month' },
  { label: 'Years', value: 'year' },
]
const unitOptions = computed(() =>
  mode.value === 'repeat' ? UNITS.filter((unit) => unit.value !== 'off') : UNITS,
)
const repeatUnit = computed(() => (draft.value.repeat.on ? draft.value.repeat.unit : 'off'))
function pickUnit(value: string | string[] | null) {
  if (value === 'off' || typeof value !== 'string') {
    draft.value.repeat = { ...draft.value.repeat, on: false }
    return
  }
  draft.value.repeat = { ...draft.value.repeat, on: true, unit: value as RepeatUnit }
}
const anchorOptions = [
  { label: 'When it was done', value: 'done' },
  { label: 'The planned day', value: 'calendar' },
]

function freshDraft(): MaintenanceDraft {
  const currency = settings.defaultCurrency
  const fresh =
    mode.value === 'repeat' && props.series
      ? seriesDraft(props.series, currency)
      : maintenanceDraft(
          props.entry ?? null,
          currency,
          mode.value === 'done' || mode.value === 'log',
        )
  if (mode.value === 'postpone' && !props.entry) fresh.scheduled_on = null
  return fresh
}
const opening = createLatestRequestGate()
watch(show, async (open) => {
  const opened = opening.start()
  if (!open) return
  const fresh = freshDraft()
  // Closing asks first only once something was typed: marking done's own
  // day is not a change of the user's.
  start.value = { ...fresh, repeat: { ...fresh.repeat } }
  draft.value = fresh
  failure.value = ''
  tried.value = false
  await settings.load()
  // The workspace's currency may come late: only it changes, and only while
  // the one the form opened with stands.
  if (!opened.isCurrent() || draft.value.currency !== start.value.currency) return
  const { currency } = freshDraft()
  start.value.currency = currency
  draft.value.currency = currency
})

const title = computed(
  () =>
    ({
      add: 'Add maintenance',
      log: 'Log',
      edit: 'Edit maintenance',
      done: 'Mark done',
      postpone: props.entry ? 'Postpone' : 'Plan the next one',
      repeat: 'Edit repeat',
    })[mode.value],
)
const saveLabel = computed(
  () =>
    ({ add: 'Add', log: 'Log', edit: 'Save', done: 'Mark done', postpone: 'Save', repeat: 'Save' })[
      mode.value
    ],
)
const errors = computed(() => {
  if (mode.value === 'postpone') {
    return draft.value.scheduled_on ? {} : { day: 'Pick a date' }
  }
  const found: Record<string, string | undefined> = draftErrors(draft.value)
  if (mode.value === 'done') delete found.title
  // A series counts its calendar from its own first day: Edit repeat has no day to pick.
  if (mode.value === 'repeat') delete found.repeat
  return Object.fromEntries(Object.entries(found).filter(([, text]) => text))
})
const shownErrors = computed<Record<string, string | undefined>>(() =>
  tried.value ? errors.value : { cost: errors.value.cost, every: errors.value.every },
)
const dirty = computed(() => draftChanged(draft.value, start.value))
const currencyChoices = computed(() => currencyChoicesFor(draft.value.currency))
const preview = computed(() =>
  mode.value === 'done' && props.entry
    ? nextPreview(props.entry, props.series, draft.value.done_on)
    : '',
)

// A currency cleared in the picker falls back to the workspace's.
function pickCurrency(value: string | string[] | null) {
  draft.value.currency = typeof value === 'string' ? value : settings.defaultCurrency
}

async function send() {
  const { thingId, entry, series } = props
  switch (mode.value) {
    case 'add':
      return api.addMaintenance(thingId, draftBody(draft.value))
    case 'log':
      return api.addMaintenance(
        thingId,
        draftBody({ ...draft.value, done: true, repeat: REPEAT_OFF }),
      )
    case 'edit': {
      // An entry's own edit never makes it repeat.
      const { repeat: _repeat, ...body } = draftBody({ ...draft.value, repeat: REPEAT_OFF })
      return api.updateMaintenance(thingId, entry?.id ?? '', body)
    }
    case 'done':
      return api.markMaintenanceDone(thingId, entry?.id ?? '', doneBody(draft.value))
    case 'postpone':
      if (entry) {
        return api.updateMaintenance(thingId, entry.id, { scheduled_on: draft.value.scheduled_on })
      }
      return api.updateMaintenanceSeries(thingId, series?.id ?? '', {
        next_on: draft.value.scheduled_on,
      })
    case 'repeat':
      return api.updateMaintenanceSeries(thingId, series?.id ?? '', seriesBody(draft.value))
  }
}

// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut({
  active: () => show.value && ['edit', 'postpone', 'repeat'].includes(mode.value),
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
    await send()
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
    <FormStack v-if="mode === 'postpone'">
      <Field :label="entry ? 'Due on' : 'Next one on'" :error="shownErrors.day">
        <DateInput v-model="draft.scheduled_on" placeholder="Pick a date" />
      </Field>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <FormStack v-else>
      <Field v-if="mode !== 'done'" label="What" :error="shownErrors.title">
        <TextInput
          v-model="draft.title"
          maxlength="200"
          :placeholder="
            mode === 'log' ? 'Broke, repaired, cleaned' : 'Oil change, new filter, descaling'
          "
        />
      </Field>
      <Field v-if="stateShown" label="State" group>
        <SegmentedPicker v-model="state" :options="stateOptions" fit="content" aria-label="State" />
      </Field>
      <template v-if="mode !== 'repeat'">
        <Field v-if="draft.done" label="Done on">
          <DateInput v-model="draft.done_on" placeholder="Pick a date" />
        </Field>
        <Field v-else label="Due on" optional>
          <DateInput v-model="draft.scheduled_on" clearable placeholder="Pick a date" />
        </Field>
      </template>
      <!-- The same in Planned and in Done: switching the state moves nothing below it. -->
      <template v-if="repeatShown">
        <FormGrid>
          <Field label="Repeat" :error="shownErrors.repeat">
            <ComboBox
              :model-value="repeatUnit"
              :options="unitOptions"
              aria-label="Repeat"
              @update:model-value="pickUnit"
            />
          </Field>
          <Field label="Every" :error="shownErrors.every">
            <TextInput
              v-model="draft.repeat.every"
              inputmode="numeric"
              maxlength="3"
              aria-label="Every"
              :disabled="!draft.repeat.on"
            />
          </Field>
        </FormGrid>
        <Field v-if="draft.repeat.on" label="Count from" group>
          <SegmentedPicker
            v-model="draft.repeat.anchor"
            :options="anchorOptions"
            fit="content"
            aria-label="Count from"
          />
        </Field>
      </template>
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
      <p v-if="preview" class="t-meta" data-test="next-preview">{{ preview }}</p>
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
            saveLabel
          }}</Button
        >
      </ModalFooter>
    </template>
  </Modal>
</template>
