<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import {
  Button,
  Checkbox,
  Field,
  FormStack,
  IconPicker,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  NumberInput,
  SegmentedPicker,
  Select,
  TextInput,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import { SUGGESTED_CARD_ICONS } from '../../lib/cardIcon'
import type {
  DashboardCard,
  DashboardChartContent,
  DashboardChartPreview,
} from '../../api/contracts'
import { saveFailureMessage } from '../../lib/saveFailure'
import type { QueryProblem } from '../../lib/thingQuery'
import ThingQueryInput from '../ThingQueryInput.vue'
import { listQuery, PRICE, useCardSources } from './cardSources'
import DashboardChartCard from './DashboardChartCard.vue'
import { useSaveShortcut } from '../../lib/saveShortcut'

type By = 'bought' | 'added'
type Step = 'week' | 'month' | 'year'

// "+ Add card" → Chart (or a chart's pencil): a search (empty: every Thing),
// its Things counted or a field added up (the price, a line per currency, or
// a number field), per week, month or year by when they were bought or
// added, over the last N of them (at most 60), a title and whether a bar
// opens its search. "Start from" fills it in from a preset or a list. The
// chart below is what the server computes for it now, the latest edit winning.
const props = defineProps<{ card?: DashboardCard | null; dashboardId: string | null }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [card: DashboardCard]; switch: [kind: 'search' | 'group'] }>()

const MAX_STEPS = 60
const PRESETS: {
  key: string
  label: string
  aggregate: 'count' | 'sum'
  by: By
  step: Step
  title: string
}[] = [
  {
    key: 'preset:spend',
    label: 'Spend per month',
    aggregate: 'sum',
    by: 'bought',
    step: 'month',
    title: 'Spend per month',
  },
  {
    key: 'preset:added',
    label: 'Added per week',
    aggregate: 'count',
    by: 'added',
    step: 'week',
    title: 'Added per week',
  },
]

const { lists, vocabulary, fieldOptions, load } = useCardSources()
const loading = ref(false)
const failure = ref('')
const loadFailure = ref('')
const saving = ref(false)

const query = ref('')
const aggregate = ref<'count' | 'sum'>('count')
const field = ref<string>(PRICE)
const by = ref<By>('bought')
const step = ref<Step>('month')
const steps = ref<number | null>(12)
const title = ref('')
// Its own header icon; null, the bars.
const icon = ref<string | null>(null)
const clickThrough = ref(true)
const startFrom = ref<string | null>(null)

const preview = ref<DashboardChartPreview | null>(null)
const previewFailure = ref('')
const previewing = ref(false)

const editing = computed(() => Boolean(props.card))
// The chart as Save would send it, and as the dialog opened with it:
// unlike, closing asks before the edits go (a field only a sum uses is no
// edit of a count).
const draft = computed(() => JSON.stringify(body()))
const opened = ref('')
const dirty = computed(() => !loading.value && draft.value !== opened.value)
const startOptions = computed(() => [
  ...PRESETS.map((preset) => ({ value: preset.key, label: preset.label, group: 'Presets' })),
  ...lists.value.map((one) => ({ value: one.id, label: one.name, group: 'Lists' })),
])
const problem = computed<QueryProblem | null>(() => {
  const chart = preview.value?.chart
  if (chart?.error !== 'query' || !chart.message) return null
  return { message: chart.message, start: chart.start ?? 0, end: chart.end ?? 0 }
})

function body(): DashboardChartContent {
  return {
    query: query.value.trim(),
    aggregate: aggregate.value,
    field: aggregate.value === 'sum' ? field.value : null,
    by: by.value,
    step: step.value,
    steps: Math.min(MAX_STEPS, Math.max(1, Math.round(steps.value ?? 12))),
    title: title.value.trim() || null,
    icon: icon.value,
    click_through: clickThrough.value,
  }
}

watch(startFrom, (key) => {
  if (!key) return
  const preset = PRESETS.find((one) => one.key === key)
  const picked = lists.value.find((one) => one.id === key)
  if (preset) {
    aggregate.value = preset.aggregate
    field.value = PRICE
    by.value = preset.by
    step.value = preset.step
    title.value = preset.title
  } else if (picked) {
    query.value = listQuery(picked)
    title.value = picked.name
  }
  startFrom.value = null
})

async function open() {
  failure.value = ''
  preview.value = null
  loading.value = true
  const card = props.card
  query.value = card?.query ?? ''
  aggregate.value = card?.aggregate === 'sum' ? 'sum' : 'count'
  field.value = card?.field ?? PRICE
  by.value = card?.chart_by ?? 'bought'
  step.value = card?.chart_step ?? 'month'
  steps.value = card?.chart_steps ?? 12
  title.value = card?.title && card.title !== 'Things' ? card.title : ''
  icon.value = card?.icon ?? null
  clickThrough.value = card?.click_through ?? true
  opened.value = draft.value
  await readSources()
}

// Apart from what is typed: Try again keeps it.
async function readSources() {
  loadFailure.value = ''
  loading.value = true
  try {
    await load()
  } catch (error) {
    loadFailure.value = requestFailureMessage(error, 'The lists and classes could not be loaded')
  } finally {
    loading.value = false
  }
}

watch(show, (shown) => void (shown && open()), { immediate: true })

let controller: AbortController | null = null
let timer: ReturnType<typeof setTimeout> | undefined
async function refresh() {
  controller?.abort()
  const own = new AbortController()
  controller = own
  previewing.value = true
  try {
    const answer = await api.previewDashboardChart(body(), { signal: own.signal })
    if (controller !== own) return
    preview.value = answer
    previewFailure.value = ''
  } catch (error) {
    if (controller !== own || own.signal.aborted) return
    preview.value = null
    previewFailure.value = saveFailureMessage(error, 'The preview could not be computed')
  } finally {
    if (controller === own) previewing.value = false
  }
}
watch(
  () => [
    show.value,
    loading.value,
    query.value,
    aggregate.value,
    field.value,
    by.value,
    step.value,
    steps.value,
    title.value,
  ],
  () => {
    clearTimeout(timer)
    if (!show.value || loading.value) return
    timer = setTimeout(() => void refresh(), 300)
  },
)
onBeforeUnmount(() => {
  clearTimeout(timer)
  controller?.abort()
})

// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut({
  active: () => show.value && editing.value,
  ready: () => dirty.value,
  save: () => save(),
  within: () => saveButton.value,
})

async function save() {
  if (saving.value) return
  saving.value = true
  failure.value = ''
  try {
    let saved: DashboardCard
    if (props.card?.id) {
      saved = await api.saveDashboardChart(props.card.id, body())
    } else if (props.dashboardId) {
      saved = await api.createDashboardChart(props.dashboardId, { kind: 'chart', ...body() })
    } else {
      return
    }
    emit('saved', saved)
    show.value = false
  } catch (error) {
    failure.value = saveFailureMessage(error, 'The chart could not be saved')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="editing ? 'Edit chart' : 'Add card'"
    subtitle="A search's things over time"
    size="medium"
    :busy="saving"
    :dirty="dirty"
  >
    <Loading v-if="loading" label="Loading…" />
    <FormStack v-else class="t-chart-dialog">
      <SegmentedPicker
        v-if="!editing"
        :model-value="'chart'"
        :options="[
          { value: 'search', label: 'Search card' },
          { value: 'group', label: 'Group of tiles' },
          { value: 'chart', label: 'Chart' },
        ]"
        aria-label="Card"
        fit="equal"
        @update:model-value="
          (value: string) => (value === 'search' || value === 'group') && emit('switch', value)
        "
      />
      <Field label="Search" hint="Empty: every thing. As on the Things page.">
        <div class="t-chart-dialog__search">
          <ThingQueryInput
            v-model="query"
            :vocabulary="vocabulary"
            :problem="problem"
            placeholder="Every thing"
            aria-label="Search"
          />
          <Select
            v-model="startFrom"
            :options="startOptions"
            aria-label="Start from"
            placeholder="Start from…"
          />
        </div>
      </Field>
      <div class="t-chart-dialog__line">
        <Field label="Show">
          <SegmentedPicker
            v-model="aggregate"
            :options="[
              { value: 'count', label: 'Count' },
              { value: 'sum', label: 'Sum' },
            ]"
            aria-label="Show"
            fit="equal"
          />
        </Field>
        <Field v-if="aggregate === 'sum'" label="Of">
          <Select v-model="field" :options="fieldOptions" aria-label="Field" />
        </Field>
      </div>
      <div class="t-chart-dialog__line">
        <Field label="By when they were">
          <SegmentedPicker
            v-model="by"
            :options="[
              { value: 'bought', label: 'Bought' },
              { value: 'added', label: 'Added' },
            ]"
            aria-label="By when they were"
            fit="equal"
          />
        </Field>
        <Field label="Per">
          <SegmentedPicker
            v-model="step"
            :options="[
              { value: 'week', label: 'Week' },
              { value: 'month', label: 'Month' },
              { value: 'year', label: 'Year' },
            ]"
            aria-label="Per"
            fit="equal"
          />
        </Field>
      </div>
      <Field :label="`Last ${step}s`" :hint="`At most ${MAX_STEPS}; the current ${step} last.`">
        <NumberInput
          v-model="steps"
          :min="1"
          :max="MAX_STEPS"
          :step="1"
          :precision="0"
          :aria-label="`Last ${step}s`"
          stepper
          class="t-chart-dialog__n"
        />
      </Field>
      <div class="t-chart-dialog__title">
        <Field label="Icon">
          <IconPicker v-model="icon" default-icon="stats" :suggested="SUGGESTED_CARD_ICONS" />
        </Field>
        <Field label="Title">
          <TextInput
            v-model="title"
            :maxlength="80"
            aria-label="Title"
            placeholder="Things"
            autocomplete="off"
          />
        </Field>
      </div>
      <Checkbox v-model="clickThrough">A bar opens its search for its period</Checkbox>
      <section class="t-chart-dialog__preview" aria-label="Preview" aria-live="polite">
        <p class="t-chart-dialog__label">Preview</p>
        <DashboardChartCard
          v-if="preview"
          preview
          :title="preview.title"
          :icon="icon"
          :query="query"
          :by="by"
          :step="step"
          :chart="preview.chart"
          :field="aggregate === 'sum' ? field : null"
          :field-label="preview.field_label"
          :unit="preview.unit"
          :click-through="clickThrough"
          :class="{ 't-chart-dialog--stale': previewing }"
        />
        <InlineNotice v-else-if="previewFailure" tone="error">{{ previewFailure }}</InlineNotice>
        <Loading v-else label="Computing…" />
      </section>
    </FormStack>
    <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="readSources" />
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="saving" @click="requestClose">Cancel</Button>
        <Button
          ref="saveButton"
          v-bind="saveKeys"
          variant="primary"
          :loading="saving"
          :disabled="Boolean(problem)"
          @click="save"
        >
          {{ editing ? 'Save' : 'Add' }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-chart-dialog__search {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(120px, 180px);
  gap: 8px;
  align-items: start;
}
.t-chart-dialog__title {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 12px;
  align-items: end;
}
.t-chart-dialog__line {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  align-items: end;
}
@media (max-width: 560px) {
  .t-chart-dialog__search {
    grid-template-columns: minmax(0, 1fr);
  }
}
.t-chart-dialog__n {
  width: 140px;
}
.t-chart-dialog__preview {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px dashed var(--color-border);
  border-radius: 12px;
  background: var(--color-surface-inset);
}
.t-chart-dialog__label {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.t-chart-dialog--stale {
  opacity: 0.6;
  transition: opacity 120ms;
}
</style>
