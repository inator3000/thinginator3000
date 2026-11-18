<script setup lang="ts">
import { computed, h, ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
  SegmentedPicker,
  requestFailureMessage,
  useConfirmAction,
} from '@inator/ui-kit/v2'
import { isApiError } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type {
  DashboardCards,
  DashboardDefinition,
  DashboardPage,
  Dashboards,
  DashboardsDefinition,
} from '../../api/contracts'
import {
  type Problem,
  isAllPages,
  leftOut,
  parseJson,
  pretty,
  refused,
} from '../../lib/dashboardJson'
import DashboardJsonField from './DashboardJsonField.vue'

// A page as JSON, or all of them. Edit JSON (`page` given): the open page's
// name and cards. Edit all pages (`all`): every page the member may change
// (an owner's or editor's shared pages and their own; a viewer's own), their
// names, order and cards, a page added where it has no id, one left out
// deleted once the member confirms it. Either is saved all at once, or
// nothing when the server finds a problem, each named under the editor with
// its page and card. Import (neither): a page's file, or a file of all
// pages, becomes new pages; no page there is changed.
const props = defineProps<{
  page?: DashboardPage | null
  all?: boolean
  canAddShared: boolean
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{
  saved: [cards: DashboardCards]
  imported: [page: DashboardPage]
  // Edit all pages saved, or a file of all pages imported: the pages as they are now.
  savedAll: [dashboards: Dashboards]
  importedAll: [dashboards: Dashboards]
}>()
const confirmAction = useConfirmAction()

const PLACEHOLDER =
  '{ "version": 2, "name": "Garage", "cards": [ … ] }\nor all pages: { "version": 2, "pages": [ … ] }'

const SCOPES = [
  { value: 'shared', label: 'Shared' },
  { value: 'personal', label: 'Just for me' },
]
const ALL_SCOPES = [
  { value: 'file', label: 'As in the file' },
  { value: 'personal', label: 'All just for me' },
]

const text = ref('')
const loaded = ref('')
// What the editor was given: Save overwrites only that.
const read = ref<DashboardDefinition | null>(null)
const readAll = ref<DashboardsDefinition | null>(null)
const stale = ref(false)
const loading = ref(false)
const saving = ref(false)
const failure = ref('')
const problems = ref<Problem[]>([])
const scope = ref<'shared' | 'personal'>('personal')
const allScope = ref<'file' | 'personal'>('file')
const picker = ref<HTMLInputElement | null>(null)

const mode = computed(() => (props.all ? 'all' : props.page ? 'page' : 'import'))
const editing = computed(() => mode.value !== 'import')
// Edit JSON saves only over what it read: until then there is nothing to save.
const unread = computed(
  () => (mode.value === 'page' && !read.value) || (mode.value === 'all' && !readAll.value),
)

const parsed = computed(() => parseJson(text.value))
const syntax = computed(() => ('problem' in parsed.value ? parsed.value.problem : ''))
// An import of a file of all pages: new pages each in the file's scope, or all one's own.
const importsAll = computed(
  () => mode.value === 'import' && 'value' in parsed.value && isAllPages(parsed.value.value),
)

const title = computed(() =>
  mode.value === 'all'
    ? 'Edit all pages as JSON'
    : mode.value === 'page'
      ? `Edit “${props.page?.name}” as JSON`
      : 'Import from JSON',
)
const subtitle = computed(() =>
  mode.value === 'all'
    ? props.canAddShared
      ? 'Every page’s name, order and cards, saved all at once'
      : 'Your own pages, saved all at once; shared pages are read-only for viewers'
    : mode.value === 'page'
      ? 'Its name and cards, saved all at once'
      : 'A page or all pages, from a .dashboard.json file or pasted; they become new pages',
)
const hint = computed(() =>
  mode.value === 'all'
    ? 'version 2 · pages and cards in their order · no "id": a new page'
    : mode.value === 'page'
      ? 'version 2 · cards in their order'
      : 'version 2 · a page, or all pages',
)

watch(show, (shown) => void (shown && open()), { immediate: true })

async function open() {
  failure.value = ''
  problems.value = []
  stale.value = false
  read.value = null
  readAll.value = null
  scope.value = props.canAddShared ? 'shared' : 'personal'
  allScope.value = props.canAddShared ? 'file' : 'personal'
  text.value = ''
  loaded.value = ''
  if (!editing.value) return
  loading.value = true
  try {
    if (mode.value === 'all') {
      readAll.value = await api.dashboardsDefinition(true)
      text.value = pretty(readAll.value)
    } else if (props.page) {
      read.value = await api.dashboardDefinition(props.page.id)
      text.value = pretty(read.value)
    }
    loaded.value = text.value
  } catch (error) {
    failure.value = requestFailureMessage(
      error,
      mode.value === 'all' ? 'The pages could not be read' : 'The page could not be read',
    )
  } finally {
    loading.value = false
  }
}

/** Edit all pages' Save deletes the pages left out: only once the member says so. */
async function confirmedDeletes(value: unknown): Promise<string[] | null> {
  if (!readAll.value) return null
  const gone = leftOut(readAll.value, value)
  if (!gone.length) return []
  const names = gone.map((page) => `“${page.name}”`)
  const shared = gone.some((page) => page.scope === 'shared')
  const yes = await confirmAction({
    title: gone.length === 1 ? `Delete ${names[0]}?` : `Delete ${gone.length} pages?`,
    content: `Saving deletes ${names.join(', ')} and their cards. The Things stay as they are.`,
    body: () => [
      h(
        'p',
        `Saving deletes ${gone.length === 1 ? 'this page and its' : 'these pages and their'} cards. The Things stay as they are.`,
      ),
      h(
        'ul',
        { 'aria-label': 'Pages to delete' },
        gone.map((page) =>
          h('li', [
            h('strong', page.name),
            page.scope === 'shared' ? ' · shared' : ' · just for me',
          ]),
        ),
      ),
      ...(shared ? [h('p', 'A shared page goes for everyone in this workspace.')] : []),
    ],
    confirmLabel: gone.length === 1 ? 'Delete and save' : `Delete ${gone.length} and save`,
    tone: 'danger',
  })
  return yes ? gone.map((page) => page.id).filter((id): id is string => Boolean(id)) : null
}

async function save() {
  const result = parsed.value
  if (!('value' in result) || saving.value) return
  const value = result.value
  failure.value = ''
  problems.value = []
  let remove: string[] = []
  if (mode.value === 'all') {
    const confirmed = await confirmedDeletes(value)
    if (!confirmed) return
    remove = confirmed
  }
  saving.value = true
  try {
    if (mode.value === 'all') {
      if (!readAll.value) return
      emit('savedAll', await api.saveDashboardsDefinition(readAll.value, value, remove))
    } else if (props.page) {
      if (!read.value) return
      emit('saved', await api.saveDashboardDefinition(props.page.id, read.value, value))
    } else if (isAllPages(value)) {
      emit('importedAll', await api.importDashboards({ scope: allScope.value, definition: value }))
    } else {
      emit('imported', await api.importDashboard({ scope: scope.value, definition: value }))
    }
    show.value = false
  } catch (error) {
    const found = refused(error, value)
    if (found) problems.value = found
    else if (isApiError(error) && error.status === 409) stale.value = true
    else
      failure.value = requestFailureMessage(
        error,
        mode.value === 'import' ? 'Nothing could be imported' : 'Nothing could be saved',
      )
  } finally {
    saving.value = false
  }
}

async function readFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  // A file opens laid out, as Edit JSON shows a page; one that is not JSON
  // as it is, its problem said under it.
  const raw = await file.text()
  const found = parseJson(raw)
  text.value = 'value' in found ? pretty(found.value) : raw
  problems.value = []
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="title"
    :subtitle="subtitle"
    size="wide"
    :busy="saving"
    :dirty="text !== loaded"
  >
    <Loading v-if="loading" label="Loading…" />
    <FormStack v-else>
      <template v-if="!editing && canAddShared">
        <Field v-if="importsAll" label="New pages">
          <SegmentedPicker
            v-model="allScope"
            :options="ALL_SCOPES"
            aria-label="New pages"
            fit="equal"
          />
        </Field>
        <Field v-else label="New page">
          <SegmentedPicker v-model="scope" :options="SCOPES" aria-label="New page" fit="equal" />
        </Field>
      </template>
      <DashboardJsonField
        v-model="text"
        :label="mode === 'all' ? 'All pages as JSON' : 'Page as JSON'"
        :hint="hint"
        :placeholder="editing ? '' : PLACEHOLDER"
      >
        <template v-if="!editing" #tools>
          <input
            ref="picker"
            type="file"
            accept=".json,application/json"
            class="t-json-file"
            aria-label="Dashboard file"
            @change="readFile"
          >
          <Button size="small" variant="soft" @click="picker?.click()">Choose file…</Button>
        </template>
      </DashboardJsonField>
      <InlineNotice v-if="syntax" tone="error" role="alert" title="Not JSON" :message="syntax" />
      <InlineNotice
        v-if="problems.length"
        tone="error"
        role="alert"
        :title="problems.length === 1 ? 'One problem, nothing saved' : `${problems.length} problems, nothing saved`"
      >
        <ul class="t-json__problems" aria-label="Problems">
          <li v-for="(one, index) in problems" :key="index">
            <strong>{{ one.at }}</strong>: {{ one.message }}
          </li>
        </ul>
      </InlineNotice>
      <InlineNotice
        v-if="stale"
        tone="error"
        role="alert"
        :title="mode === 'all' ? 'The pages changed, nothing saved' : 'The page changed, nothing saved'"
        :message="
          mode === 'all'
            ? 'Someone changed a page after they were opened here. Reload them to edit the pages as they are now; the edits here are dropped.'
            : 'Someone changed it after it was opened here. Reload it to edit the page as it is now; the edits here are dropped.'
        "
      >
        <template #actions>
          <Button size="small" variant="soft" @click="open">Reload</Button>
        </template>
      </InlineNotice>
      <InlineNotice v-if="failure" tone="error" role="alert" :message="failure">
        <template v-if="unread" #actions>
          <Button size="small" variant="soft" @click="open">Reload</Button>
        </template>
      </InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="saving" @click="requestClose">Cancel</Button>
        <Button
          variant="primary"
          :disabled="loading || stale || unread || !('value' in parsed)"
          :loading="saving"
          @click="save"
        >
          {{ editing ? 'Save' : 'Import' }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-json-file {
  display: none;
}
.t-json__problems {
  margin: 4px 0 0;
  padding-left: 18px;
}
</style>
