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
import { api } from '../../api/client'
import type { DashboardCards, DashboardPage } from '../../api/contracts'
import ListNameModal from '../ListNameModal.vue'
import DashboardJsonDialog from './DashboardJsonDialog.vue'

// The dashboard's pages, as dashinator's: the shared ones, a divider, then the
// member's own (a person before them). No strip while there is one page,
// except in Customize, where it carries Add page (a + right after the tabs,
// as a browser's new-tab button: shared, for owners and editors, or just for
// me, for anyone, or imported from JSON), the open page's Rename, Make
// shared, Edit JSON, Export and Delete (its ⋮, at the row's right end however
// few the tabs; Export for anyone who sees it, the rest for who may change
// it), and tabs dragged into another order within their group.
const props = defineProps<{
  pages: DashboardPage[]
  customizing: boolean
  canAddShared: boolean
  panelId?: string
  // Saves what Customize changed on the open page before Edit JSON reads it;
  // false when it could not.
  settle?: () => Promise<boolean>
}>()
const open = defineModel<string | null>({ required: true })
const emit = defineEmits<{
  // The pages as they are after a change made here.
  pages: [pages: DashboardPage[]]
  // They changed meanwhile: read them again.
  stale: []
  // The open page's cards as Edit JSON saved them.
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
  { label: 'Import from JSON…', key: 'import' },
])
const pageOptions = computed<ActionMenuOption[]>(() => {
  const page = current.value
  if (!page) return []
  const exported = { label: 'Export', key: 'export' }
  if (!page.can_edit) return [exported]
  const lastShared = page.scope === 'shared' && sharedCount.value <= 1
  return [
    { label: 'Rename', key: 'rename' },
    ...(page.scope === 'personal' && props.canAddShared
      ? [{ label: 'Make shared', key: 'share' }]
      : []),
    { label: 'Edit JSON', key: 'json' },
    exported,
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

// Edit JSON (the open page) or Import (a new one).
const json = ref(false)
const jsonPage = ref<DashboardPage | null>(null)

function add(scope: string | number) {
  if (scope === 'import') {
    jsonPage.value = null
    json.value = true
    return
  }
  adding.value = scope === 'shared' ? 'shared' : 'personal'
  naming.value = true
}

/** "Garage & tools" → "Garage & tools.dashboard.json"; what a file name may not hold, a dash. */
function fileName(name: string) {
  // biome-ignore lint/suspicious/noControlCharactersInRegex: control characters are what it removes
  const safe = name.replace(/[\u0000-\u001f/\\:*?"<>|]+/g, '-').trim()
  return `${safe || 'dashboard'}.dashboard.json`
}

async function exportPage(page: DashboardPage) {
  try {
    const definition = await api.dashboardDefinition(page.id)
    const body = `${JSON.stringify(definition, null, 2)}\n`
    downloadBlob(new Blob([body], { type: 'application/json' }), fileName(page.name))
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
  const page = current.value
  if (!page) return
  if (key === 'rename') {
    adding.value = null
    naming.value = true
  } else if (key === 'json') {
    if (props.settle && !(await props.settle())) return
    jsonPage.value = page
    json.value = true
  } else if (key === 'export') {
    await exportPage(page)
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
          ? 'The page and its cards go for everyone in this workspace. The Things stay as they are.'
          : 'The page and its cards go. The Things stay as they are.',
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
    :can-add-shared="canAddShared"
    @saved="saved"
    @imported="imported"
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
