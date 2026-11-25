<script setup lang="ts">
import { computed, h, ref, shallowRef, useTemplateRef, watch } from 'vue'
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
import { api, DefinitionTooLarge, type DefinitionRead } from '../../api/client'
import type {
  DashboardCards,
  DashboardDefinition,
  DashboardPage,
  Dashboards,
  DashboardsDefinition,
} from '../../api/contracts'
import {
  type Plan,
  type Problem,
  asAllPages,
  isAllPages,
  plan,
  refused,
} from '../../lib/dashboardJson'
import { loadDataFormat } from '../../lib/dataFormat'
import DashboardJsonField from './DashboardJsonField.vue'
import { useSaveShortcut } from '../../lib/saveShortcut'

// A page as text, or all of them, in YAML (JSON a switch away). Edit as text
// (`page` given): the open page's name and cards. Edit all pages (`all`):
// every page the member may change
// (an owner's or editor's shared pages and their own; a viewer's own), their
// names, order and cards; a page without an id is the page of its name
// (and scope) when only one is, else added; one left out is deleted. Before
// a Save that deletes a page or takes one by its name, the member is shown
// what it does. Either is saved all at once, or nothing when the server
// finds a problem, each named under the editor with its page and card.
// Import (neither): a page's file, or a file of all pages, YAML or JSON,
// becomes new pages, or replaces the pages of the same name (none is
// deleted). The server takes JSON: the text is read here, comments dropped.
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

const PLACEHOLDER = {
  yaml: 'name: Garage\ncards: …\n\nor all pages:\npages: …',
  json: '{ "name": "Garage", "cards": [ … ] }\nor all pages: { "pages": [ … ] }',
}
const FORMAT_NAME = { yaml: 'YAML', json: 'JSON' }

const SCOPES = [
  { value: 'shared', label: 'Shared' },
  { value: 'personal', label: 'Just for me' },
]
const ALL_SCOPES = [
  { value: 'file', label: 'As in the file' },
  { value: 'personal', label: 'All just for me' },
]
const SAME_NAME = [
  { value: 'add', label: 'Add as new pages' },
  { value: 'replace', label: 'Replace them' },
]

const text = ref('')
const loaded = ref('')
// The text's format: YAML when the dialog opens, JSON at the switch (the
// text converted), or as a file read is written.
const format = ref<'yaml' | 'json'>('yaml')
// The kit's reader and writer of the text, loaded as the dialog opens.
const codec = shallowRef<Awaited<ReturnType<typeof loadDataFormat>> | null>(null)
// What the editor was given: Save overwrites only that.
const read = ref<DefinitionRead<DashboardDefinition> | null>(null)
const readAll = ref<DefinitionRead<DashboardsDefinition> | null>(null)
const stale = ref(false)
const loading = ref(false)
const saving = ref(false)
const failure = ref('')
const problems = ref<Problem[]>([])
const scope = ref<'shared' | 'personal'>('personal')
const allScope = ref<'file' | 'personal'>('file')
const sameName = ref<'add' | 'replace'>('add')
const picker = ref<HTMLInputElement | null>(null)

const mode = computed(() => (props.all ? 'all' : props.page ? 'page' : 'import'))
const editing = computed(() => mode.value !== 'import')
// Edit as text saves only over what it read: until then there is nothing to save.
const unread = computed(
  () => (mode.value === 'page' && !read.value) || (mode.value === 'all' && !readAll.value),
)

const parsed = computed(() =>
  codec.value ? codec.value.parseData(text.value, format.value) : { problem: '' },
)
const syntax = computed(() => ('problem' in parsed.value ? parsed.value.problem : ''))
// YAML hands text that starts as JSON does to JSON's reader: a problem
// there is JSON's, and is titled so.
const syntaxOf = computed(() => {
  if (format.value !== 'yaml' || !syntax.value || !codec.value) return FORMAT_NAME[format.value]
  const json = codec.value.parseData(text.value, 'json')
  return 'problem' in json && json.problem === syntax.value ? 'JSON' : 'YAML'
})
// An import of a file of all pages: new pages each in the file's scope, or all one's own.
const importsAll = computed(
  () => mode.value === 'import' && 'value' in parsed.value && isAllPages(parsed.value.value),
)

const title = computed(() =>
  mode.value === 'all'
    ? 'Edit all pages as text'
    : mode.value === 'page'
      ? `Edit “${props.page?.name}” as text`
      : 'Import YAML or JSON',
)
const subtitle = computed(() =>
  mode.value === 'all'
    ? props.canAddShared
      ? 'Every page’s name, order and cards, saved all at once'
      : 'Your own pages, saved all at once; shared pages are read-only for viewers'
    : mode.value === 'page'
      ? 'Its name and cards, saved all at once'
      : 'A page or all pages, from a .dashboard.yaml or .json file, or pasted',
)
const hint = computed(() =>
  mode.value === 'all'
    ? 'Pages and cards in their order · no "id": the page of that name, or a new one'
    : mode.value === 'page'
      ? 'Cards in their order'
      : 'A page, or all pages',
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
  sameName.value = 'add'
  format.value = 'yaml'
  text.value = ''
  loaded.value = ''
  loading.value = true
  try {
    codec.value = await loadDataFormat()
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The editor could not be loaded')
    loading.value = false
    return
  }
  if (!editing.value) {
    loading.value = false
    return
  }
  const { stringifyData } = codec.value
  try {
    if (mode.value === 'all') {
      readAll.value = await api.editDashboardsDefinition()
      text.value = stringifyData(readAll.value.definition, format.value)
    } else if (props.page) {
      read.value = await api.editDashboardDefinition(props.page.id)
      text.value = stringifyData(read.value.definition, format.value)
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

/**
 * The switch moved: the text written as `next`, the same data. Unchanged
 * text stays unchanged (nothing to discard); edits stay edits. The switch
 * is off while the text does not read.
 */
function switchFormat(next: 'yaml' | 'json') {
  if (!codec.value || next === format.value) return
  const converted = codec.value.convertData(text.value, format.value, next)
  if (!('text' in converted)) return
  if (text.value === loaded.value) loaded.value = converted.text
  text.value = converted.text
  format.value = next
}

// Above what one Save takes (pages and cards near every limit): what is
// saved instead.
const ALL_TOO_LARGE =
  'These pages are too large to save in one go: edit a page at a time, with Edit as text on its page'
const PAGE_TOO_LARGE = 'This page is too large to save: move some of its cards to another page'

const SCOPE_LABEL: Record<string, string> = { shared: 'shared', personal: 'just for me' }

/**
 * What a Save of all pages, or an import replacing pages by name, does,
 * shown first when it deletes a page or takes one by its name: true once
 * the member says so. Where a name is not clear the server refuses it, so
 * there is nothing to ask.
 */
async function confirmed(planned: Plan, importing: boolean): Promise<boolean> {
  const gone = planned.pages.filter((page) => page.what === 'deleted')
  const by = planned.pages.filter((page) => page.what === 'matched')
  if (planned.unclear || (!gone.length && !by.length)) return true
  const names = (pages: Plan['pages']) => pages.map((page) => `“${page.name}”`)
  const what = {
    matched: importing ? 'replaced (same name)' : 'updated (matched by name)',
    new: 'new',
    deleted: 'deleted',
  }
  const said = [
    ...(gone.length
      ? [
          `Saving deletes ${gone.length === 1 ? 'this page and its' : 'these pages and their'} cards. The Things stay as they are.`,
        ]
      : []),
    ...(by.length
      ? [
          importing
            ? 'A page of the same name takes the file’s cards in place of its own, where it is.'
            : 'A page without "id" is the page of the same name: its cards become these.',
        ]
      : []),
  ]
  return confirmAction({
    title: gone.length
      ? gone.length === 1
        ? `Delete ${names(gone)[0]}?`
        : `Delete ${gone.length} pages?`
      : importing
        ? by.length === 1
          ? `Replace ${names(by)[0]}?`
          : `Replace ${by.length} pages?`
        : by.length === 1
          ? `Update ${names(by)[0]} by its name?`
          : `Update ${by.length} pages by their names?`,
    content: [...said, ...planned.pages.map((page) => `${page.name} · ${what[page.what]}`)].join(
      ' ',
    ),
    body: () => [
      ...said.map((line) => h('p', line)),
      h(
        'ul',
        { 'aria-label': 'Pages' },
        planned.pages.map((page) =>
          h('li', [
            h('strong', page.name),
            ` · ${SCOPE_LABEL[page.scope] ?? page.scope} · ${what[page.what]}`,
          ]),
        ),
      ),
      ...(gone.some((page) => page.scope === 'shared')
        ? [h('p', 'A shared page goes for everyone in this workspace.')]
        : []),
    ],
    confirmLabel: gone.length
      ? gone.length === 1
        ? 'Delete and save'
        : `Delete ${gone.length} and save`
      : importing
        ? 'Replace and import'
        : 'Save',
    ...(gone.length ? { tone: 'danger' as const } : {}),
  })
}

/** An import replacing pages by name: the file as all pages, and whether the member says so. */
async function replacing(value: unknown): Promise<unknown | null> {
  const file = importsAll.value ? value : asAllPages(value, scope.value)
  const held = (await api.dashboardsDefinition(true)).pages
  const planned = plan(held, file, {
    ids: false,
    deletes: false,
    scope: importsAll.value && allScope.value === 'personal' ? 'personal' : undefined,
  })
  return (await confirmed(planned, true)) ? file : null
}

// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut({
  active: () => show.value && editing.value,
  ready: () => text.value !== loaded.value,
  save: () => save(),
  within: () => saveButton.value,
})

async function save() {
  const result = parsed.value
  if (!('value' in result) || saving.value || !codec.value) return
  const value = result.value
  // The text as sent: where a problem's line is.
  const written = { text: text.value, value, locate: codec.value.locateKey }
  failure.value = ''
  problems.value = []
  // What the server is given, its problems found in it: a page's file
  // replacing by name goes as a file of that one page.
  let sent = value
  let remove: string[] = []
  if (mode.value === 'all') {
    if (!readAll.value) return
    const planned = plan(readAll.value.definition.pages, value)
    if (!(await confirmed(planned, false))) return
    remove = planned.remove
  } else if (mode.value === 'import' && sameName.value === 'replace') {
    try {
      const file = await replacing(value)
      if (file === null) return
      sent = file
    } catch (error) {
      failure.value = requestFailureMessage(error, 'Nothing could be imported')
      return
    }
  }
  saving.value = true
  try {
    if (mode.value === 'all') {
      if (!readAll.value) return
      emit('savedAll', await api.saveDashboardsDefinition(readAll.value, value, remove))
    } else if (props.page) {
      if (!read.value) return
      emit('saved', await api.saveDashboardDefinition(props.page.id, read.value, value))
    } else if (sameName.value === 'replace') {
      emit(
        'importedAll',
        await api.importDashboards({
          scope: importsAll.value ? allScope.value : 'file',
          mode: 'replace',
          definition: sent,
        }),
      )
    } else if (isAllPages(value)) {
      emit(
        'importedAll',
        await api.importDashboards({ scope: allScope.value, mode: 'add', definition: value }),
      )
    } else {
      emit('imported', await api.importDashboard({ scope: scope.value, definition: value }))
    }
    show.value = false
  } catch (error) {
    const found = refused(error, sent, written)
    if (found) problems.value = found
    else if (isApiError(error) && error.status === 409) stale.value = true
    else if (error instanceof DefinitionTooLarge || (isApiError(error) && error.status === 413))
      failure.value = mode.value === 'all' ? ALL_TOO_LARGE : PAGE_TOO_LARGE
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
  if (!file || !codec.value) return
  // A JSON file (an older export) opens laid out as JSON; any other as it
  // is, as YAML (its comments shown, though not imported), a problem
  // reading it said under it. A file that does not read is JSON when it is
  // named .json, or when YAML hands it to JSON's reader (it starts as JSON
  // does), so its problem is said as JSON's; else, an empty file too, it is
  // YAML's.
  const raw = await file.text()
  const json = codec.value.parseData(raw, 'json')
  if ('value' in json) {
    format.value = 'json'
    text.value = codec.value.stringifyData(json.value, 'json')
  } else {
    const yaml = codec.value.parseData(raw, 'yaml')
    const asJson = 'problem' in yaml && yaml.problem !== '' && yaml.problem === json.problem
    format.value = /\.json$/i.test(file.name) || asJson ? 'json' : 'yaml'
    text.value = raw
  }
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
      <Field v-if="!editing" label="Pages of the same name">
        <SegmentedPicker
          v-model="sameName"
          :options="SAME_NAME"
          aria-label="Pages of the same name"
          fit="equal"
        />
      </Field>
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
        :label="`${mode === 'all' ? 'All pages' : 'Page'} as ${FORMAT_NAME[format]}`"
        :hint="hint"
        :placeholder="editing ? '' : PLACEHOLDER[format]"
        :language="format"
        :switchable="!syntax"
        @update:language="switchFormat"
      >
        <template v-if="!editing" #tools>
          <input
            ref="picker"
            type="file"
            accept=".yaml,.yml,.json,application/yaml,application/x-yaml,text/yaml,text/x-yaml,application/json,text/plain"
            class="t-json-file"
            aria-label="Dashboard file"
            @change="readFile"
          >
          <Button size="small" variant="soft" @click="picker?.click()">Choose file…</Button>
        </template>
      </DashboardJsonField>
      <p v-if="format === 'yaml'" class="t-json__note">
        Comments (#) are not kept: {{ editing ? 'Save' : 'Import' }} keeps the data, not the text.
      </p>
      <InlineNotice
        v-if="syntax"
        tone="error"
        role="alert"
        :title="`Not ${syntaxOf}`"
        :message="syntax"
      />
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
          ref="saveButton"
          v-bind="saveKeys"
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
.t-json__note {
  margin: -6px 0 0;
  color: var(--color-text-muted);
  font-size: 12px;
}
.t-json__problems {
  margin: 4px 0 0;
  padding-left: 18px;
}
</style>
