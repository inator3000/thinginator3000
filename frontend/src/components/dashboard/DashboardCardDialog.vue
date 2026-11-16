<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  Button,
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
import { classFieldColumns } from '../../lib/thingTable'
import DashboardListCard from './DashboardListCard.vue'

type Aggregate = DashboardCardInput['aggregate']

// "+ Add card" (or a list card's pencil): a list, what to do with its Things
// (count them, add up or average a field, show the top N by it), the field
// (the price or a number field of a class), N, and a title that is the
// list's name unless changed. The card below is what the server computes
// for it now; Add puts it at the end of the dashboard.
const props = defineProps<{ card?: DashboardCard | null }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [card: DashboardCard] }>()

const AGGREGATES: { value: Aggregate; label: string }[] = [
  { value: 'count', label: 'Count' },
  { value: 'sum', label: 'Sum' },
  { value: 'avg', label: 'Average' },
  { value: 'top', label: 'Top N' },
]
const PRICE = 'price'

const lists = ref<ThingList[]>([])
const fields = ref<{ value: string; label: string; unit: string | null }[]>([])
const loading = ref(false)
const failure = ref('')
const saving = ref(false)

const listId = ref<string | null>(null)
const aggregate = ref<Aggregate>('count')
const field = ref<string | null>(PRICE)
const topN = ref<number | null>(5)
const title = ref('')

const preview = ref<DashboardCardPreview | null>(null)
const previewFailure = ref('')
const previewing = ref(false)

const editing = computed(() => Boolean(props.card))
const chosenList = computed(() => lists.value.find((one) => one.id === listId.value) ?? null)
const listOptions = computed(() =>
  lists.value.map((one) => ({
    value: one.id,
    label: one.name,
    group: one.kind === 'static' ? 'Picked by hand' : 'Saved searches',
  })),
)
const fieldOptions = computed(() => [
  { value: PRICE, label: 'Price' },
  ...fields.value.map((one) => ({
    value: one.value,
    label: one.unit ? `${one.label} (${one.unit})` : one.label,
  })),
])
const needsField = computed(() => aggregate.value !== 'count')

function body(): DashboardCardInput | null {
  if (!listId.value) return null
  if (needsField.value && !field.value) return null
  const typed = title.value.trim()
  return {
    list_id: listId.value,
    aggregate: aggregate.value,
    field: needsField.value ? field.value : null,
    top_n: aggregate.value === 'top' ? Math.min(20, Math.max(1, topN.value ?? 5)) : null,
    // The list's own name is no title of the card's: a renamed list renames it.
    title: typed && typed !== chosenList.value?.name ? typed : null,
  }
}

async function open() {
  failure.value = ''
  preview.value = null
  loading.value = true
  const card = props.card
  listId.value = card?.list?.id ?? null
  aggregate.value = card?.aggregate ?? 'count'
  field.value = card?.field ?? PRICE
  topN.value = card?.top_n ?? 5
  title.value = card?.title ?? ''
  try {
    const [found, classes] = await Promise.all([api.lists(), api.classes()])
    lists.value = found.items
    fields.value = [...classFieldColumns(classes.items)]
      .filter(([, info]) => info.number)
      .map(([key, info]) => ({
        value: key,
        label: `${info.className} · ${info.label}`,
        unit: info.unit,
      }))
    if (!listId.value) listId.value = lists.value[0]?.id ?? null
    if (!card) title.value = chosenList.value?.name ?? ''
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The lists could not be loaded')
  } finally {
    loading.value = false
  }
}

watch(show, (shown) => void (shown && open()), { immediate: true })

// Picking another list takes its name unless a title of its own was typed.
watch(listId, (next, previous) => {
  if (editing.value) return
  const before = lists.value.find((one) => one.id === previous)?.name ?? ''
  if (!title.value.trim() || title.value.trim() === before) {
    title.value = lists.value.find((one) => one.id === next)?.name ?? ''
  }
})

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
    listId.value,
    aggregate.value,
    field.value,
    topN.value,
    title.value,
  ],
  () => {
    clearTimeout(timer)
    if (!show.value || loading.value) return
    timer = setTimeout(() => void refresh(), 250)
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
    const saved = props.card?.id
      ? await api.updateDashboardCard(props.card.id, {
          aggregate: request.aggregate,
          field: request.field,
          top_n: request.top_n,
          title: request.title,
        })
      : await api.createDashboardCard(request)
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
    subtitle="From one of the workspace's lists"
    size="medium"
    :busy="saving"
  >
    <Loading v-if="loading" label="Loading lists…" />
    <InlineNotice v-else-if="!lists.length && !failure" tone="info">
      No lists yet: save a search on the Things page, or pick things into a list, then add it here.
    </InlineNotice>
    <FormStack v-else class="t-card-dialog">
      <Field label="List">
        <Select
          v-model="listId"
          :options="listOptions"
          :disabled="editing"
          aria-label="List"
          placeholder="Pick a list"
        />
      </Field>
      <Field label="Show">
        <SegmentedPicker v-model="aggregate" :options="AGGREGATES" aria-label="Show" fit="equal" />
      </Field>
      <div class="t-card-dialog__line">
        <Field v-if="needsField" :label="aggregate === 'top' ? 'Ranked by' : 'Of'">
          <Select v-model="field" :options="fieldOptions" aria-label="Field" />
        </Field>
        <Field v-if="aggregate === 'top'" label="How many" class="t-card-dialog__n">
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
      <Field label="Title" hint="The list's name unless you change it.">
        <TextInput
          v-model="title"
          :maxlength="80"
          aria-label="Title"
          :placeholder="chosenList?.name ?? ''"
          autocomplete="off"
        />
      </Field>
      <section class="t-card-dialog__preview" aria-label="Preview" aria-live="polite">
        <p class="t-card-dialog__label">Preview</p>
        <DashboardListCard
          v-if="preview && listId"
          preview
          :title="preview.title"
          :list-id="listId"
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
        <Button variant="primary" :loading="saving" :disabled="!body()" @click="save">
          {{ editing ? 'Save' : 'Add' }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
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
  background: var(--color-surface-muted, transparent);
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
