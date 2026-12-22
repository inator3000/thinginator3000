<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import {
  Button,
  CardRows,
  Checkbox,
  ComboBox,
  Field,
  FileDropzone,
  InlineNotice,
  LoadFailure,
  MetricCard,
  MetricGrid,
  ModalFooter,
  Progress,
  Row,
  SegmentedPicker,
  usePolling,
} from '@inator3000/ui-kit/v2'
import { isApiError, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { ConflictPolicy, ImportAddition, ImportChoice, ThingImport } from '../api/contracts'
import { currencyChoices as currencyChoicesFor } from '../lib/currency'
import { sizeText } from '../lib/files'
import {
  COUNT_KEYS,
  additionKey,
  choicesSummary,
  countsText,
  defaultChoice,
  extrasFieldCount,
  extrasFit,
  isRunning,
  plural,
  progressPercent,
  warningText,
} from '../lib/imports'
import { formatDate, placePathOptions } from '../lib/things'
import { useSettingsStore } from '../stores/settings'

// Import → an export (Homebox's or a Thinginator's): upload it, look at the
// preview, import it; the server runs it in the background and this polls.
// Opened again, it shows the import where it is (running, stopped, ready).
const POLL_MS = 1500
const WARNINGS_SHOWN = 6
// Offered on every new Homebox preview; the owner can clear it.
const SUGGESTED_TAGS = ['homebox']

const job = ref<ThingImport | null>(null)
const lastDone = ref<ThingImport | null>(null)
const files = ref<File[]>([])
// "Skip existing (by asset id)": a Thing whose asset id is taken here is left
// out; unticked, it comes in with the next free number. An asset id is a
// number every workspace and Homebox hand out from 1, so a taken one alone is
// no sign of the same thing: the box is ticked by itself only when a Thing of
// the same name holds every taken number (an export of what is here brought
// back, which would otherwise come in again as copies).
const policy = ref<ConflictPolicy>('renumber')
const skipExisting = computed({
  get: () => policy.value === 'skip',
  set: (skip: boolean) => {
    policy.value = skip ? 'skip' : 'renumber'
  },
})
const settings = useSettingsStore()
// What the export's prices are in (Homebox records none) and the tags every
// imported Thing gets; both go with the start.
const currency = ref(settings.defaultCurrency)
const currencyChoices = computed(() => currencyChoicesFor(currency.value))
const tagOptions = ref<{ label: string; value: string }[]>([])
const uploading = ref(false)
const starting = ref(false)
const discarding = ref(false)
const failure = ref('')
const loadFailure = ref('')
const forbidden = ref(false)
const showAllWarnings = ref(false)
// What each class and field a Thinginator export would add becomes (by
// `additionKey`); one not chosen is added, or kept apart when it cannot be.
const chosen = ref<Record<string, ImportChoice>>({})

const props = withDefaults(
  defineProps<{
    /** What a new upload is; an import already there says for itself. */
    source?: 'homebox' | 'thinginator'
    /** Offer "Back" to the import types. */
    back?: boolean
    /** Where the actions go (the modal's footer); in place when unset. */
    footerTo?: string | null
  }>(),
  { source: 'homebox', back: false, footerTo: null },
)
const emit = defineEmits<{ back: []; close: []; imported: []; busy: [busy: boolean] }>()
const own = computed(() => (job.value?.source ?? props.source) === 'thinginator')
const runTags = ref<string[]>(props.source === 'homebox' ? [...SUGGESTED_TAGS] : [])
// A Thinginator export's top-level things go here; '' is the top level.
const destination = ref('')
const placeChoices = ref<{ label: string; value: string }[]>([])
const destinationOptions = computed(() => [
  { label: 'Top level', value: '' },
  ...placeChoices.value,
])

// While the worker has it: one request at a time, none in a hidden tab, and
// none once the card is gone (the kit's poller).
async function poll() {
  const current = job.value
  if (!current || !isRunning(current)) return
  try {
    const next = await api.importStatus(current.id)
    if (job.value?.id === next.id) job.value = next
  } catch {
    // A missed poll is retried on the next tick.
  }
}
usePolling(poll, { intervalMs: POLL_MS, immediate: false, enabled: () => isRunning(job.value) })
// While a request is out, the modal cannot be dismissed: closing it would
// lose an upload still streaming (or the answer to a start or discard).
watch(
  () => uploading.value || starting.value || discarding.value,
  (busy) => emit('busy', busy),
  { immediate: true },
)
// The list behind can show what arrived.
watch(
  () => job.value?.status,
  (status, before) => {
    if (status === 'done' && before && before !== 'done') emit('imported')
  },
)

async function load() {
  loadFailure.value = ''
  try {
    const { items } = await api.imports()
    const latest = items[0] ?? null
    lastDone.value = items.find((item) => item.status === 'done') ?? null
    // A finished import from another visit is history, not the card's state.
    job.value = latest && latest.status !== 'done' ? latest : null
    // One that stopped carries on as it ran; one not started yet as a new one starts.
    policy.value =
      job.value?.status === 'failed' ? job.value.conflict_policy : suggestedPolicy(job.value)
  } catch (error) {
    if (isApiError(error) && error.status === 403) forbidden.value = true
    else loadFailure.value = requestFailureMessage(error, 'Imports could not be loaded')
  }
}
function resetChoices() {
  chosen.value = {}
  currency.value = settings.defaultCurrency
  runTags.value = own.value ? [] : [...SUGGESTED_TAGS]
  destination.value = ''
}

async function loadPlaces() {
  try {
    placeChoices.value = placePathOptions((await api.placeTree()).items)
  } catch {
    // The top level is still there to choose.
  }
}

async function loadTags() {
  try {
    tagOptions.value = (await api.tags()).map((tag) => ({ label: tag.name, value: tag.name }))
  } catch {
    // Tags can still be typed.
  }
}

onMounted(() => {
  void load()
  void loadTags()
  void loadPlaces()
  void settings.load().then(() => {
    if (job.value?.status !== 'failed') currency.value = settings.defaultCurrency
  })
})

async function upload() {
  const file = files.value[0]
  if (!file) return
  uploading.value = true
  failure.value = ''
  try {
    job.value =
      props.source === 'thinginator'
        ? await api.uploadThinginatorExport(file)
        : await api.uploadHomeboxExport(file)
    policy.value = suggestedPolicy(job.value)
    resetChoices()
    showAllWarnings.value = false
    files.value = []
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The export could not be uploaded')
  } finally {
    uploading.value = false
  }
}

function suggestedPolicy(shown: ThingImport | null): ConflictPolicy {
  const taken = shown?.preview.asset_id_conflicts ?? 0
  return taken > 0 && shown?.preview.known_things === taken ? 'skip' : 'renumber'
}

async function start() {
  // A second press before the page redraws (a double click) sends nothing:
  // the server would answer it with the same import anyway.
  if (!job.value || starting.value) return
  starting.value = true
  failure.value = ''
  try {
    // Carrying on keeps the currency and tags the import started with.
    job.value = await api.startImport(
      job.value.id,
      job.value.status === 'failed'
        ? { conflict_policy: policy.value }
        : {
            conflict_policy: policy.value,
            // A Thinginator export's prices name their own currency.
            ...(own.value
              ? { destination_id: destination.value || null }
              : { currency: currency.value }),
            tags: runTags.value.map((tag) => tag.trim()).filter(Boolean),
            ...(additions.value.length ? { choices: startChoices() } : {}),
          },
    )
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The import could not be started')
  } finally {
    starting.value = false
  }
}

function choiceOf(row: ImportAddition): ImportChoice {
  return chosen.value[additionKey(row)] ?? defaultChoice(row)
}

function choose(row: ImportAddition, choice: unknown) {
  if (choice === 'add' || choice === 'skip' || choice === 'extras') {
    chosen.value = { ...chosen.value, [additionKey(row)]: choice }
  }
}

// Every row's choice, the defaults too: what the preview showed is what runs.
function startChoices() {
  const classes: Record<string, ImportChoice> = {}
  const fields: Record<string, ImportChoice> = {}
  for (const row of additions.value)
    (row.kind === 'class' ? classes : fields)[row.ref] = choiceOf(row)
  return { classes, fields }
}

async function discard() {
  if (!job.value) return
  discarding.value = true
  failure.value = ''
  try {
    await api.deleteImport(job.value.id)
    job.value = null
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The import could not be discarded')
  } finally {
    discarding.value = false
  }
}

function another() {
  if (job.value?.status === 'done') lastDone.value = job.value
  job.value = null
}

const state = computed(() => {
  if (!job.value) return 'idle'
  if (isRunning(job.value)) return 'running'
  return job.value.status
})
const preview = computed(() => job.value?.preview)
const result = computed(() => job.value?.result)
const runWarnings = computed(() => result.value?.warnings ?? [])
const shownWarnings = computed(() =>
  showAllWarnings.value ? runWarnings.value : runWarnings.value.slice(0, WARNINGS_SHOWN),
)
const nothingNew = computed(
  () => !!preview.value && countsText(preview.value.counts, COUNT_KEYS) === 'nothing',
)
const alreadyText = computed(() => {
  const count = preview.value?.already_imported ?? 0
  const verb = count === 1 ? 'is' : 'are'
  const rest = nothingNew.value ? ' There is nothing new to import.' : ''
  return `${plural(count, 'thing')} from this export ${verb} already here and stay as they are.${rest}`
})
const facts = computed(() => {
  const done = result.value
  if (!done) return []
  return [
    done.classes_created && plural(done.classes_created, 'new class', 'new classes'),
    done.classes_matched &&
      `${plural(done.classes_matched, 'class was', 'classes were')} already here`,
    done.lists_created && plural(done.lists_created, 'new list'),
    done.lists_matched && `${plural(done.lists_matched, 'list was', 'lists were')} already here`,
    done.tags_created && plural(done.tags_created, 'new tag'),
    done.already_imported &&
      `${plural(done.already_imported, 'thing was', 'things were')} already here`,
    done.renumbered &&
      plural(done.renumbered, 'thing got a new asset id', 'things got new asset ids'),
    done.skipped_conflicts && `${plural(done.skipped_conflicts, 'thing')} skipped: asset id taken`,
    done.files_skipped && `${plural(done.files_skipped, 'file')} skipped`,
  ].filter((fact): fact is string => !!fact)
})
const policyHint = computed(() =>
  skipExisting.value
    ? 'A thing whose asset id is taken here is left out; what it holds goes to the place above.'
    : 'Your things keep their numbers; the imported ones get the next free numbers.',
)
// How many taken numbers a thing of the same name holds here: most likely the same thing.
const knownText = computed(() => {
  const shown = preview.value
  const known = shown?.known_things ?? 0
  if (!shown || !known) return ''
  if (known === shown.asset_id_conflicts) {
    const verb = known === 1 ? 'is' : 'are'
    return `${plural(known, 'thing')} in this export ${verb} already here: same asset id and name.`
  }
  return `${known} of the ${shown.asset_id_conflicts} taken asset ids ${known === 1 ? 'is' : 'are'} on a thing of the same name here.`
})
// What the start makes of the preview: skipped (an earlier import's, and
// with the box ticked the taken asset ids) against new.
const tally = computed(() => {
  const shown = preview.value
  if (!shown) return ''
  const taken = shown.asset_id_conflicts
  const total = shown.counts.things
  if (skipExisting.value) return `${shown.already_imported + taken} skipped · ${total - taken} new`
  const renumbered =
    taken === 1 ? '1 of them with a new asset id' : `${taken} of them with new asset ids`
  const skipped = shown.already_imported ? `${shown.already_imported} skipped · ` : ''
  return `${skipped}${total} new, ${renumbered}`
})
const metrics = computed(() => {
  const counts = preview.value?.counts
  if (!counts) return []
  return [
    { label: 'Things', value: counts.things },
    { label: 'Photos', value: counts.photos },
    { label: 'Documents', value: counts.documents },
    { label: 'Tags', value: counts.tags },
    own.value
      ? { label: 'History', value: counts.history }
      : { label: 'Maintenance', value: counts.maintenance },
  ]
})
const classPlan = computed(() => preview.value?.classes ?? [])
const additions = computed(() => preview.value?.additions ?? [])
const extrasName = computed(() => preview.value?.extras_name || 'Imported extras')
const classSummary = computed(() => {
  // A new class skipped or sent to Imported extras is made no more.
  const notMade = additions.value.filter(
    (row) => row.kind === 'class' && choiceOf(row) !== 'add',
  ).length
  const created = classPlan.value.filter((item) => !item.matched).length - notMade
  const matched = classPlan.value.filter((item) => item.matched).length
  return [
    created && plural(created, 'new class', 'new classes'),
    matched && `${plural(matched, 'class is', 'classes are')} already here`,
  ]
    .filter(Boolean)
    .join(', ')
})
// A class of a name here is that class, whatever its case.
const renamedClasses = computed(() =>
  classPlan.value.filter((item) => !item.matched && item.name !== item.exported_name),
)
const CHOICES = [
  { value: 'add', label: 'Add' },
  { value: 'skip', label: 'Skip' },
  { value: 'extras', label: 'Imported extras' },
] as const
const NOT_ADDABLE = CHOICES.filter((option) => option.value !== 'add')
// The new classes by the export's id: what a slot names as accepted.
const classRows = computed(
  () => new Map(additions.value.filter((row) => row.kind === 'class').map((row) => [row.ref, row])),
)

function additionTitle(row: ImportAddition): string {
  return row.kind === 'class' ? row.class_name : `${row.class_name} · ${row.field_name}`
}

function additionDetail(row: ImportAddition): string {
  const carried = `${plural(row.values, 'value')} in ${plural(row.things, 'thing')}`
  if (row.kind === 'class') return `New class, ${plural(row.fields ?? 0, 'field')} · ${carried}`
  if (row.why === 'type') {
    return `Your ${row.class_name} has a ${row.field_name} of another type · ${carried}`
  }
  if (row.why === 'options') {
    const missing = (row.missing_options ?? []).join(', ')
    return `Your ${row.class_name} has a choice ${row.field_name} without ${missing} · ${carried}`
  }
  if (row.why === 'full') return `${row.class_name} has no room for another field · ${carried}`
  return `${row.builtin ? 'New built-in field' : `New field of your ${row.class_name}`} · ${carried}`
}

// Skipped, what it leaves out; otherwise where it goes, and the classes its
// slots no longer take because they are not added.
function additionNote(row: ImportAddition): string {
  const choice = choiceOf(row)
  if (choice === 'skip') return row.values ? `${plural(row.values, 'value')} left out` : ''
  const dropped = (row.accepts ?? [])
    .map((ref) => classRows.value.get(ref))
    .filter((other) => other !== undefined && choiceOf(other) !== 'add')
    .map((other) => other?.class_name)
  const parts = choice === 'extras' ? [extrasNote(row)] : []
  if (dropped.length) {
    parts.push(`${parts.length ? 'its' : 'Its'} slots no longer take ${dropped.join(', ')}`)
  }
  return parts.join('; ')
}

// How many new fields Imported extras can still take (0: none, it is full;
// a field it holds already takes none), and how many each row's get.
const extrasRoom = computed(() => preview.value?.extras_fields_max ?? 0)
const extrasFits = computed(() => extrasFit(additions.value, choiceOf, extrasRoom.value))
function extrasNote(row: ImportAddition): string {
  const { fit, wanted } = extrasFits.value.get(row) ?? { fit: 0, wanted: 0 }
  if (fit === wanted) return `Goes to ${extrasName.value}`
  if (!fit) return `${extrasName.value} has no room for it: left out`
  return `${fit} of its ${wanted} fields go to ${extrasName.value}, the others are left out`
}

const choiceText = computed(() => choicesSummary(additions.value, choiceOf, extrasName.value))
const extrasOverflow = computed(() => {
  const sent = extrasFieldCount(additions.value, choiceOf)
  const room = extrasRoom.value
  if (sent <= room) return ''
  return room
    ? `${extrasName.value} has room for ${plural(room, 'more field')}: the other ${sent - room} and their values are left out.`
    : `${extrasName.value} has no room for another field: the ${plural(sent, 'field')} sent there and their values are left out.`
})

// The fields a block would get are rows of what it adds, each with its
// choice; a preview from before those rows names them here.
const builtinChanges = computed(() => {
  const asRows = additions.value.some((row) => row.builtin)
  return (preview.value?.builtin ?? []).flatMap((item) => {
    const changes = [
      !asRows && item.fields.length && `adds ${item.fields.join(', ')}`,
      item.hidden.length && `hides ${item.hidden.join(', ')}`,
    ].filter(Boolean)
    return changes.length ? [`${item.block}: ${changes.join('; ')}`] : []
  })
})
</script>

<template>
  <div v-if="forbidden" class="t-import">
    <InlineNotice tone="info">Only the workspace's owners can import.</InlineNotice>
    <Teleport :to="props.footerTo || 'body'" defer :disabled="!props.footerTo">
      <ModalFooter>
        <Button v-if="props.back" @click="emit('back')">Back</Button>
        <Button v-else @click="emit('close')">Close</Button>
      </ModalFooter>
    </Teleport>
  </div>
  <div v-else class="t-import" :aria-busy="uploading || starting || state === 'running'">
    <!-- Upload -->
    <template v-if="state === 'idle'">
      <FileDropzone
        v-model="files"
        accept=".zip,application/zip"
        title="Choose the export ZIP or drop it here"
        phone-title="Choose the export ZIP"
        :hint="
          own
            ? 'In another Thinginator: Settings → General → Export · up to 1 GB'
            : 'In Homebox: Tools → Export · up to 1 GB'
        "
      />
      <p v-if="uploading && files[0]" class="t-import__note">
        Uploading {{ sizeText(files[0].size) }}… keep this open.
      </p>
      <p v-else-if="lastDone" class="t-import__note">
        Last import {{ formatDate(lastDone.finished_at || lastDone.created_at) }}:
        {{ countsText(lastDone.result, ['things', 'photos', 'documents']) }}.
      </p>
    </template>

    <!-- Preview -->
    <template v-else-if="state === 'ready' && job && preview">
      <p class="t-import__file">
        <span class="t-import__file-name">{{ job.file_name }}</span>
        <span class="t-mono">{{ sizeText(job.size_bytes) }}</span>
      </p>
      <MetricGrid :columns="3">
        <MetricCard
          v-for="metric in metrics"
          :key="metric.label"
          :label="metric.label"
          :value="metric.value"
          compact
        />
      </MetricGrid>
      <InlineNotice v-if="preview.already_imported" tone="info">
        {{ alreadyText }}
      </InlineNotice>
      <div v-if="preview.asset_id_conflicts" class="t-import__skip">
        <Checkbox v-model="skipExisting" :description="policyHint"
          >Skip existing (by asset id)</Checkbox
        >
        <p v-if="knownText" class="t-import__note">{{ knownText }}</p>
        <p class="t-import__tally t-mono" aria-live="polite">{{ tally }}</p>
      </div>
      <InlineNotice v-if="preview.warnings.length" tone="warning">
        <ul class="t-import__warnings">
          <li v-for="warning in preview.warnings" :key="warning.code">
            {{ warningText(warning) }}
          </li>
        </ul>
      </InlineNotice>
      <div v-if="classPlan.length || builtinChanges.length" class="t-import__classes">
        <p v-if="classPlan.length" class="t-import__note">Classes: {{ classSummary }}.</p>
        <ul v-if="renamedClasses.length" class="t-import__facts">
          <li v-for="item in renamedClasses" :key="item.exported_name">
            {{ item.exported_name }}
            reads as a name taken here: it comes as {{ item.name }}
          </li>
        </ul>
        <template v-if="builtinChanges.length">
          <p class="t-import__note">This workspace's built-in fields change:</p>
          <ul class="t-import__facts">
            <li v-for="change in builtinChanges" :key="change">{{ change }}</li>
          </ul>
        </template>
      </div>
      <section v-if="additions.length" class="t-import__additions" aria-label="What it adds">
        <p class="t-import__note">
          What it adds here. Skip leaves its values out; {{ extrasName }} is one new class that
          keeps them apart.
        </p>
        <CardRows>
          <Row v-for="row in additions" :key="additionKey(row)" :interactive="false">
            <!-- Whole, wrapped when long: what a row carries is what the choice is about. -->
            <span class="t-strong t-import__addition-title">{{ additionTitle(row) }}</span>
            <span class="t-meta">{{ additionDetail(row) }}</span>
            <span v-if="additionNote(row)" class="t-meta">{{ additionNote(row) }}</span>
            <template #trailing>
              <SegmentedPicker
                :model-value="choiceOf(row)"
                :options="row.can_add ? CHOICES : NOT_ADDABLE"
                size="small"
                fit="content"
                :aria-label="`${additionTitle(row)}: what to do`"
                @update:model-value="(value) => choose(row, value)"
              />
            </template>
          </Row>
        </CardRows>
        <p v-if="choiceText" class="t-import__tally t-mono" aria-live="polite">
          {{ choiceText }}
        </p>
        <InlineNotice v-if="extrasOverflow" tone="warning">{{ extrasOverflow }}</InlineNotice>
      </section>
      <p v-if="own && preview.counts.lists" class="t-import__note">
        Lists: {{ plural(preview.counts.lists, 'list') }}. One you have with the same name and
        settings is used as it is; another one of a taken name gets a number after it.
      </p>
      <Field v-if="own" label="Put it in" hint="Where the export's top-level things go.">
        <ComboBox
          :model-value="destination"
          :options="destinationOptions"
          filterable
          aria-label="Put it in"
          @update:model-value="(value) => typeof value === 'string' && (destination = value)"
        />
      </Field>
      <Field
        v-else
        label="Prices are in"
        hint="Homebox keeps no currency: purchase and sale prices and maintenance costs get this one."
      >
        <ComboBox
          :model-value="currency"
          :options="currencyChoices"
          filterable
          aria-label="Prices are in"
          @update:model-value="(value) => typeof value === 'string' && (currency = value)"
        />
      </Field>
      <Field
        label="Tag imported things"
        optional
        :hint="
          own
            ? 'Every imported thing gets these tags next to its own.'
            : 'Every imported thing gets these tags next to its Homebox tags.'
        "
      >
        <ComboBox
          :model-value="runTags"
          :options="tagOptions"
          multiple
          filterable
          creatable
          clearable
          placeholder="Type a tag and press Enter"
          aria-label="Tag imported things"
          @update:model-value="(value) => (runTags = Array.isArray(value) ? value : [])"
        />
      </Field>
      <p v-if="!own" class="t-import__note">
        Custom fields go into the notes ({{ preview.custom_fields }}). Homebox's own thumbnails are
        skipped; Thinginator makes its own.
      </p>
    </template>

    <!-- Running -->
    <template v-else-if="state === 'running' && job">
      <p class="t-import__status">
        {{ job.status === 'queued' ? 'Starting…' : 'Importing…' }}
        <span class="t-mono">{{ job.done }} of {{ job.total }}</span>
      </p>
      <Progress :value="progressPercent(job)" :height="8" active label="Import progress" />
      <p class="t-import__note">
        {{
          countsText(
            job.result,
            COUNT_KEYS.filter((key) => key !== 'tags'),
          )
        }}
        so far. You can close this; the import goes on.
      </p>
    </template>

    <!-- Done / stopped -->
    <template v-else-if="(state === 'done' || state === 'failed') && job && result">
      <InlineNotice v-if="state === 'failed'" tone="error">
        {{ job.error }}
        — stopped after {{ job.done }} of {{ job.total }}. What was imported stays; carrying on
        imports the rest.
      </InlineNotice>
      <p v-else class="t-import__status">
        Imported
        {{
          countsText(
            result,
            COUNT_KEYS.filter((key) => key !== 'tags'),
          )
        }}.
      </p>
      <ul class="t-import__facts">
        <li v-for="fact in facts" :key="fact">{{ fact }}</li>
      </ul>
      <InlineNotice v-if="runWarnings.length" tone="warning">
        <ul class="t-import__warnings">
          <li v-for="(warning, index) in shownWarnings" :key="index">
            {{ warningText(warning) }}
          </li>
        </ul>
        <template v-if="runWarnings.length > WARNINGS_SHOWN" #actions>
          <Button size="small" @click="showAllWarnings = !showAllWarnings">
            {{ showAllWarnings ? 'Show fewer' : `Show all ${runWarnings.length}` }}
          </Button>
        </template>
      </InlineNotice>
    </template>

    <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="load" />

    <Teleport :to="props.footerTo || 'body'" defer :disabled="!props.footerTo">
      <ModalFooter>
        <template v-if="state === 'running'">
          <Button @click="emit('close')">Close</Button>
        </template>
        <template v-else-if="state === 'idle'">
          <Button v-if="props.back" :disabled="uploading" @click="emit('back')">Back</Button>
          <Button variant="primary" :loading="uploading" :disabled="!files.length" @click="upload">
            Upload and preview
          </Button>
        </template>
        <template v-else-if="state === 'ready'">
          <Button :loading="discarding" :disabled="starting" @click="discard">Discard</Button>
          <Button
            variant="primary"
            :loading="starting"
            :disabled="discarding || nothingNew"
            @click="start"
          >
            Import
          </Button>
        </template>
        <template v-else-if="state === 'failed'">
          <Button :loading="discarding" :disabled="starting" @click="discard">Discard</Button>
          <Button variant="primary" :loading="starting" :disabled="discarding" @click="start">
            Carry on
          </Button>
        </template>
        <template v-else>
          <Button @click="another">Import another</Button>
        </template>
      </ModalFooter>
    </Teleport>
  </div>
</template>

<style scoped>
.t-import {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
}
.t-import__skip {
  display: grid;
  gap: 6px;
}
.t-import__tally {
  margin: 0;
  font-size: 13px;
}
.t-import__note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
  line-height: 1.45;
}
.t-import__file {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin: 0;
  font-size: 14px;
}
.t-import__file-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 600;
}
.t-import__additions {
  display: grid;
  gap: 8px;
  container: import-additions / inline-size;
}
.t-import__addition-title {
  display: block;
  overflow-wrap: anywhere;
}
/* A narrow list (a phone): the choice goes under what the row says, at its
   start, instead of beside it, where three choices left the name and what it
   carries a few letters each. */
@container import-additions (max-width: 520px) {
  .t-import__additions :deep(.ik-row--has-trailing .ik-row__main) {
    grid-template-columns: minmax(0, 1fr);
  }
  .t-import__additions :deep(.ik-row__trailing) {
    justify-content: flex-start;
  }
}
.t-import__classes {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.t-import__status {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin: 0;
  font-weight: 600;
}
.t-import__warnings,
.t-import__facts {
  margin: 0;
  padding-left: 18px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.t-import__facts {
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-import__facts:empty {
  display: none;
}
</style>
