<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  Button,
  Checkbox,
  Field,
  FormStack,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
  NumberInput,
  SegmentedPicker,
  Select,
  TextInput,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type {
  DashboardCard,
  DashboardCardInput,
  DashboardCardPreview,
  ThingList,
} from '../../api/contracts'
import { saveFailureMessage } from '../../lib/saveFailure'
import { builtinSections, type QueryProblem, type QueryVocabulary } from '../../lib/thingQuery'
import { classFieldColumns } from '../../lib/thingTable'
import ThingQueryInput from '../ThingQueryInput.vue'
import DashboardQueryCard from './DashboardQueryCard.vue'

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
const emit = defineEmits<{ saved: [card: DashboardCard]; group: [] }>()

const AGGREGATES: { value: Aggregate; label: string }[] = [
  { value: 'count', label: 'Count' },
  { value: 'sum', label: 'Sum' },
  { value: 'avg', label: 'Average' },
  { value: 'top', label: 'Top N' },
  { value: 'rows', label: 'Rows' },
]
const PRICE = 'price'
const PRESETS: {
  key: string
  label: string
  query: string
  aggregate: Aggregate
  title: string
}[] = [
  {
    key: 'preset:changed',
    label: 'Recently changed',
    query: 'sort:changed:desc',
    aggregate: 'rows',
    title: 'Recently changed',
  },
]

const lists = ref<ThingList[]>([])
const fields = ref<{ value: string; label: string; unit: string | null }[]>([])
const vocabulary = ref<QueryVocabulary>({ classes: [], tags: [], places: [] })
const loading = ref(false)
const failure = ref('')
const saving = ref(false)

const query = ref('')
const aggregate = ref<Aggregate>('count')
const field = ref<string | null>(PRICE)
const topN = ref<number | null>(5)
const title = ref('')
const clickThrough = ref(true)
const startFrom = ref<string | null>(null)

const preview = ref<DashboardCardPreview | null>(null)
const previewFailure = ref('')
const previewing = ref(false)

const editing = computed(() => Boolean(props.card))
const startOptions = computed(() => [
  ...PRESETS.map((preset) => ({ value: preset.key, label: preset.label, group: 'Presets' })),
  ...lists.value.map((one) => ({ value: one.id, label: one.name, group: 'Lists' })),
])
const fieldOptions = computed(() => [
  { value: PRICE, label: 'Price' },
  ...fields.value.map((one) => ({
    value: one.value,
    label: one.unit ? `${one.label} (${one.unit})` : one.label,
  })),
])
const needsField = computed(() => aggregate.value !== 'count' && aggregate.value !== 'rows')
const needsN = computed(() => aggregate.value === 'top' || aggregate.value === 'rows')
// The preview's word on a search that does not read, under the part it is about.
const problem = computed<QueryProblem | null>(() => {
  const result = preview.value?.result
  if (result?.error !== 'query' || !result.message) return null
  return { message: result.message, start: result.start ?? 0, end: result.end ?? 0 }
})

function body(): DashboardCardInput | null {
  if (needsField.value && !field.value) return null
  return {
    kind: 'query',
    query: query.value.trim(),
    aggregate: aggregate.value,
    field: needsField.value ? field.value : null,
    top_n: needsN.value ? Math.min(20, Math.max(1, topN.value ?? 5)) : null,
    title: title.value.trim() || null,
    click_through: clickThrough.value,
    // Rows and a top read as a list: the wide column; a figure, the narrow one.
    column: needsN.value ? 'wide' : 'narrow',
  }
}

/** A dynamic list without filters beside its search is its search; any other is named. */
function listQuery(one: ThingList): string {
  if (one.kind === 'dynamic' && !one.status && !one.place_id && !one.tag) return one.q
  return `list:"${one.name.replaceAll('\\', '\\\\').replaceAll('"', '\\"')}"`
}

watch(startFrom, (key) => {
  if (!key) return
  const preset = PRESETS.find((one) => one.key === key)
  const picked = lists.value.find((one) => one.id === key)
  if (preset) {
    query.value = preset.query
    aggregate.value = preset.aggregate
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
  aggregate.value = card?.aggregate ?? 'count'
  field.value = card?.field ?? PRICE
  topN.value = card?.top_n ?? 5
  title.value = card?.title && card.title !== 'Things' ? card.title : ''
  clickThrough.value = card?.click_through ?? true
  try {
    const [found, classes, tags, tree, builtins] = await Promise.all([
      api.lists(),
      api.classes(),
      api.tags(),
      api.placeTree(),
      api.builtinClasses().catch(() => null),
    ])
    lists.value = found.items
    fields.value = [...classFieldColumns(classes.items)]
      .filter(([, info]) => info.number)
      .map(([key, info]) => ({
        value: key,
        label: `${info.className} · ${info.label}`,
        unit: info.unit,
      }))
    vocabulary.value = {
      classes: classes.items.map((item) => ({ name: item.name, fields: item.fields })),
      tags: tags.map((item) => item.name),
      places: [...new Set(tree.items.map((item) => item.name))],
      lists: found.items.map((item) => item.name),
      sections: builtins ? builtinSections(builtins.items) : {},
    }
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The lists and classes could not be loaded')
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
    const answer = await api.previewDashboardCard(request, { signal: own.signal })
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
    subtitle="The Things a search finds"
    size="medium"
    :busy="saving"
  >
    <Loading v-if="loading" label="Loading…" />
    <FormStack v-else class="t-card-dialog">
      <SegmentedPicker
        v-if="!editing"
        :model-value="'search'"
        :options="[
          { value: 'search', label: 'Search card' },
          { value: 'group', label: 'Group of tiles' },
        ]"
        aria-label="Card"
        fit="equal"
        @update:model-value="(value: string) => value === 'group' && emit('group')"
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
        <SegmentedPicker v-model="aggregate" :options="AGGREGATES" aria-label="Show" fit="equal" />
      </Field>
      <div v-if="needsField || needsN" class="t-card-dialog__line">
        <Field v-if="needsField" :label="aggregate === 'top' ? 'Ranked by' : 'Of'">
          <Select v-model="field" :options="fieldOptions" aria-label="Field" />
        </Field>
        <Field v-if="needsN" label="How many" class="t-card-dialog__n">
          <NumberInput
            v-model="topN"
            :min="1"
            :max="20"
            :step="1"
            :precision="0"
            aria-label="How many"
            stepper
          />
        </Field>
      </div>
      <Field label="Title">
        <TextInput
          v-model="title"
          :maxlength="80"
          aria-label="Title"
          placeholder="Things"
          autocomplete="off"
        />
      </Field>
      <Checkbox v-model="clickThrough">Opens its search on the Things page</Checkbox>
      <section class="t-card-dialog__preview" aria-label="Preview" aria-live="polite">
        <p class="t-card-dialog__label">Preview</p>
        <DashboardQueryCard
          v-if="preview"
          preview
          :title="preview.title"
          :query="query"
          :aggregate="aggregate"
          :field="needsField ? field : null"
          :field-label="preview.field_label"
          :unit="preview.unit"
          :result="preview.result"
          :class="{ 't-card-dialog--stale': previewing }"
        />
        <InlineNotice v-else-if="previewFailure" tone="error">{{ previewFailure }}</InlineNotice>
        <Loading v-else label="Computing…" />
      </section>
    </FormStack>
    <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="saving" @click="requestClose">Cancel</Button>
        <Button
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
