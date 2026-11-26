<script setup lang="ts">
import { computed, h, ref, shallowRef, useTemplateRef, watch } from 'vue'
import {
  Button,
  FormStack,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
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
import { type Plan, type Problem, plan, refused } from '../../lib/dashboardJson'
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
// The server takes JSON: the text is read here, comments dropped. Import is
// DashboardImportDialog.
const props = defineProps<{
  page?: DashboardPage | null
  all?: boolean
  canAddShared: boolean
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{
  saved: [cards: DashboardCards]
  // Edit all pages saved: the pages as they are now.
  savedAll: [dashboards: Dashboards]
}>()
const confirmAction = useConfirmAction()

const FORMAT_NAME = { yaml: 'YAML', json: 'JSON' }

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

const mode = computed(() => (props.all ? 'all' : 'page'))
// Edit as text saves only over what it read: until then there is nothing to save.
const unread = computed(() => (mode.value === 'page' ? !read.value : !readAll.value))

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
const title = computed(() =>
  mode.value === 'all' ? 'Edit all pages as text' : `Edit “${props.page?.name}” as text`,
)
const subtitle = computed(() =>
  mode.value === 'all'
    ? props.canAddShared
      ? 'Every page’s name, order and cards, saved all at once'
      : 'Your own pages, saved all at once; shared pages are read-only for viewers'
    : 'Its name and cards, saved all at once',
)
const hint = computed(() =>
  mode.value === 'all'
    ? 'Pages and cards in their order · no "id": the page of that name, or a new one'
    : 'Cards in their order',
)

watch(show, (shown) => void (shown && open()), { immediate: true })

async function open() {
  failure.value = ''
  problems.value = []
  stale.value = false
  read.value = null
  readAll.value = null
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
 * What a Save of all pages does,
 * shown first when it deletes a page or takes one by its name: true once
 * the member says so. Where a name is not clear the server refuses it, so
 * there is nothing to ask.
 */
async function confirmed(planned: Plan): Promise<boolean> {
  const gone = planned.pages.filter((page) => page.what === 'deleted')
  const by = planned.pages.filter((page) => page.what === 'matched')
  if (planned.unclear || (!gone.length && !by.length)) return true
  const names = (pages: Plan['pages']) => pages.map((page) => `“${page.name}”`)
  const what = {
    matched: 'updated (matched by name)',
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
      ? ['A page without "id" is the page of the same name: its cards become these.']
      : []),
  ]
  return confirmAction({
    title: gone.length
      ? gone.length === 1
        ? `Delete ${names(gone)[0]}?`
        : `Delete ${gone.length} pages?`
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
      : 'Save',
    ...(gone.length ? { tone: 'danger' as const } : {}),
  })
}

// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut({
  active: () => show.value,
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
  let remove: string[] = []
  if (mode.value === 'all') {
    if (!readAll.value) return
    const planned = plan(readAll.value.definition.pages, value)
    if (!(await confirmed(planned))) return
    remove = planned.remove
  }
  saving.value = true
  try {
    if (mode.value === 'all') {
      if (!readAll.value) return
      emit('savedAll', await api.saveDashboardsDefinition(readAll.value, value, remove))
    } else if (props.page) {
      if (!read.value) return
      emit('saved', await api.saveDashboardDefinition(props.page.id, read.value, value))
    }
    show.value = false
  } catch (error) {
    const found = refused(error, value, written)
    if (found) problems.value = found
    else if (isApiError(error) && error.status === 409) stale.value = true
    else if (error instanceof DefinitionTooLarge || (isApiError(error) && error.status === 413))
      failure.value = mode.value === 'all' ? ALL_TOO_LARGE : PAGE_TOO_LARGE
    else failure.value = requestFailureMessage(error, 'Nothing could be saved')
  } finally {
    saving.value = false
  }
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
      <DashboardJsonField
        v-model="text"
        :label="`${mode === 'all' ? 'All pages' : 'Page'} as ${FORMAT_NAME[format]}`"
        :hint="hint"
        :language="format"
        :switchable="!syntax"
        @update:language="switchFormat"
      />
      <p v-if="format === 'yaml'" class="t-json__note">
        Comments (#) are not kept: Save keeps the data, not the text.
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
          Save
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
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
