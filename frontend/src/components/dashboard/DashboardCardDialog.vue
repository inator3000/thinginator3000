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
  todayKey,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import type { DashboardCard, DashboardCardInput, DashboardCardPreview } from '../../api/contracts'
import {
  aggregateColumn,
  BUILT_IN_CARDS,
  type CardPreset,
  defaultTopN,
  TOP_MAX,
} from '../../lib/dashboard'
import { defaultCardIcon, SUGGESTED_CARD_ICONS } from '../../lib/cardIcon'
import { saveFailureMessage } from '../../lib/saveFailure'
import type { QueryProblem } from '../../lib/thingQuery'
import ThingQueryInput from '../ThingQueryInput.vue'
import { listQuery, PRICE, useCardSources } from './cardSources'
import DashboardQueryCard from './DashboardQueryCard.vue'
import { useSaveShortcut } from '../../lib/saveShortcut'

type Aggregate = DashboardCardInput['aggregate']

// "+ Add card" (or a card's pencil): a search (empty: every Thing), what to
// do with its Things (count them, add up or average a field, show the top N
// by it, or the first N in the search's own sort), the field (the price or
// a number field of a class), N, a title and whether the card opens its
// search. "Start from" fills the search in from a preset or a list. The card
// below is what the server computes for it now, the latest edit winning;
// Add puts it at the end of the dashboard.
const props = defineProps<{ card?: DashboardCard | null; dashboardId: string | null }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [card: DashboardCard]; switch: [kind: 'group' | 'chart'] }>()

// What the card does with its Things: a figure, a list of them, or one of
// the built-in cards' formats (photo tiles, places with what is in them,
// warranty ends, maintenance due, what their classes miss, their classes).
const AGGREGATES: { value: Aggregate; label: string; group: string }[] = [
  { value: 'count', label: 'Count', group: 'Figures' },
  { value: 'sum', label: 'Sum', group: 'Figures' },
  { value: 'avg', label: 'Average', group: 'Figures' },
  { value: 'top', label: 'Top N', group: 'Lists' },
  { value: 'rows', label: 'Rows', group: 'Lists' },
  { value: 'tiles', label: 'Photo tiles', group: 'Formats' },
  { value: 'places', label: 'Places', group: 'Formats' },
  { value: 'warranty', label: 'Warranty ends', group: 'Formats' },
  { value: 'due', label: 'Maintenance due', group: 'Formats' },
  { value: 'missing', label: 'Missing fields', group: 'Formats' },
  { value: 'classes', label: 'Classes', group: 'Formats' },
]
// Recently changed, then the built-in cards, each the card a new Home has
// (a sum of prices adds price times quantity, one line per currency). A
// preset sets the whole card: its field is the price and its N its format's
// unless it says, its icon its own or its kind's, and it opens its search,
// as the built-in does.
const PRESETS: readonly CardPreset[] = [
  {
    key: 'preset:changed',
    title: 'Recently changed',
    query: 'sort:changed:desc',
    aggregate: 'rows',
  },
  ...BUILT_IN_CARDS,
]

const { lists, vocabulary, fieldOptions, load } = useCardSources()
const loading = ref(false)
const failure = ref('')
const loadFailure = ref('')
const saving = ref(false)

const query = ref('')
const aggregate = ref<Aggregate>('count')
const field = ref<string | null>(PRICE)
const topN = ref<number | null>(defaultTopN('count'))
const title = ref('')
// Its own header icon: a name of the kit's icons or one emoji; null, the one its kind draws.
const icon = ref<string | null>(null)
const clickThrough = ref(true)
const startFrom = ref<string | null>(null)

const preview = ref<DashboardCardPreview | null>(null)
const previewFailure = ref('')
const previewing = ref(false)

const editing = computed(() => Boolean(props.card))
const startOptions = computed(() => [
  ...PRESETS.map((preset) => ({ value: preset.key, label: preset.title, group: 'Presets' })),
  ...lists.value.map((one) => ({ value: one.id, label: one.name, group: 'Lists' })),
])
const needsField = computed(() => ['sum', 'avg', 'top'].includes(aggregate.value))
const needsN = computed(() => !['count', 'sum', 'avg'].includes(aggregate.value))
// The card as Save would send it, and as the dialog opened with it: unlike,
// closing asks before the edits go. A field or an N the shown format does
// not use is no edit (Count → Sum → Count is the card it was).
const draft = computed(() =>
  JSON.stringify([
    query.value.trim(),
    aggregate.value,
    needsField.value ? field.value : null,
    needsN.value ? topN.value : null,
    title.value.trim(),
    icon.value,
    clickThrough.value,
  ]),
)
const opened = ref('')
const dirty = computed(() => !loading.value && draft.value !== opened.value)
// Show picked on a new card: N follows the format's own while it is the last
// one's, as the user left it once they changed it. A card edited keeps its N.
const showAs = computed({
  get: () => aggregate.value,
  set: (next: Aggregate) => {
    if (!editing.value && topN.value === defaultTopN(aggregate.value))
      topN.value = defaultTopN(next)
    aggregate.value = next
  },
})
// More than a card shows is said, not cut to the most.
const tooMany = computed(() =>
  needsN.value && (topN.value ?? 0) > TOP_MAX ? `A card shows ${TOP_MAX} at most` : '',
)
// The preview's word on a search that does not read, under the part it is about.
const problem = computed<QueryProblem | null>(() => {
  const result = preview.value?.result
  if (result?.error !== 'query' || !result.message) return null
  return { message: result.message, start: result.start ?? 0, end: result.end ?? 0 }
})

function body(): DashboardCardInput | null {
  if ((needsField.value && !field.value) || tooMany.value) return null
  return {
    kind: 'query',
    query: query.value.trim(),
    aggregate: aggregate.value,
    field: needsField.value ? field.value : null,
    top_n: needsN.value ? Math.max(1, topN.value ?? defaultTopN(aggregate.value)) : null,
    title: title.value.trim() || null,
    icon: icon.value,
    click_through: clickThrough.value,
    // Rows, a top, tiles and places read as a list: the wide column; a
    // figure or a short list, the narrow one.
    column: aggregateColumn(aggregate.value),
  }
}

watch(startFrom, (key) => {
  if (!key) return
  const preset = PRESETS.find((one) => one.key === key)
  const picked = lists.value.find((one) => one.id === key)
  if (preset) {
    query.value = preset.query
    aggregate.value = preset.aggregate
    title.value = preset.title
    field.value = preset.field ?? PRICE
    topN.value = preset.topN ?? defaultTopN(preset.aggregate)
    icon.value = preset.icon ?? null
    clickThrough.value = true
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
  aggregate.value = card?.aggregate ?? 'count'
  field.value = card?.field ?? PRICE
  topN.value = card?.top_n ?? defaultTopN(card?.aggregate ?? 'count')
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
  const request = body()
  controller?.abort()
  if (!request) {
    preview.value = null
    return
  }
  const own = new AbortController()
  controller = own
  previewing.value = true
  try {
    const answer = await api.previewDashboardCard(request, {
      signal: own.signal,
      query: { today: todayKey() },
    })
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
    topN.value,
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
  const request = body()
  if (!request || saving.value) return
  saving.value = true
  failure.value = ''
  try {
    let saved: DashboardCard
    if (props.card?.id) {
      saved = await api.updateDashboardCard(props.card.id, {
        query: request.query,
        aggregate: request.aggregate,
        field: request.field,
        top_n: request.top_n,
        title: request.title,
        icon: request.icon,
        click_through: request.click_through,
      })
    } else if (props.dashboardId) {
      saved = await api.createDashboardCard(props.dashboardId, request)
    } else {
      return
    }
    emit('saved', saved)
    show.value = false
  } catch (error) {
    failure.value = saveFailureMessage(error, 'The card could not be saved')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="editing ? 'Edit card' : 'Add card'"
    subtitle="The things a search finds"
    size="medium"
    :busy="saving"
    :dirty="dirty"
  >
    <Loading v-if="loading" label="Loading…" />
    <FormStack v-else class="t-card-dialog">
      <SegmentedPicker
        v-if="!editing"
        :model-value="'search'"
        :options="[
          { value: 'search', label: 'Search card' },
          { value: 'group', label: 'Group of tiles' },
          { value: 'chart', label: 'Chart' },
        ]"
        aria-label="Card"
        fit="equal"
        @update:model-value="
          (value: string) => (value === 'group' || value === 'chart') && emit('switch', value)
        "
      />
      <Field label="Search" hint="Empty: every thing. As on the Things page.">
        <div class="t-card-dialog__search">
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
      <Field label="Show">
        <Select v-model="showAs" :options="AGGREGATES" aria-label="Show" />
      </Field>
      <div v-if="needsField || needsN" class="t-card-dialog__line">
        <Field v-if="needsField" :label="aggregate === 'top' ? 'Ranked by' : 'Of'">
          <Select v-model="field" :options="fieldOptions" aria-label="Field" />
        </Field>
        <Field v-if="needsN" label="How many" class="t-card-dialog__n" :error="tooMany">
          <NumberInput
            v-model="topN"
            :min="1"
            :step="1"
            :precision="0"
            aria-label="How many"
            stepper
          />
        </Field>
      </div>
      <div class="t-card-dialog__line t-card-dialog__line--title">
        <Field label="Icon">
          <IconPicker
            v-model="icon"
            :default-icon="defaultCardIcon('query', aggregate)"
            :suggested="SUGGESTED_CARD_ICONS"
          />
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
      <Checkbox v-model="clickThrough">Opens its search on the Things page</Checkbox>
      <section class="t-card-dialog__preview" aria-label="Preview" aria-live="polite">
        <p class="t-card-dialog__label">Preview</p>
        <DashboardQueryCard
          v-if="preview"
          preview
          :title="preview.title"
          :icon="icon"
          :query="query"
          :aggregate="aggregate"
          :field="needsField ? field : null"
          :field-label="preview.field_label"
          :unit="preview.unit"
          :result="preview.result"
          :click-through="clickThrough"
          :class="{ 't-card-dialog--stale': previewing }"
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
          :disabled="!body() || Boolean(problem)"
          @click="save"
        >
          {{ editing ? 'Save' : 'Add' }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-card-dialog__search {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(120px, 180px);
  gap: 8px;
  align-items: start;
}
@media (max-width: 560px) {
  .t-card-dialog__search {
    grid-template-columns: minmax(0, 1fr);
  }
}
.t-card-dialog__line {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 12px;
  align-items: end;
}
.t-card-dialog__line--title {
  grid-template-columns: auto minmax(0, 1fr);
}
.t-card-dialog__line > :only-child {
  grid-column: 1 / -1;
}
.t-card-dialog__n {
  width: 140px;
}
.t-card-dialog__preview {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px dashed var(--color-border);
  border-radius: 12px;
  background: var(--color-surface-inset);
}
.t-card-dialog__label {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.t-card-dialog--stale {
  opacity: 0.6;
  transition: opacity 120ms;
}
</style>
