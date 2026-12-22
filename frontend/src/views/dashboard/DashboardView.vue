<script setup lang="ts">
import {
  type ComponentPublicInstance,
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  useId,
  useTemplateRef,
  watch,
} from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import {
  Button,
  Card,
  createLatestRequestGate,
  DashboardHeader,
  EmptyState,
  Icon,
  LoadFailure,
  Loading,
  PageAction,
  PageShell,
  type ReorderPlace,
  todayKey,
  useConfirmAction,
  useReorderLists,
  useToast,
} from '@inator3000/ui-kit/v2'
import { isApiError, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import type {
  Dashboard,
  DashboardCard,
  DashboardCards,
  DashboardPage,
  Thing,
} from '../../api/contracts'
import DashboardCardDialog from '../../components/dashboard/DashboardCardDialog.vue'
import DashboardChartDialog from '../../components/dashboard/DashboardChartDialog.vue'
import DashboardGroupDialog from '../../components/dashboard/DashboardGroupDialog.vue'
import DashboardPages from '../../components/dashboard/DashboardPages.vue'
import DashboardSlot from '../../components/dashboard/DashboardSlot.vue'
import ImportModal from '../../components/ImportModal.vue'
import NoThingsYet from '../../components/NoThingsYet.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import { refreshMaintenanceSummary } from '../../lib/maintenanceSummary'
import { createSerialSaves } from '../../lib/serialSaves'
import {
  type Band,
  bands,
  cardTitle,
  type Column,
  defaultCards,
  layoutBody,
  MAX_CARDS,
  moveAcross,
  moveInto,
  type Placed,
  placed,
  step,
} from '../../lib/dashboard'
import { useAuthStore } from '../../stores/auth'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const toast = useToast()
const confirmAction = useConfirmAction()

const board = ref<Dashboard | null>(null)
// The member's pages (shared, then their own) and whether they may add shared ones.
const pages = ref<DashboardPage[]>([])
const canAddShared = ref(false)
// The page shown (`?page=`, else the one opened last, else the first) and its cards in order, hidden ones too.
const dashboardId = ref<string | null>(null)
const cards = ref<DashboardCard[]>(defaultCards())
// Where the server has the open page's cards: the page goes back to it when a layout save fails.
let confirmed: Placed[] = []
const layoutEditable = ref(false)
const loading = ref(true)
const failure = ref('')
const adding = ref(false)

// Whether the cards could not be read: the page is then the built-in one.
const fallback = ref(false)
// Why: the pages or their cards failed to load. Said above the built-in
// page, with Try again: without it the member's own pages and Customize
// were simply gone.
const cardsFailure = ref('')
const retrying = ref(false)

// The latest page asked for wins: an answer for a page the member has left
// (←/→ along the strip opens one per key) is dropped, its failure too.
const cardsGate = createLatestRequestGate()

/** The page's cards, unless another page was asked for meanwhile (false). */
async function readCards(id: string): Promise<boolean> {
  const request = cardsGate.start()
  try {
    const body = await api.dashboardCards(id, { query: { today: todayKey() } })
    if (!request.isCurrent()) return false
    cards.value = body.cards
    confirmed = body.cards.map(placed)
    layoutEditable.value = body.can_edit
    return true
  } catch (error) {
    if (!request.isCurrent()) return false
    throw error
  }
}

function useBuiltin() {
  fallback.value = true
  cards.value = defaultCards(board.value)
  layoutEditable.value = false
}

// Gone from the screen (the workspace was switched as it opened): the pages
// that answer then are the other workspace's, and none of theirs is asked for.
let gone = false
onBeforeUnmount(() => {
  gone = true
})

async function loadCards() {
  fallback.value = false
  cardsFailure.value = ''
  try {
    const found = await api.dashboards()
    if (gone) return
    pages.value = found.dashboards
    canAddShared.value = found.can_add_shared
    const known = (id: unknown) =>
      typeof id === 'string' && found.dashboards.some((one) => one.id === id) ? id : null
    const id =
      known(dashboardId.value) ??
      known(route.query.page) ??
      found.last_id ??
      found.dashboards[0]?.id ??
      null
    dashboardId.value = id
    if (!id) {
      useBuiltin()
      return
    }
    await readCards(id)
  } catch {
    // Without its cards the dashboard is the built-in one, and cannot be customized until they load.
    useBuiltin()
    cardsFailure.value =
      'Your dashboard pages could not be loaded: this is the built-in page until they are.'
  }
}

async function retryCards() {
  retrying.value = true
  try {
    await loadCards()
    if (fallback.value) cards.value = defaultCards(board.value)
  } finally {
    retrying.value = false
  }
}

// A quick Done on "Maintenance due": the board and the nav's badge read again.
function maintenanceChanged() {
  void load()
  void refreshMaintenanceSummary()
}

async function load() {
  failure.value = ''
  try {
    // Overdue and days left count on the page's calendar (the account's zone, else the browser's), like each row's chip.
    const [summary] = await Promise.all([api.dashboard(todayKey()), loadCards()])
    board.value = summary
    if (fallback.value) cards.value = defaultCards(summary)
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The dashboard could not be loaded')
  } finally {
    loading.value = false
  }
}

function added(thing: Thing) {
  void router.push(`/things/${thing.id}`)
}

async function retry() {
  loading.value = true
  await load()
}

onMounted(load)
// Settings opens over this page: a warranty window saved there changes which
// warranties the card lists (0 days after the end: no ended one at all).
const settings = useSettingsStore()
// A viewer adds no Thing from here; the dashboard says whether its cards may change.
const canEdit = settings.canEdit()
// Only an owner imports a file into the workspace.
const owner = settings.isOwner()
const importing = ref(false)
// Customize is every member's: a viewer adds pages of their own there, and
// edits the cards of those; the cards of a page they may not change stay as they are.
const canCustomize = computed(() => !fallback.value && dashboardId.value !== null)
watch(
  () => settings.warrantyWindowsSaved,
  () => void load(),
)

// --- Customize: the pages' tools, and on a page the member may change
// every card's place (order, column, span, hidden), each change saved at once.
const customize = ref(false)
const customizing = computed(() => customize.value && layoutEditable.value)
const editingCard = ref<DashboardCard | null>(null)
const cardDialog = ref(false)
const groupDialog = ref(false)
const chartDialog = ref(false)

const byKey = computed(() => new Map(cards.value.map((card) => [card.key, card])))
// Every card's place on the open page, as the page shows it.
const places = computed(() => cards.value.map(placed))

/** Whether a card has anything to show on the page: Maintenance due, nothing due, has none. */
function hasContent(card: DashboardCard): boolean {
  const result = card.result
  if (card.aggregate !== 'due' || !result || result.error) return true
  return Boolean(result.entries?.length)
}

const empty = computed(() => !board.value?.things && !board.value?.places)
/** Whether the page shows the card. An empty workspace sees only how to start: no tiles of zeros. */
function onPage(card: DashboardCard): boolean {
  return hasContent(card) && !empty.value
}
// Customize lays out every shown card, empty ones too, as the page will once there is something.
const items = computed<Placed[]>(() =>
  customizing.value
    ? places.value.filter((item) => !item.hidden)
    : cards.value.filter((card) => !card.hidden && onPage(card)).map(placed),
)
const laid = computed<Band[]>(() => bands(items.value))
const hiddenCards = computed(() => cards.value.filter((card) => card.hidden))
const cardCount = computed(() => cards.value.length)

// Two columns from 1024px: the wide one for tiles and rows of Things, the
// narrow one beside it for totals and short lists; a card across the row
// closes the two and opens a new pair below it. A phone reads each band's
// wide column, then its narrow one. In Customize an empty place across the
// row stands above the first band and below the last where those are
// columns, so a card can be dragged across the row there too. A page with
// no two columns at all (each card across the row, or none) shows an empty
// pair below its last card instead, so a card can always be dragged into a
// wide or narrow column; left empty, it saves nothing.
const spare = computed(
  () => customizing.value && !laid.value.some((band) => band.kind === 'columns'),
)
const shownBands = computed<Band[]>(() =>
  spare.value ? [...laid.value, { kind: 'columns', wide: [], narrow: [] }] : laid.value,
)
type Edge = 'top' | 'bottom'
type Lane = { band: number; column: Column | null; keys: string[]; edge?: Edge }
const edges = computed(() => {
  const first = laid.value[0]
  const last = laid.value.at(-1)
  return {
    top: customizing.value && first?.kind === 'columns',
    bottom: customizing.value && last?.kind === 'columns',
  }
})
// The columns are listed first: a card held past the page's edge (a wide one
// held by its handle over the narrow column) is as near a column as the
// places across the row there, and the kit gives it to the first list.
const lanes = computed<Lane[]>(() => {
  const all: Lane[] = [
    ...(edges.value.top ? [{ band: -1, column: null, keys: [], edge: 'top' as const }] : []),
    ...shownBands.value.flatMap((band, at): Lane[] =>
      band.kind === 'row'
        ? [{ band: at, column: null, keys: [band.key] }]
        : [
            { band: at, column: 'wide', keys: band.wide },
            { band: at, column: 'narrow', keys: band.narrow },
          ],
    ),
    ...(edges.value.bottom
      ? [{ band: laid.value.length, column: null, keys: [], edge: 'bottom' as const }]
      : []),
  ]
  return [...all.filter((lane) => lane.column), ...all.filter((lane) => !lane.column)]
})
function laneOf(band: number, column: Column | null): number {
  return lanes.value.findIndex((lane) => lane.band === band && lane.column === column)
}
function edgeLane(edge: Edge): number {
  return lanes.value.findIndex((lane) => lane.edge === edge)
}
const containers = ref<(HTMLElement | null)[]>([])
function setContainer(lane: number, el: unknown) {
  containers.value[lane] = el instanceof HTMLElement ? el : null
}

// The pressed button goes: the focus follows to the one that takes its place.
const doneButton = useTemplateRef<ComponentPublicInstance | null>('doneButton')
const customizeButton = useTemplateRef<ComponentPublicInstance | null>('customizeButton')
async function focusOn(button: typeof doneButton) {
  await nextTick()
  ;(button.value?.$el as HTMLElement | undefined)?.focus()
}
function startCustomizing() {
  customize.value = true
  void focusOn(doneButton)
}

// Every change in Customize is saved as it is made: Done only leaves it.
function done() {
  customize.value = false
  void focusOn(customizeButton)
}

/** The open page's cards in the places `layout` gives them. */
function arranged(layout: readonly Placed[]): DashboardCard[] {
  return layout.flatMap((item) => {
    const card = byKey.value.get(item.key)
    return card ? [{ ...card, ...item }] : []
  })
}

// The member is leaving the dashboard: a refusal then only says the layout
// was not saved; nothing is read again.
let leaving = false

/** The layout `body` saved for the page `id`; false, and the page put back, when it could not be. */
async function sendLayout(id: string, body: ReturnType<typeof layoutBody>): Promise<boolean> {
  try {
    const saved = await api.saveDashboardLayout(id, body)
    // Only the places: the page shows them already, and what each card shows
    // stays as read for the page's day (the answer is the server's).
    if (id === dashboardId.value) confirmed = saved.cards.map(placed)
    return true
  } catch (error) {
    // The changes after this one build on it: they go too.
    layoutSaves.drop(id)
    const here = id === dashboardId.value
    if (here) cards.value = arranged(confirmed)
    if (isApiError(error) && error.status === 409) {
      if (leaving || !here) {
        toast.error('Someone changed the dashboard meanwhile: the layout was not saved.')
      } else {
        toast.error('Someone changed the dashboard meanwhile: here it is as it is now.')
        await loadCards()
      }
    } else {
      toast.error(requestFailureMessage(error, 'The layout could not be saved'))
    }
    return false
  }
}
// One save at a time, in order: two quick drags end in the second's order.
const layoutSaves = createSerialSaves(sendLayout)
const saving = layoutSaves.busy

/** The open page laid out as `next`: on the screen at once, and saved; a card let go where it was saves nothing. */
function relayout(next: Placed[]) {
  const id = dashboardId.value
  const body = layoutBody(next)
  if (!id || JSON.stringify(body) === JSON.stringify(layoutBody(places.value))) return
  cards.value = arranged(next)
  layoutSaves.save(id, body)
}

// Edit as text reads the open page once its layout saves are done; false when one failed.
const layoutSaved = () => layoutSaves.idle()

// Leaving the dashboard waits for a layout save on its way, so none is lost;
// a failure says so and the way goes on.
onBeforeRouteLeave(async () => {
  if (!saving.value) return
  leaving = true
  await layoutSaves.idle()
})
// Closing the tab with a save on its way: the browser asks first.
function holdUnload(event: BeforeUnloadEvent) {
  if (saving.value) event.preventDefault()
}
onMounted(() => window.addEventListener('beforeunload', holdUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', holdUnload))

// Edit as text saved the open page whole: its cards as they are now.
function applyCards(body: DashboardCards) {
  if (body.dashboard.id !== dashboardId.value) return
  cards.value = body.cards
  confirmed = body.cards.map(placed)
  layoutEditable.value = body.can_edit
}

// Another page, once the open page's layout saves are done (it reads as
// saved when the member comes back); in Customize, Customize goes on there.
// The link says which page (`?page=`), and it opens first next time.
async function openPage(id: string | null) {
  if (!id || id === dashboardId.value) return
  await layoutSaves.idle()
  dashboardId.value = id
  void router.replace({ query: { ...route.query, page: id } })
  try {
    if (!(await readCards(id))) return
  } catch (error) {
    cards.value = []
    confirmed = []
    layoutEditable.value = false
    toast.error(requestFailureMessage(error, 'The page could not be loaded'))
    return
  }
  // Only the page that stayed open is remembered.
  api.rememberDashboard(id).catch(() => undefined)
}

function patchCard(key: string, change: Partial<Placed>) {
  relayout(places.value.map((item) => (item.key === key ? { ...item, ...change } : item)))
}

function toggleHidden(card: DashboardCard) {
  const item = places.value.find((one) => one.key === card.key)
  if (item) patchCard(card.key, { hidden: !item.hidden })
}

// Drag by the handle (between the columns too, on a phone as well), or the
// arrows on it, or the buttons: ↑ ↓ along the page, ← → to the other column.
const hintId = useId()
const reorder = useReorderLists({
  containers: () => lanes.value.map((_, at) => containers.value[at] ?? null),
  enabled: () => customizing.value,
  handle: '.ik-reorder-handle',
  // Every card goes anywhere: into a column it is one of the column's cards,
  // dropped beside a card across the row (or on an empty place across the
  // row) it goes across the row there.
  label: (place) => {
    const key = lanes.value[place.list]?.keys[place.index]
    const card = key ? byKey.value.get(key) : undefined
    return card ? cardTitle(card) : 'Card'
  },
  listLabel: (list) => {
    const column = lanes.value[list]?.column
    return column === 'narrow' ? 'Narrow column' : column ? 'Wide column' : 'Across the row'
  },
  onMove: (from: ReorderPlace, to: ReorderPlace) => {
    const source = lanes.value[from.list]
    const target = lanes.value[to.list]
    const key = source?.keys[from.index]
    if (!key || !target) return
    if (!target.column) {
      // Above the page's first card, below its last, or beside the card across the row.
      const shown = items.value
      const beside =
        target.edge === 'top'
          ? shown[0]?.key
          : target.edge === 'bottom'
            ? shown.at(-1)?.key
            : target.keys[0]
      const after = target.edge ? target.edge === 'bottom' : to.index > 0
      if (beside) relayout(moveAcross(places.value, key, beside, after))
      return
    }
    const band = shownBands.value[target.band]
    if (!band || band.kind !== 'columns') return
    if (spare.value && target.band === laid.value.length) {
      // The empty pair below the last card: after that card, in this column.
      const last = items.value.at(-1)?.key
      const below = last ? moveAcross(places.value, key, last, true) : places.value
      relayout(moveInto(below, key, [], target.column, 0))
      return
    }
    relayout(moveInto(places.value, key, [...band.wide, ...band.narrow], target.column, to.index))
  },
})

// How far the page closes up where a card is dragged out of its list while
// another list takes it: its row, as tall as it is; in a column the card and
// the gap after it (a column left with no card leaves the page's flow).
const held = ref(0)
watch(
  () => reorder.dragging.value,
  (place) => {
    const list = place ? containers.value[place.list] : null
    if (!place || !list) {
      held.value = 0
      return
    }
    if (!lanes.value[place.list]?.column) {
      held.value = list.getBoundingClientRect().height
      return
    }
    const items = list.querySelectorAll<HTMLElement>('[data-reorder-index]')
    const gap = parseFloat(getComputedStyle(list).rowGap) || 0
    held.value = (items[place.index]?.getBoundingClientRect().height ?? 0) + gap
  },
)

/**
 * Keep the focus on the control that moved the card, in its new place if it
 * changed slot; where that control can go no further now, on the one that
 * goes back (up for down), else the card's first usable control.
 */
function refocus(key: string, control: HTMLElement | undefined) {
  const name = control?.dataset.control
  if (!name) return
  const back: Record<string, string> = { up: 'down', down: 'up' }
  void nextTick(() => {
    const slot = [...document.querySelectorAll<HTMLElement>('[data-card]')].find(
      (el) => el.dataset.card === key,
    )
    const controls = [...(slot?.querySelectorAll<HTMLButtonElement>('[data-control]') ?? [])]
    const named = (one: string | undefined) =>
      controls.find((el) => el.dataset.control === one && !el.disabled)
    ;(named(name) ?? named(back[name]) ?? controls.find((el) => !el.disabled))?.focus()
  })
}
function moveStep(card: DashboardCard, by: -1 | 1, event?: Event) {
  const next = step(places.value, card.key, by)
  if (next) relayout(next)
  refocus(card.key, event?.currentTarget as HTMLElement | undefined)
}
function canStep(card: DashboardCard, by: -1 | 1) {
  return customizing.value && step(places.value, card.key, by) !== null
}
function switchColumn(card: DashboardCard, event?: Event) {
  const item = places.value.find((one) => one.key === card.key)
  if (!item || item.span === 'row') return
  patchCard(card.key, { column: item.column === 'wide' ? 'narrow' : 'wide' })
  refocus(card.key, event?.currentTarget as HTMLElement | undefined)
}
function toggleSpan(card: DashboardCard, event?: Event) {
  const item = places.value.find((one) => one.key === card.key)
  if (!item) return
  patchCard(card.key, { span: item.span === 'row' ? 'column' : 'row' })
  refocus(card.key, event?.currentTarget as HTMLElement | undefined)
}
function onHandleKey(event: KeyboardEvent, card: DashboardCard) {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  const by = event.key === 'ArrowUp' ? -1 : event.key === 'ArrowDown' ? 1 : 0
  if (by) {
    event.preventDefault()
    moveStep(card, by, event)
    return
  }
  const item = places.value.find((one) => one.key === card.key)
  const toWide = event.key === 'ArrowLeft' && item?.column === 'narrow'
  const toNarrow = event.key === 'ArrowRight' && item?.column === 'wide'
  if (toWide || toNarrow) {
    event.preventDefault()
    switchColumn(card, event)
  }
}

function addCard() {
  editingCard.value = null
  cardDialog.value = true
}
// "Add card" offers a search card, a group or a chart: the dialog switched to.
function addInstead(kind: 'search' | 'group' | 'chart') {
  editingCard.value = null
  cardDialog.value = kind === 'search'
  groupDialog.value = kind === 'group'
  chartDialog.value = kind === 'chart'
}
function editCard(card: DashboardCard) {
  editingCard.value = card
  if (card.kind === 'group') groupDialog.value = true
  else if (card.kind === 'chart') chartDialog.value = true
  else cardDialog.value = true
}
function cardSaved(saved: DashboardCard) {
  if (byKey.value.has(saved.key)) {
    cards.value = cards.value.map((card) =>
      card.key === saved.key ? { ...saved, hidden: card.hidden } : card,
    )
    return
  }
  cards.value = [...cards.value, saved]
  confirmed = [...confirmed, placed(saved)]
}
// A card comes or goes once the layout saves on their way are done: the
// server takes a layout only with the cards it has.
async function duplicateCard(card: DashboardCard) {
  if (!card.id) return
  const openPageId = dashboardId.value
  await layoutSaves.idle()
  try {
    const copy = await api.duplicateDashboardCard(card.id)
    // Right after the original, as the server put it.
    const after = <T extends { key: string }>(list: T[], item: T) => {
      const next = [...list]
      next.splice(next.findIndex((one) => one.key === card.key) + 1, 0, item)
      return next
    }
    // Another page may be open by now: the copy is on the one it was made on.
    if (openPageId === dashboardId.value) {
      cards.value = after(cards.value, copy)
      confirmed = after(confirmed, placed(copy))
    }
    toast.success(`A copy of ${cardTitle(card)} is on the dashboard`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The card could not be copied'))
  }
}
// Remove deletes the card on the server, a group's tiles and searches with
// it: asked first, as deleting a page is. Hide is the way that comes back.
async function removeCard(card: DashboardCard) {
  if (!card.id) return
  const openPageId = dashboardId.value
  const shared = pages.value.find((page) => page.id === dashboardId.value)?.scope === 'shared'
  const yes = await confirmAction({
    title: `Remove “${cardTitle(card)}”?`,
    content: `The card goes from this page${shared ? ' for everyone in this workspace' : ''}${
      card.kind === 'group' ? ', its tiles with it' : ''
    }. Hide keeps it, out of sight. The Things stay as they are.`,
    confirmLabel: 'Remove',
    tone: 'danger',
  })
  if (!yes) return
  await layoutSaves.idle()
  try {
    await api.deleteDashboardCard(card.id)
    if (openPageId === dashboardId.value) {
      cards.value = cards.value.filter((item) => item.key !== card.key)
      confirmed = confirmed.filter((item) => item.key !== card.key)
    }
    toast.success(`${cardTitle(card)} is off the dashboard`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The card could not be removed'))
  }
}
</script>

<template>
  <PageShell>
    <DashboardHeader :username="auth.user?.username ?? ''">
      <template v-if="canEdit || canCustomize" #actions>
        <!-- Entering Customize moves no button from under the pointer: Done
             where Customize was, Add card where Add thing was. Everything in
             Customize saves at once, the cards' places too: Done only leaves
             it. A viewer has no Add thing, so Customize stood last: Done
             goes last for them. -->
        <template v-if="customize">
          <Button v-if="canEdit" ref="doneButton" variant="primary" @click="done">Done</Button>
          <PageAction
            v-if="customizing"
            label="Add card"
            :disabled="cardCount >= MAX_CARDS"
            @click="addCard"
          >
            <template #icon><Icon name="add" /></template>
          </PageAction>
          <Button v-if="!canEdit" ref="doneButton" variant="primary" @click="done">Done</Button>
        </template>
        <template v-else>
          <!-- The sliders alone, unframed, at every width: the greeting keeps the
               header's width; the browser's own tooltip names it. -->
          <Button
            v-if="canCustomize"
            ref="customizeButton"
            :loading="saving"
            icon-only
            variant="quiet"
            shape="round"
            aria-label="Customize dashboard"
            title="Customize dashboard"
            @click="startCustomizing"
          >
            <template #icon><Icon name="options" :size="14" /></template>
          </Button>
          <PageAction v-if="canEdit" label="Add thing" @click="adding = true">
            <template #icon><Icon name="add" /></template>
          </PageAction>
        </template>
      </template>
    </DashboardHeader>
    <DashboardPages
      v-if="pages.length && !fallback"
      :model-value="dashboardId"
      :pages="pages"
      :customizing="customize"
      :can-add-shared="canAddShared"
      @update:model-value="openPage"
      :settle="layoutSaved"
      @pages="(next) => (pages = next)"
      @stale="loadCards"
      @cards="applyCards"
    />
    <div class="t-stack" :style="held ? { '--t-dash-held': `${held}px` } : undefined">
      <LoadFailure v-if="failure" :message="failure" @retry="retry" />
      <LoadFailure
        v-else-if="cardsFailure && !loading"
        :message="cardsFailure"
        :retrying="retrying"
        @retry="retryCards"
      />
      <Loading v-if="loading" label="Loading…" />
      <template v-else-if="board">
        <div
          v-if="edges.top"
          :ref="(el) => setContainer(edgeLane('top'), el)"
          class="t-dash-edge"
          data-row-drop="top"
        >
          <p class="t-dash-drop">Across the row: drag a card here</p>
        </div>
        <template
          v-for="(band, at) in shownBands"
          :key="band.kind === 'row' ? band.key : `band-${at}`"
        >
          <div
            v-if="band.kind === 'row'"
            :ref="(el) => setContainer(laneOf(at, null), el)"
            class="t-dash-row"
          >
            <DashboardSlot
              v-for="card in [byKey.get(band.key)].filter((one) => !!one) as DashboardCard[]"
              :key="card.key"
              v-bind="customizing ? reorder.item(0) : {}"
              :card="card"
              :can-edit="canEdit"
              :can-change="layoutEditable"
              :customizing="customizing"
              wide
              :can-up="canStep(card, -1)"
              :can-down="canStep(card, 1)"
              :hint-id="hintId"
              @step="(by, event) => moveStep(card, by, event)"
              @column="(event) => switchColumn(card, event)"
              @span="(event) => toggleSpan(card, event)"
              @handle-key="(event) => onHandleKey(event, card)"
              @edit="editCard(card)"
              @duplicate="duplicateCard(card)"
              @remove="removeCard(card)"
              @hide="toggleHidden(card)"
              @changed="maintenanceChanged"
            />
          </div>
          <div v-else class="t-cols">
            <div
              v-for="column in ['wide', 'narrow'] as const"
              v-show="band[column].length || customizing"
              :key="column"
              :ref="(el) => setContainer(laneOf(at, column), el)"
              class="t-stack t-dash-column"
              :data-column="column"
            >
              <DashboardSlot
                v-for="(card, index) in band[column].flatMap((key) => byKey.get(key) ?? [])"
                :key="card.key"
                v-bind="customizing ? reorder.item(index) : {}"
                :card="card"
                :can-edit="canEdit"
                :can-change="layoutEditable"
                :customizing="customizing"
                :wide="false"
                :can-up="canStep(card, -1)"
                :can-down="canStep(card, 1)"
                :hint-id="hintId"
                @step="(by, event) => moveStep(card, by, event)"
                @column="(event) => switchColumn(card, event)"
                @span="(event) => toggleSpan(card, event)"
                @handle-key="(event) => onHandleKey(event, card)"
                @edit="editCard(card)"
                @duplicate="duplicateCard(card)"
                @remove="removeCard(card)"
                @hide="toggleHidden(card)"
                @changed="maintenanceChanged"
              />
              <p v-if="customizing && !band[column].length" class="t-dash-drop">
                {{ column === 'wide' ? 'Wide column' : 'Narrow column' }}: drag a card here
              </p>
            </div>
          </div>
        </template>
        <div
          v-if="edges.bottom"
          :ref="(el) => setContainer(edgeLane('bottom'), el)"
          class="t-dash-edge"
          data-row-drop="bottom"
        >
          <p class="t-dash-drop">Across the row: drag a card here</p>
        </div>
        <Card v-if="!cards.length && !customizing && !empty">
          <EmptyState
            title="No cards on this page yet"
            :description="
              layoutEditable
                ? 'Customize, then Add card: a search, a group of tiles or a chart.'
                : 'Its cards are added by the workspace\'s owners and editors.'
            "
          />
        </Card>
        <Card v-if="empty && !customizing">
          <NoThingsYet
            :can-add="canEdit"
            :can-import="owner"
            @add="adding = true"
            @import="importing = true"
          />
        </Card>
        <section v-if="customizing" class="t-dash-hidden" aria-label="Hidden cards">
          <p class="t-dash-hidden__label">Hidden cards</p>
          <p v-if="!hiddenCards.length" class="t-empty">None: every card shows.</p>
          <div v-else class="t-dash-hidden__list">
            <Button
              v-for="card in hiddenCards"
              :key="card.key"
              size="small"
              :aria-label="`Show ${cardTitle(card)}`"
              @click="toggleHidden(card)"
            >
              <template #icon><Icon name="show" /></template>
              {{ cardTitle(card) }}
            </Button>
          </div>
        </section>
        <span :id="hintId" class="t-dash-spoken"
          >Drag into a column or across the row, or press the up or down arrow, to move the card;
          left or right to the other column.</span
        >
      </template>
    </div>
    <ThingFormModal v-model:show="adding" @saved="added" @added-another="load" @imported="load" />
    <ImportModal v-if="owner" v-model:show="importing" @imported="load" />
    <DashboardCardDialog
      v-model:show="cardDialog"
      :card="editingCard"
      :dashboard-id="dashboardId"
      @saved="cardSaved"
      @switch="addInstead"
    />
    <DashboardGroupDialog
      v-model:show="groupDialog"
      :card="editingCard"
      :dashboard-id="dashboardId"
      @saved="cardSaved"
      @switch="addInstead"
    />
    <DashboardChartDialog
      v-model:show="chartDialog"
      :card="editingCard"
      :dashboard-id="dashboardId"
      @saved="cardSaved"
      @switch="addInstead"
    />
  </PageShell>
</template>

<style scoped>
/* A column's cards one under another; the kit's slot (the column's ::after) is drawn in it. */
.t-dash-column,
.t-dash-row,
.t-dash-edge {
  position: relative;
  min-width: 0;
}
/* A card across the row, and the places across the row, lay out as a column
   would: the kit makes room for a card by the gap they say. */
.t-dash-row,
.t-dash-edge {
  display: grid;
  row-gap: var(--ik-card-step);
}
/* The narrow column keeps the right-hand track (the t-cols breakpoint, styles/things.css)
   when the wide one is empty and hidden, as Customize shows it; stacked, nothing is left above it. */
@media (min-width: 1024px) {
  .t-dash-column[data-column='narrow'] {
    grid-column: 2;
  }
}
.t-dash-drop {
  display: grid;
  place-items: center;
  min-height: 64px;
  margin: 0;
  border: 1px dashed var(--color-border);
  border-radius: 14px;
  color: var(--color-text-muted);
  font-size: 13px;
}
/* Across the row: the empty place above or below the columns is as low as it
   can be; one taking a dragged card grows to its slot and leaves just that. */
.t-dash-edge .t-dash-drop {
  min-height: 44px;
}
.t-dash-edge.ik-reorder-active {
  min-height: var(--ik-reorder-slot-height);
}
.t-dash-edge.ik-reorder-active .t-dash-drop {
  display: none;
}
/* A card dragged out of its list, while another list takes it: the list
   stays where it was, as tall as it was (held over it again, the card goes
   back), and what is below comes up over the card's place, so the page
   grows by just the slot where the card will land. (The kit keeps the place
   open: a column's own cards fill it, but a card across the row is a list
   of its own, and a column ends lower than the cards it has left.) */
.t-dash-row:not(.ik-reorder-active):has(> .ik-reorder-source),
.t-dash-column:not(.ik-reorder-active):has(> .ik-reorder-source) {
  align-self: start;
  margin-bottom: calc(-1 * var(--t-dash-held, 0px));
}
/* A column whose only card is dragged out leaves the columns' grid, which
   would keep a gap for its empty track (stacked, two gaps one after the
   other); it comes back when the card is held over it again. */
.t-dash-column:not(.ik-reorder-active):has(> .ik-reorder-source:only-child) {
  position: absolute;
}
/* A grid row is never less than nothing: the gap after the row goes on what follows. */
.t-dash-row:not(.ik-reorder-active):has(> .ik-reorder-source) + * {
  margin-top: calc(-1 * var(--ik-card-step));
}
/* A column taking a card from another list makes room for its slot, as a
   card across the row does below; an empty one is just the slot. */
.t-dash-column.ik-reorder-active:not(:has(> .ik-reorder-source)) {
  padding-bottom: calc(var(--ik-reorder-slot-height) + var(--ik-card-step));
}
.t-dash-column.ik-reorder-active:has(> .t-dash-drop) {
  padding-bottom: 0;
  min-height: var(--ik-reorder-slot-height);
}
.t-dash-column.ik-reorder-active > .t-dash-drop {
  display: none;
}
/* A card across the row taking a card beside it makes room for its slot, as a column does. */
.t-dash-row.ik-reorder-active:not(:has(.ik-reorder-source)) {
  padding-bottom: calc(var(--ik-reorder-slot-height) + var(--ik-card-step));
}
.t-dash-hidden {
  display: grid;
  gap: 8px;
}
.t-dash-hidden__label {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.t-dash-hidden__list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.t-dash-spoken {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
