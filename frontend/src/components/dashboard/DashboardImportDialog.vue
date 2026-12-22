<script setup lang="ts">
import { computed, defineAsyncComponent, ref, shallowRef, watch } from 'vue'
import {
  Button,
  CardRows,
  FileDropzone,
  Icon,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  Row,
  SegmentedPicker,
  ToneChip,
  requestFailureMessage,
} from '@inator3000/ui-kit/v2'
import { api } from '../../api/client'
import type { Dashboards, DashboardsDefinition } from '../../api/contracts'
import { type Problem, refused } from '../../lib/dashboardJson'
import {
  type Mode,
  type Row as Planned,
  type Scope,
  canReplace,
  firstPlan,
  importBody,
  plural,
  readFile,
  sameName,
  withScope,
} from '../../lib/dashboardImport'
import { loadDataFormat } from '../../lib/dataFormat'

// Import, in two steps. The file: dropped, chosen or pasted as YAML (a
// page's own, or all pages; JSON reads as YAML does), with a line saying
// what it reads as or where it stops. Review: each page of it with what
// Import does with it (add it, replace the page of its name the member may
// change, or skip it) and who sees it (owners and editors: shared or just
// for them). Import does all of it at once, or nothing.
const props = defineProps<{ canAddShared: boolean }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ imported: [dashboards: Dashboards] }>()

const PLACEHOLDER =
  'name: Garage\ncards:\n  - kind: query\n    …\n\n# or all pages:\npages:\n  - name: Garage\n    cards: …'
const SCOPES = [
  { value: 'shared', label: 'Shared' },
  { value: 'personal', label: 'Just me' },
]
const TONE = { add: 'success', replace: 'warning', skip: 'neutral' } as const
const WORD = { add: 'New page', replace: 'Replaces yours', skip: 'Skipped' }

const CodeEditor = defineAsyncComponent({
  loader: () => import('@inator3000/ui-kit/code-editor').then((module) => module.CodeEditor),
  loadingComponent: Loading,
})

const step = ref<1 | 2>(1)
const text = ref('')
const files = ref<File[]>([])
const fileName = ref('')
const codec = shallowRef<Awaited<ReturnType<typeof loadDataFormat>> | null>(null)
const held = ref<DashboardsDefinition['pages']>([])
const rows = ref<Planned[]>([])
const loading = ref(false)
const reviewing = ref(false)
const saving = ref(false)
const failure = ref('')
const problems = ref<Problem[]>([])

const fileScope = computed<Scope>(() => (props.canAddShared ? 'shared' : 'personal'))
const read = computed(() =>
  codec.value
    ? readFile(codec.value.parseData(text.value, 'yaml'), fileScope.value)
    : ({ state: 'empty' } as const),
)
const pages = computed(() => (read.value.state === 'ok' ? read.value.pages : []))
const cards = computed(() => pages.value.reduce((sum, page) => sum + page.cards, 0))
const kept = computed(() => rows.value.filter((row) => row.mode !== 'skip').length)

watch(show, (shown) => void (shown && open()), { immediate: true })

async function open() {
  step.value = 1
  text.value = ''
  fileName.value = ''
  files.value = []
  held.value = []
  rows.value = []
  failure.value = ''
  problems.value = []
  loading.value = true
  try {
    codec.value = await loadDataFormat()
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The editor could not be loaded')
  } finally {
    loading.value = false
  }
}

// A file dropped or chosen: its text in the editor, as it is (its comments
// shown, though not imported). An older .json export is taken too, unsaid:
// YAML reads JSON.
watch(files, async (chosen) => {
  const file = chosen[0]
  if (!file) return
  files.value = []
  fileName.value = file.name
  text.value = await file.text()
})

/** Review: the pages there the member may change, and each page's first plan. */
async function review() {
  if (read.value.state !== 'ok' || reviewing.value) return
  failure.value = ''
  problems.value = []
  reviewing.value = true
  try {
    held.value = (await api.dashboardsDefinition(true)).pages
    rows.value = firstPlan(read.value.pages, held.value, props.canAddShared)
    step.value = 2
  } catch (error) {
    failure.value = requestFailureMessage(error, 'Your pages could not be read')
  } finally {
    reviewing.value = false
  }
}

function back() {
  step.value = 1
  failure.value = ''
  problems.value = []
}

function setMode(index: number, mode: string | number | null) {
  const row = rows.value[index]
  if (row && (mode === 'add' || mode === 'replace' || mode === 'skip')) row.mode = mode as Mode
}

function setScope(index: number, scope: string | number | null) {
  if (scope !== 'shared' && scope !== 'personal') return
  rows.value = withScope(rows.value, pages.value, held.value, index, scope)
}

const replaceable = (index: number) => {
  const row = rows.value[index]
  return !!row && canReplace(rows.value, pages.value, held.value, index, row.scope)
}

function actions(index: number) {
  return [
    { value: 'add', label: 'Add' },
    { value: 'replace', label: 'Replace', disabled: !replaceable(index) },
    { value: 'skip', label: 'Skip' },
  ]
}

/** A page's cards and what the member has of its name: "5 cards · you have a page “Kitchen” (5 cards)". */
function there(index: number): string {
  const row = rows.value[index]
  const page = pages.value[index]
  if (!row || !page) return ''
  return `${plural(page.cards, 'card')} · ${namesake(page.name, row.scope)}`
}

function namesake(name: string, scope: Scope): string {
  const here = sameName(held.value, name, scope)
  const [one] = here
  if (here.length > 1) return `${here.length} pages are named “${name}”: rename one to replace it`
  if (one) return `you have a page “${one.name}” (${plural(one.cards.length, 'card')})`
  const [other] = sameName(held.value, name, scope === 'shared' ? 'personal' : 'shared')
  if (other)
    return `you have a page “${other.name}” ${other.scope === 'shared' ? 'shared' : 'just for you'} (${plural(other.cards.length, 'card')})`
  return 'no page of this name yet'
}

async function save() {
  if (read.value.state !== 'ok' || !kept.value || saving.value || !codec.value) return
  const file = read.value.file
  failure.value = ''
  problems.value = []
  // Only the pages imported are sent: a skipped one is not read at all.
  const { body, origin } = importBody(file, rows.value)
  saving.value = true
  try {
    emit('imported', await api.importDashboards(body))
    show.value = false
  } catch (error) {
    const parsed = codec.value.parseData(text.value, 'yaml')
    const value = 'value' in parsed ? parsed.value : file
    const written = { text: text.value, value, locate: codec.value.locateKey }
    const found = refused(error, file, written, origin)
    if (found) problems.value = found
    else failure.value = requestFailureMessage(error, 'Nothing could be imported')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <Modal
    v-model:show="show"
    title="Import"
    :subtitle="
      step === 1
        ? 'Step 1 of 2 · The file'
        : `Step 2 of 2 · Review${fileName ? ` · ${fileName}` : ''}`
    "
    size="wide"
    :busy="saving"
    :dirty="text !== ''"
  >
    <Loading v-if="loading" label="Loading…" />
    <div v-else-if="step === 1" class="t-import">
      <FileDropzone
        v-model="files"
        :listed="false"
        accept=".yaml,.yml,application/yaml,application/x-yaml,text/yaml,text/x-yaml,text/plain,.json,application/json"
        title="Drop a .dashboard.yaml file here"
        phone-title="Choose a .yaml file"
        hint="A page, or all pages · .yaml or .yml"
      />
      <div class="t-import__or"><span>or paste the text</span></div>
      <div class="t-import__editor">
        <CodeEditor
          v-model="text"
          label="Page or pages as YAML"
          language="yaml"
          :placeholder="PLACEHOLDER"
        />
      </div>
      <p class="t-import__status" :class="`t-import__status--${read.state}`" role="status">
        <template v-if="read.state === 'ok'">
          <Icon name="done" :size="14" />
          {{ plural(pages.length, 'page') }}, {{ plural(cards, 'card') }}
        </template>
        <template v-else-if="read.state === 'error'">
          <Icon name="warning" :size="14" />
          <span>
            <template v-if="read.line">
              Line {{ read.line }}<template v-if="read.column">, col {{ read.column }}</template>
              ·
            </template>
            {{ read.problem }}
          </span>
        </template>
        <template v-else>Nothing to read yet</template>
      </p>
      <LoadFailure v-if="failure && !codec" :message="failure" @retry="open" />
      <InlineNotice v-else-if="failure" tone="error" role="alert" :message="failure" />
    </div>
    <div v-else class="t-import">
      <CardRows :keys="false" class="t-import__pages" aria-label="Pages in the file">
        <Row v-for="(page, index) in pages" :key="page.index">
          <template #leading>
            <span class="t-import__tile"><Icon name="dashboard" :size="18" /></span>
          </template>
          <div class="t-import__page">
            <div class="t-import__copy">
              <div class="t-import__name">
                <strong>{{ page.name || 'Untitled page' }}</strong>
                <ToneChip v-if="rows[index]" compact :tone="TONE[rows[index].mode]">
                  {{ WORD[rows[index].mode] }}
                </ToneChip>
              </div>
              <div class="t-import__meta">{{ there(index) }}</div>
            </div>
            <div v-if="rows[index]" class="t-import__controls">
              <SegmentedPicker
                :model-value="rows[index].mode"
                :options="actions(index)"
                size="small"
                fit="content"
                :aria-label="`What to do with ${page.name || 'page ' + (index + 1)}`"
                @update:model-value="setMode(index, $event)"
              />
              <SegmentedPicker
                v-if="canAddShared"
                :model-value="rows[index].scope"
                :options="SCOPES"
                size="small"
                fit="content"
                :disabled="rows[index].mode === 'skip'"
                :aria-label="`Who sees ${page.name || 'page ' + (index + 1)}`"
                @update:model-value="setScope(index, $event)"
              />
            </div>
          </div>
        </Row>
      </CardRows>
      <p class="t-import__note">
        Comments (#) in the file are not kept. Nothing is deleted: a replaced page keeps its place
        and takes the file’s cards.
      </p>
      <InlineNotice
        v-if="problems.length"
        tone="error"
        role="alert"
        :title="problems.length === 1 ? 'One problem, nothing imported' : `${problems.length} problems, nothing imported`"
      >
        <ul class="t-import__problems" aria-label="Problems">
          <li v-for="(one, index) in problems" :key="index">
            <strong>{{ one.at }}</strong>: {{ one.message }}
          </li>
        </ul>
      </InlineNotice>
      <InlineNotice v-if="failure" tone="error" role="alert" :message="failure" />
    </div>
    <template #footer="{ requestClose }">
      <ModalFooter v-if="step === 1">
        <Button @click="requestClose">Cancel</Button>
        <Button
          variant="primary"
          :disabled="loading || read.state !== 'ok'"
          :loading="reviewing"
          @click="review"
        >
          {{ read.state === 'ok' ? `Review ${plural(pages.length, 'page')}` : 'Review' }}
        </Button>
      </ModalFooter>
      <ModalFooter v-else>
        <template #meta>{{ kept }} of {{ plural(pages.length, 'page') }}</template>
        <Button :disabled="saving" @click="back">Back</Button>
        <Button variant="primary" :disabled="!kept" :loading="saving" @click="save">
          Import {{ plural(kept, 'page') }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-import {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
  min-width: 0;
}
.t-import__or {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--color-text-dim);
  font-size: 12px;
}
.t-import__or::before,
.t-import__or::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--color-border);
}
.t-import__editor {
  height: min(36vh, 300px);
  min-width: 0;
}
.t-import__status {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: -4px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
  overflow-wrap: anywhere;
}
.t-import__status :deep(svg) {
  flex: none;
  margin-top: 2px;
}
.t-import__status--ok {
  color: var(--color-success, var(--ik-tone-success-fallback));
}
.t-import__status--error {
  color: var(--color-danger, var(--ik-tone-danger-fallback));
}
.t-import__pages {
  border: 1px solid var(--color-border);
  border-radius: 12px;
  background: var(--color-surface-inset);
}
.t-import__tile {
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 9px;
  color: var(--color-brand);
  background: color-mix(in srgb, var(--color-brand) 10%, transparent);
}
.t-import__page {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px 16px;
  min-width: 0;
}
.t-import__copy {
  min-width: 0;
}
.t-import__name {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
  color: var(--color-text-strong);
  font-size: 14px;
  overflow-wrap: anywhere;
}
.t-import__meta {
  margin-top: 2px;
  color: var(--color-text-muted);
  font-size: 12px;
  overflow-wrap: anywhere;
}
.t-import__controls {
  display: flex;
  gap: 8px;
  flex: none;
}
.t-import__note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 12px;
}
.t-import__problems {
  margin: 4px 0 0;
  padding-left: 18px;
}
@media (max-width: 767px) {
  .t-import__page {
    flex-direction: column;
    align-items: stretch;
  }
  .t-import__controls {
    flex-wrap: wrap;
  }
}
</style>
