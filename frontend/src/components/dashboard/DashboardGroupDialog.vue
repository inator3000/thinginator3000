<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import {
  Button,
  Checkbox,
  Field,
  FormStack,
  Icon,
  IconPicker,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  SegmentedPicker,
  Select,
  TextInput,
} from '@inator3000/ui-kit/v2'
import { isApiError, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import { SUGGESTED_CARD_ICONS } from '../../lib/cardIcon'
import type {
  DashboardCard,
  DashboardGroupInput,
  DashboardGroupPreview,
  DashboardTile,
  DashboardTileInput,
} from '../../api/contracts'
import { saveFailureMessage } from '../../lib/saveFailure'
import { queryProblem, type QueryProblem } from '../../lib/thingQuery'
import ThingQueryInput from '../ThingQueryInput.vue'
import { PRICE, useCardSources } from './cardSources'
import DashboardGroupCard from './DashboardGroupCard.vue'
import { useSaveShortcut } from '../../lib/saveShortcut'

type Metric = NonNullable<DashboardTileInput['aggregate']>

// "+ Add card" → Group, or a group's pencil (Counts is one): its tiles, each
// a label, a search (empty: every Thing), what to show of its Things (count
// them, add up or average the price or a number field), the brand colour,
// and a note under the figure where {n} is the count of a second search
// ("+{n} this week"). Up to eight tiles, moved up and down; the group below
// is what the server computes for them now, the latest edit winning. Saving
// sends the title, the click-through and every tile at once.
const props = defineProps<{ card?: DashboardCard | null; dashboardId: string | null }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [card: DashboardCard]; switch: [kind: 'search' | 'chart'] }>()

const MAX_TILES = 8
const NOTE_COUNT = '{n}'
const METRICS: { value: Metric; label: string }[] = [
  { value: 'count', label: 'Count' },
  { value: 'sum', label: 'Sum' },
  { value: 'avg', label: 'Average' },
]

interface TileDraft {
  key: number
  label: string
  query: string
  aggregate: Metric
  field: string
  brand: boolean
  note: string
  noteQuery: string
}

let nextKey = 0
function draftOf(tile?: DashboardTile): TileDraft {
  return {
    key: nextKey++,
    label: tile?.label ?? '',
    query: tile?.query ?? '',
    aggregate: tile?.aggregate ?? 'count',
    field: tile?.field ?? PRICE,
    brand: tile?.tone === 'brand',
    note: tile?.note ?? '',
    noteQuery: tile?.note_query ?? '',
  }
}

const title = ref('')
// Its own icon, beside its heading; null, none.
const icon = ref<string | null>(null)
const clickThrough = ref(true)
const tiles = ref<TileDraft[]>([])
const { vocabulary, fieldOptions, load } = useCardSources()
const loading = ref(false)
const failure = ref('')
const loadFailure = ref('')
const saving = ref(false)
// The server's word on a search when it refused to save: on that tile's box.
const refused = ref<{ key: number; part: 'query' | 'note_query'; problem: QueryProblem } | null>(
  null,
)

const preview = ref<DashboardGroupPreview | null>(null)
const previewFailure = ref('')
const previewing = ref(false)

const editing = computed(() => Boolean(props.card))
// The group as Save would send it, and as the dialog opened with it: unlike,
// closing asks before the edits go.
const draft = computed(() => JSON.stringify(body()))
const opened = ref('')
const dirty = computed(() => !loading.value && draft.value !== opened.value)

function tileBody(tile: TileDraft): DashboardTileInput {
  const note = tile.note.trim()
  const noteQuery = tile.noteQuery.trim()
  return {
    label: tile.label.trim(),
    query: tile.query.trim(),
    aggregate: tile.aggregate,
    field: tile.aggregate === 'count' ? null : tile.field,
    tone: tile.brand ? 'brand' : null,
    note: note || null,
    note_query: noteQuery || null,
  }
}

/** Why the group cannot be saved as it is, or null. */
const blocker = computed(() => {
  if (!tiles.value.length) return 'A group has at least one tile.'
  const unnamed = tiles.value.findIndex((tile) => !tile.label.trim())
  if (unnamed >= 0) return `Tile ${unnamed + 1} needs a label.`
  const countless = tiles.value.find(
    (tile) => tile.noteQuery.trim() && !tile.note.includes(NOTE_COUNT),
  )
  if (countless) return `${countless.label.trim()}: its note shows the count where it says {n}.`
  const uncounted = tiles.value.find(
    (tile) => tile.note.includes(NOTE_COUNT) && !tile.noteQuery.trim(),
  )
  if (uncounted) return `${uncounted.label.trim()}: its note says {n}; give the search it counts.`
  return null
})

function body(): DashboardGroupInput {
  return {
    kind: 'group',
    title: title.value.trim() || null,
    icon: icon.value,
    tiles: tiles.value.map(tileBody),
    click_through: clickThrough.value,
  }
}

// The preview's word on a tile's search that does not read, under the part it is about.
function problemOf(tile: TileDraft, index: number): QueryProblem | null {
  if (refused.value?.key === tile.key && refused.value.part === 'query')
    return refused.value.problem
  const result = preview.value?.tiles[index]?.result
  if (result?.error !== 'query' || !result.message) return null
  return { message: result.message, start: result.start ?? 0, end: result.end ?? 0 }
}
function noteProblemOf(tile: TileDraft): QueryProblem | null {
  return refused.value?.key === tile.key && refused.value.part === 'note_query'
    ? refused.value.problem
    : null
}
const problems = computed(() => tiles.value.map((tile, index) => problemOf(tile, index)))

// The tiles as the group card draws them: the preview's figures under the tiles' keys.
const previewTiles = computed<DashboardTile[]>(() =>
  (preview.value?.tiles ?? []).map((tile, index) => ({
    ...tile,
    id: `preview-${tiles.value[index]?.key ?? index}`,
  })),
)

function addTile() {
  if (tiles.value.length >= MAX_TILES) return
  tiles.value = [...tiles.value, draftOf()]
}
function removeTile(index: number) {
  tiles.value = tiles.value.filter((_, at) => at !== index)
}
function moveTile(index: number, by: -1 | 1) {
  const to = index + by
  if (to < 0 || to >= tiles.value.length) return
  const next = [...tiles.value]
  const [moved] = next.splice(index, 1)
  if (moved) next.splice(to, 0, moved)
  tiles.value = next
}

async function open() {
  failure.value = ''
  refused.value = null
  preview.value = null
  loading.value = true
  const card = props.card
  title.value = card?.title ?? ''
  icon.value = card?.icon ?? null
  clickThrough.value = card?.click_through ?? true
  tiles.value = card?.tiles?.length ? card.tiles.map(draftOf) : [draftOf()]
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
  if (!tiles.value.length) {
    preview.value = null
    return
  }
  const request = body()
  // A tile not named yet is previewed under its number; a note's {n} and
  // the search it counts, only once both are there.
  request.tiles = request.tiles.map((tile, index) => {
    const counts = Boolean(tile.note_query) && Boolean(tile.note?.includes(NOTE_COUNT))
    return {
      ...tile,
      label: tile.label || `Tile ${index + 1}`,
      note: counts ? tile.note : (tile.note?.replaceAll(NOTE_COUNT, '…') ?? null),
      note_query: counts ? tile.note_query : null,
    }
  })
  const own = new AbortController()
  controller = own
  previewing.value = true
  try {
    const answer = await api.previewDashboardGroup(request, { signal: own.signal })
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
  () => [show.value, loading.value, title.value, JSON.stringify(tiles.value.map(tileBody))],
  () => {
    clearTimeout(timer)
    refused.value = null
    if (!show.value || loading.value) return
    timer = setTimeout(() => void refresh(), 300)
  },
)
onBeforeUnmount(() => {
  clearTimeout(timer)
  controller?.abort()
})

function refusal(error: unknown) {
  if (!isApiError(error) || error.status !== 422) return null
  const params = (error.body as { detail?: { params?: { tile?: unknown; part?: unknown } } })
    ?.detail?.params
  const tile = typeof params?.tile === 'number' ? tiles.value[params.tile] : undefined
  const part: 'query' | 'note_query' = params?.part === 'note_query' ? 'note_query' : 'query'
  if (!tile) return null
  const problem = queryProblem(part === 'query' ? tile.query : tile.noteQuery, error.body)
  return problem ? { key: tile.key, part, problem } : null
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
  if (blocker.value || saving.value) return
  const request = body()
  saving.value = true
  failure.value = ''
  try {
    let saved: DashboardCard
    if (props.card?.id) {
      saved = await api.saveDashboardGroup(props.card.id, {
        title: request.title,
        icon: request.icon,
        tiles: request.tiles,
        click_through: request.click_through,
      })
    } else if (props.dashboardId) {
      saved = await api.createDashboardGroup(props.dashboardId, request)
    } else {
      return
    }
    emit('saved', saved)
    show.value = false
  } catch (error) {
    refused.value = refusal(error)
    failure.value = saveFailureMessage(error, 'The group could not be saved')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="editing ? 'Edit group' : 'Add card'"
    subtitle="Tiles, each the figure of its own search"
    size="medium"
    :busy="saving"
    :dirty="dirty"
  >
    <Loading v-if="loading" label="Loading…" />
    <FormStack v-else class="t-group-dialog">
      <SegmentedPicker
        v-if="!editing"
        :model-value="'group'"
        :options="[
          { value: 'search', label: 'Search card' },
          { value: 'group', label: 'Group of tiles' },
          { value: 'chart', label: 'Chart' },
        ]"
        aria-label="Card"
        fit="equal"
        @update:model-value="
          (value: string) => (value === 'search' || value === 'chart') && emit('switch', value)
        "
      />
      <div class="t-group-dialog__title">
        <Field label="Icon">
          <IconPicker v-model="icon" :suggested="SUGGESTED_CARD_ICONS" />
        </Field>
        <Field
          label="Title"
          hint="Empty: no heading, as Counts, or the icon alone when it has one."
        >
          <TextInput
            v-model="title"
            :maxlength="80"
            aria-label="Title"
            placeholder="No title"
            autocomplete="off"
          />
        </Field>
      </div>
      <ol class="t-group-dialog__tiles" aria-label="Tiles">
        <li
          v-for="(tile, index) in tiles"
          :key="tile.key"
          class="t-group-dialog__tile"
          :aria-label="tile.label.trim() || `Tile ${index + 1}`"
        >
          <div class="t-group-dialog__head">
            <span class="t-group-dialog__number">Tile {{ index + 1 }}</span>
            <Button
              size="small"
              variant="quiet"
              icon-only
              :disabled="index === 0"
              :aria-label="`Move ${tile.label.trim() || `tile ${index + 1}`} up`"
              @click="moveTile(index, -1)"
              ><template #icon><Icon name="up" :size="16" /></template></Button
            >
            <Button
              size="small"
              variant="quiet"
              icon-only
              :disabled="index === tiles.length - 1"
              :aria-label="`Move ${tile.label.trim() || `tile ${index + 1}`} down`"
              @click="moveTile(index, 1)"
              ><template #icon><Icon name="down" :size="16" /></template></Button
            >
            <Button
              size="small"
              variant="quiet"
              tone="danger"
              icon-only
              :disabled="tiles.length === 1"
              :aria-label="`Remove ${tile.label.trim() || `tile ${index + 1}`}`"
              @click="removeTile(index)"
              ><template #icon><Icon name="delete" :size="16" /></template></Button
            >
          </div>
          <div class="t-group-dialog__line">
            <Field label="Label">
              <TextInput
                v-model="tile.label"
                :maxlength="40"
                aria-label="Label"
                placeholder="Things"
                autocomplete="off"
              />
            </Field>
            <Field label="Show">
              <SegmentedPicker
                v-model="tile.aggregate"
                :options="METRICS"
                aria-label="Show"
                fit="equal"
              />
            </Field>
          </div>
          <Field label="Search" hint="Empty: every thing. As on the Things page.">
            <ThingQueryInput
              v-model="tile.query"
              :vocabulary="vocabulary"
              :problem="problems[index]"
              placeholder="Every thing"
              aria-label="Search"
            />
          </Field>
          <Field v-if="tile.aggregate !== 'count'" label="Of">
            <Select v-model="tile.field" :options="fieldOptions" aria-label="Field" />
          </Field>
          <div class="t-group-dialog__line">
            <Field label="Note" hint="Under the figure; {n} is how many “Counted for {n}” finds.">
              <TextInput
                v-model="tile.note"
                :maxlength="60"
                aria-label="Note"
                placeholder="+{n} this week"
                autocomplete="off"
              />
            </Field>
            <Field label="Counted for {n}">
              <ThingQueryInput
                v-model="tile.noteQuery"
                :vocabulary="vocabulary"
                :problem="noteProblemOf(tile)"
                placeholder="added>-7d"
                aria-label="Counted for {n}"
              />
            </Field>
          </div>
          <Checkbox v-model="tile.brand">In the brand color</Checkbox>
        </li>
      </ol>
      <Button :disabled="tiles.length >= MAX_TILES" @click="addTile">
        <template #icon><Icon name="add" :size="16" /></template>
        Add tile
      </Button>
      <Checkbox v-model="clickThrough">A tile opens its search on the Things page</Checkbox>
      <section class="t-group-dialog__preview" aria-label="Preview" aria-live="polite">
        <p class="t-group-dialog__label">Preview</p>
        <DashboardGroupCard
          v-if="preview"
          :title="preview.title"
          :icon="icon"
          :tiles="previewTiles"
          :click-through="false"
          :wide="false"
          :class="{ 't-group-dialog--stale': previewing }"
        />
        <InlineNotice v-else-if="previewFailure" tone="error">{{ previewFailure }}</InlineNotice>
        <Loading v-else label="Computing…" />
      </section>
    </FormStack>
    <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="readSources" />
    <InlineNotice v-else-if="blocker && !loading" tone="info">{{ blocker }}</InlineNotice>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="saving" @click="requestClose">Cancel</Button>
        <Button
          ref="saveButton"
          v-bind="saveKeys"
          variant="primary"
          :loading="saving"
          :disabled="Boolean(blocker) || problems.some(Boolean)"
          @click="save"
        >
          {{ editing ? 'Save' : 'Add' }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-group-dialog__title {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 12px;
  align-items: start;
}
.t-group-dialog__tiles {
  display: grid;
  gap: 12px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-group-dialog__tile {
  display: grid;
  gap: 12px;
  padding: 12px;
  border: 1px solid var(--color-border);
  border-radius: 12px;
}
.t-group-dialog__head {
  display: flex;
  align-items: center;
  gap: 2px;
}
.t-group-dialog__number {
  flex: 1;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
/* Two fields side by side end on one line: Note's hint takes two lines and
   Counted for has none, so their inputs stand level only from the bottom. */
.t-group-dialog__line {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
  align-items: end;
}
@media (max-width: 560px) {
  .t-group-dialog__line {
    grid-template-columns: minmax(0, 1fr);
  }
}
.t-group-dialog__preview {
  display: grid;
  gap: 8px;
  padding: 12px;
  border: 1px dashed var(--color-border);
  border-radius: 12px;
  background: var(--color-surface-inset);
}
.t-group-dialog__label {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.t-group-dialog--stale {
  opacity: 0.6;
  transition: opacity 120ms;
}
</style>
