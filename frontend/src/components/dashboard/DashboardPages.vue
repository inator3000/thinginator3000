<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ActionMenu,
  type ActionMenuOption,
  Icon,
  type PageTab,
  PageTabs,
  useConfirmAction,
  useToast,
} from '@inator/ui-kit/v2'
import { isApiError, requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api, workspaceStore } from '../../api/client'
import type { DashboardCards, DashboardPage, Dashboards } from '../../api/contracts'
import { exported, fileName } from '../../lib/dashboardJson'
import { loadDataFormat } from '../../lib/dataFormat'
import ListNameModal from '../ListNameModal.vue'
import DashboardJsonDialog from './DashboardJsonDialog.vue'

// The dashboard's pages, as dashinator's: the shared ones, a divider, then the
// member's own (a person before them). No strip while there is one page,
// except in Customize, where it carries Add page (a + right after the tabs,
// as a browser's new-tab button: shared, for owners and editors, or just for
// me, for anyone, or imported from YAML or JSON), the open page's Rename,
// Make shared, Edit as text, Export (YAML, or as JSON) and Delete (its ⋮, at
// the row's right end however few the tabs; Export for anyone who sees it,
// the rest for who may change it), then Edit all pages as text and Export
// all pages (anyone: a viewer edits their own pages there), and tabs dragged
// into another order within their group. "As text": YAML when it opens,
// JSON a switch away, so the menu names neither.
const props = defineProps<{
  pages: DashboardPage[]
  customizing: boolean
  canAddShared: boolean
  panelId?: string
  // Waits for the open page's layout saves before Edit as text reads it;
  // false when one failed.
  settle?: () => Promise<boolean>
}>()
const open = defineModel<string | null>({ required: true })
const emit = defineEmits<{
  // The pages as they are after a change made here.
  pages: [pages: DashboardPage[]]
  // They changed meanwhile: read them again.
  stale: []
  // The open page's cards as Edit as text saved them.
  cards: [cards: DashboardCards]
}>()
const toast = useToast()
const confirmAction = useConfirmAction()

const NAME_MAX = 40
const GROUPS = ['shared', 'personal']

const tabs = computed<PageTab[]>(() =>
  props.pages.map((page) => ({
    id: page.id,
    label: page.name,
    group: page.scope,
    ...(page.scope === 'personal' ? { icon: 'profile' as const } : {}),
  })),
)
const current = computed(() => props.pages.find((page) => page.id === open.value) ?? null)
const sharedCount = computed(() => props.pages.filter((page) => page.scope === 'shared').length)

const addOptions = computed<ActionMenuOption[]>(() => [
  ...(props.canAddShared ? [{ label: 'Shared with the workspace', key: 'shared' }] : []),
  { label: 'Just for me', key: 'personal' },
  { type: 'divider' as const, key: 'before-import' },
  { label: 'Import YAML or JSON…', key: 'import' },
])
const ALL_OPTIONS: ActionMenuOption[] = [
  { type: 'divider', key: 'before-all' },
  { label: 'Edit all pages as text', key: 'json-all' },
  { label: 'Export all pages', key: 'export-all' },
  { label: 'Export all pages as JSON', key: 'export-all-json' },
]
const pageOptions = computed<ActionMenuOption[]>(() => [...ownOptions.value, ...ALL_OPTIONS])
const ownOptions = computed<ActionMenuOption[]>(() => {
  const page = current.value
  if (!page) return []
  const exported = [
    { label: 'Export', key: 'export' },
    { label: 'Export as JSON', key: 'export-json' },
  ]
  if (!page.can_edit) return exported
  const lastShared = page.scope === 'shared' && sharedCount.value <= 1
  return [
    { label: 'Rename', key: 'rename' },
    ...(page.scope === 'personal' && props.canAddShared
      ? [{ label: 'Make shared', key: 'share' }]
      : []),
    { label: 'Edit as text', key: 'json' },
    ...exported,
    ...(lastShared
      ? []
      : [
          { type: 'divider' as const, key: 'before-delete' },
          { label: 'Delete page', key: 'delete', tone: 'danger' as const },
        ]),
  ]
})

// The name dialog: a new page of a scope, or the open one renamed.
const naming = ref(false)
const adding = ref<'shared' | 'personal' | null>(null)

function sorted(pages: DashboardPage[]): DashboardPage[] {
  return [
    ...pages.filter((page) => page.scope === 'shared'),
    ...pages.filter((page) => page.scope === 'personal'),
  ]
}

// Edit as text (the open page), Edit all pages (`jsonAll`) or Import (new ones).
const json = ref(false)
const jsonPage = ref<DashboardPage | null>(null)
const jsonAll = ref(false)

function add(scope: string | number) {
  if (scope === 'import') {
    jsonPage.value = null
    jsonAll.value = false
    json.value = true
    return
  }
  adding.value = scope === 'shared' ? 'shared' : 'personal'
  naming.value = true
}

type Format = 'yaml' | 'json'
const MIME: Record<Format, string> = { yaml: 'application/yaml', json: 'application/json' }

/** `value` in `<name>.dashboard.yaml` (or `.json`), written as Edit as text shows it. */
async function download(value: unknown, name: string, format: Format) {
  const { stringifyData } = await loadDataFormat()
  downloadBlob(
    new Blob([stringifyData(value, format)], { type: MIME[format] }),
    fileName(name, format),
  )
}

async function exportPage(page: DashboardPage, format: Format) {
  try {
    await download(await api.dashboardDefinition(page.id), page.name, format)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The page could not be exported'))
  }
}

function saved(body: DashboardCards) {
  emit(
    'pages',
    props.pages.map((one) => (one.id === body.dashboard.id ? body.dashboard : one)),
  )
  emit('cards', body)
}

function imported(made: DashboardPage) {
  emit('pages', sorted([...props.pages, made]))
  open.value = made.id
}

/** Every page the member sees, in `<workspace>.dashboard.yaml` (or `.json`), without ids. */
async function exportAll(format: Format) {
  const workspace = workspaceStore.workspaces.find(
    (one) => String(one.id) === String(workspaceStore.activeWorkspaceId),
  )
  try {
    await download(
      exported(await api.dashboardsDefinition()),
      workspace?.name ?? 'dashboard',
      format,
    )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The pages could not be exported'))
  }
}

// Pages imported (a file of all pages, or one replacing by name): the first new one opens.
function importedAll(body: Dashboards) {
  const known = new Set(props.pages.map((one) => one.id))
  emit('pages', body.dashboards)
  const made = body.dashboards.find((one) => !known.has(one.id))
  // None new: the file replaced pages there, the open one's cards perhaps.
  if (made) open.value = made.id
  else emit('stale')
}

// Edit all pages saved: the pages, and the open one's cards, as they are now
// (the open page may have gone; then the first opens).
function savedAll(body: Dashboards) {
  emit('pages', body.dashboards)
  if (!body.dashboards.some((one) => one.id === open.value))
    open.value = body.dashboards[0]?.id ?? null
  emit('stale')
}

async function saveName(name: string) {
  if (adding.value) {
    const made = await api.createDashboard({ name, scope: adding.value })
    emit('pages', sorted([...props.pages, made]))
    open.value = made.id
    return
  }
  const page = current.value
  if (!page) return
  const renamed = await api.updateDashboard(page.id, { name })
  emit(
    'pages',
    props.pages.map((one) => (one.id === renamed.id ? renamed : one)),
  )
}

async function pageAction(key: string | number) {
  if (key === 'json-all') {
    if (props.settle && !(await props.settle())) return
    jsonPage.value = null
    jsonAll.value = true
    json.value = true
    return
  }
  if (key === 'export-all' || key === 'export-all-json') {
    await exportAll(key === 'export-all' ? 'yaml' : 'json')
    return
  }
  const page = current.value
  if (!page) return
  if (key === 'rename') {
    adding.value = null
    naming.value = true
  } else if (key === 'json') {
    if (props.settle && !(await props.settle())) return
    jsonPage.value = page
    jsonAll.value = false
    json.value = true
  } else if (key === 'export' || key === 'export-json') {
    await exportPage(page, key === 'export' ? 'yaml' : 'json')
  } else if (key === 'share') {
    try {
      const shared = await api.updateDashboard(page.id, { scope: 'shared' })
      emit('pages', sorted(props.pages.map((one) => (one.id === shared.id ? shared : one))))
    } catch (error) {
      toast.error(requestFailureMessage(error, 'The page could not be shared'))
    }
  } else if (key === 'delete') {
    const yes = await confirmAction({
      title: `Delete “${page.name}”?`,
      content:
        page.scope === 'shared'
          ? 'The page and its cards go for everyone in this workspace. The things stay as they are.'
          : 'The page and its cards go. The things stay as they are.',
      confirmLabel: 'Delete',
      tone: 'danger',
    })
    if (!yes) return
    try {
      await api.deleteDashboard(page.id)
      const left = props.pages.filter((one) => one.id !== page.id)
      emit('pages', left)
      open.value = left[0]?.id ?? null
    } catch (error) {
      toast.error(requestFailureMessage(error, 'The page could not be deleted'))
    }
  }
}

async function reorder(group: string | undefined, ids: string[]) {
  // A viewer's shared pages stay where the workspace put them.
  if (group === 'shared' && !props.canAddShared) {
    toast.info('Shared pages are put in order by the workspace’s owners and editors.')
    return
  }
  try {
    emit('pages', (await api.orderDashboards(ids)).dashboards)
  } catch (error) {
    if (isApiError(error) && error.status === 409) {
      toast.error('The pages changed meanwhile: here they are as they are now.')
      emit('stale')
    } else {
      toast.error(requestFailureMessage(error, 'The order could not be saved'))
    }
  }
}
</script>

<template>
  <PageTabs
    v-model="open"
    class="t-pages"
    :tabs="tabs"
    :groups="GROUPS"
    aria-label="Dashboard pages"
    :panel-id="panelId"
    :show-single="customizing"
    :reorderable="customizing"
    @reorder="reorder"
  >
    <template v-if="customizing" #tools>
      <ActionMenu
        :options="addOptions"
        aria-label="Add page"
        title="Add page"
        variant="quiet"
        @select="add"
      >
        <template #icon><Icon name="add" /></template>
      </ActionMenu>
      <ActionMenu
        v-if="pageOptions.length && current"
        class="t-pages__menu"
        :options="pageOptions"
        :aria-label="`${current.name}: page actions`"
        variant="quiet"
        @select="pageAction"
      />
    </template>
  </PageTabs>
  <ListNameModal
    v-model:show="naming"
    :title="
      adding === 'shared'
        ? 'New shared page'
        : adding === 'personal'
          ? 'New page, just for me'
          : 'Rename page'
    "
    :action="adding ? 'Add page' : 'Rename'"
    :initial="adding ? '' : (current?.name ?? '')"
    :maxlength="NAME_MAX"
    failure-text="The page could not be saved"
    :save="saveName"
  />
  <DashboardJsonDialog
    v-model:show="json"
    :page="jsonPage"
    :all="jsonAll"
    :can-add-shared="canAddShared"
    @saved="saved"
    @imported="imported"
    @saved-all="savedAll"
    @imported-all="importedAll"
  />
</template>

<style scoped>
/* The tools fill the row past the strip: the + stays right after the last
   tab, the ⋮ at the row's right end, over the cards' edge.
   ui-kit#281: drop the :deep rule once PageTabs has a hook for the row's end. */
.t-pages :deep(.ik-page-tabs__tools) {
  flex: 1 0 auto;
}
.t-pages__menu {
  margin-left: auto;
}
</style>
