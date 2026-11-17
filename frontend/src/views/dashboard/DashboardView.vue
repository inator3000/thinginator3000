<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useId, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  Card,
  DashboardHeader,
  EmptyState,
  Icon,
  InlineNotice,
  Loading,
  localDateKey,
  PageAction,
  PageShell,
  useReorder,
  useToast,
} from '@inator/ui-kit/v2'
import { isApiError, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { Dashboard, DashboardCard, PlaceSummary, Thing } from '../../api/contracts'
import DashboardBuiltinCard from '../../components/dashboard/DashboardBuiltinCard.vue'
import DashboardCardDialog from '../../components/dashboard/DashboardCardDialog.vue'
import DashboardListCard from '../../components/dashboard/DashboardListCard.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import { refreshMaintenanceSummary } from '../../lib/maintenanceSummary'
import {
  cardTitle,
  column,
  defaultCards,
  layoutBody,
  MAX_LIST_CARDS,
  moveWithin,
} from '../../lib/dashboard'
import { useAuthStore } from '../../stores/auth'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const router = useRouter()
const auth = useAuthStore()
const toast = useToast()

const board = ref<Dashboard | null>(null)
const places = ref<PlaceSummary[]>([])
// The workspace's layout: every card in its order, hidden ones too.
const cards = ref<DashboardCard[]>(defaultCards())
const layoutEditable = ref(false)
const loading = ref(true)
const failure = ref('')
const adding = ref(false)

async function loadCards() {
  try {
    const body = await api.dashboardCards()
    cards.value = body.cards
    layoutEditable.value = body.can_edit
  } catch {
    // Without its layout the dashboard is the built-in one, and cannot be customized now.
    cards.value = defaultCards()
    layoutEditable.value = false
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
    // Overdue and days left count on the browser's calendar, like each row's chip.
    const [summary, top] = await Promise.all([
      api.dashboard(localDateKey()),
      api.places(),
      loadCards(),
    ])
    board.value = summary
    places.value = top.items
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The dashboard could not be loaded')
  } finally {
    loading.value = false
  }
}

function added(thing: Thing) {
  void router.push(`/things/${thing.id}`)
}

onMounted(load)
// Settings opens over this page: a warranty window saved there changes which
// warranties the card lists (0 days after the end: no ended one at all).
const settings = useSettingsStore()
// A viewer of the workspace adds nothing from here, and sees the shared layout as it is.
const canEdit = settings.canEdit()
const canCustomize = computed(() => canEdit && layoutEditable.value)
watch(
  () => settings.warrantyWindowsSaved,
  () => void load(),
)

// Two columns from 1024px, as the page always had: the wide one for tiles
// and rows of Things, the narrow one beside it for totals and short lists.
const wideQuery = typeof window !== 'undefined' ? window.matchMedia?.('(min-width: 1024px)') : null
const wide = ref(Boolean(wideQuery?.matches))
function onWide(event: MediaQueryListEvent) {
  wide.value = event.matches
}
wideQuery?.addEventListener?.('change', onWide)
onBeforeUnmount(() => wideQuery?.removeEventListener?.('change', onWide))

// --- Customize: a draft of the order and the hidden cards, saved on Done.
const customizing = ref(false)
const draftOrder = ref<string[]>([])
const draftHidden = ref(new Set<string>())
const saving = ref(false)
const editingCard = ref<DashboardCard | null>(null)
const cardDialog = ref(false)

const byKey = computed(() => new Map(cards.value.map((card) => [card.key, card])))
const order = computed(() =>
  customizing.value ? draftOrder.value : cards.value.map((card) => card.key),
)
const hidden = computed(() =>
  customizing.value
    ? draftHidden.value
    : new Set(cards.value.filter((card) => card.hidden).map((card) => card.key)),
)

/** Whether a built-in card has anything to show on the page. */
function hasContent(card: DashboardCard): boolean {
  const summary = board.value
  if (card.kind !== 'builtin' || !summary) return true
  if (card.builtin_key === 'paid') return summary.paid_by_currency.length > 0
  if (card.builtin_key === 'maintenance_due') return summary.maintenance_due.length > 0
  return true
}

const empty = computed(() => !board.value?.things && !board.value?.places)
/** Whether the page shows the card. An empty workspace sees its counts and how to start, as before. */
function onPage(card: DashboardCard): boolean {
  return hasContent(card) && (!empty.value || card.builtin_key === 'counts')
}
const visible = computed(() =>
  order.value.filter((key) => !hidden.value.has(key)).flatMap((key) => byKey.value.get(key) ?? []),
)
// Customize shows every card.
const shown = computed(() => (customizing.value ? visible.value : visible.value.filter(onPage)))
// The counts run across both columns while they come first on the page, as
// they always did, and in Customize too: a card there is as wide as on the
// page, though an empty card Customize shows comes before them. An empty
// workspace's page has only the counts; Customize lays the cards out as the
// page will once there is something, so a move there moves them.
const topCard = computed(() => {
  const first = visible.value.find(customizing.value ? hasContent : onPage)
  return wide.value && first?.builtin_key === 'counts' ? first : null
})
// A phone stacks the two columns, the wide one first: the page reads as the
// desktop does, left column then right, and a card keeps its column's place.
// The top card belongs to the main column's order, above its cards.
const mainGroup = computed(() => shown.value.filter((card) => column(card) === 'main'))
const mainCards = computed(() => mainGroup.value.filter((card) => card !== topCard.value))
const sideCards = computed(() => shown.value.filter((card) => column(card) === 'side'))
const hiddenCards = computed(() =>
  draftOrder.value
    .filter((key) => draftHidden.value.has(key))
    .flatMap((key) => byKey.value.get(key) ?? []),
)
const listCardCount = computed(() => cards.value.filter((card) => card.kind === 'list').length)

function startCustomizing() {
  draftOrder.value = cards.value.map((card) => card.key)
  draftHidden.value = new Set(cards.value.filter((card) => card.hidden).map((card) => card.key))
  customizing.value = true
}

function cancelCustomizing() {
  customizing.value = false
}

async function done() {
  if (saving.value) return
  const before = cards.value
  const body = layoutBody(draftOrder.value, draftHidden.value)
  // At once on the page; put back if the server refuses it.
  cards.value = body.order.flatMap((key) => {
    const card = byKey.value.get(key)
    return card ? [{ ...card, hidden: draftHidden.value.has(key) }] : []
  })
  customizing.value = false
  saving.value = true
  try {
    cards.value = (await api.saveDashboardLayout(body)).cards
  } catch (error) {
    cards.value = before
    if (isApiError(error) && error.status === 409) {
      toast.error('Someone changed the dashboard meanwhile: here it is as it is now.')
      await loadCards()
    } else {
      toast.error(requestFailureMessage(error, 'The layout could not be saved'))
    }
  } finally {
    saving.value = false
  }
}

function toggleHidden(card: DashboardCard) {
  const next = new Set(draftHidden.value)
  if (next.has(card.key)) next.delete(card.key)
  else next.add(card.key)
  draftHidden.value = next
}

// Drag by the handle, or ↑ ↓ on it, or the Move buttons: a card moves among
// those of its column (on a phone too), the others keep their places.
const hintId = useId()
const mainEl = ref<HTMLElement | null>(null)
const sideEl = ref<HTMLElement | null>(null)
function reorderOf(list: () => DashboardCard[], container: typeof mainEl) {
  return useReorder({
    container,
    enabled: () => customizing.value,
    handle: '.ik-reorder-handle',
    label: (index) => {
      const card = list()[index]
      return card ? cardTitle(card) : 'Card'
    },
    onMove: (from, to) => {
      const group = list().map((card) => card.key)
      draftOrder.value = moveWithin(draftOrder.value, group, from, to)
    },
  })
}
function setColumn(side: boolean, el: unknown) {
  const target = side ? sideEl : mainEl
  target.value = el instanceof HTMLElement ? el : null
}
const mainReorder = reorderOf(() => mainCards.value, mainEl)
const sideReorder = reorderOf(() => sideCards.value, sideEl)

function move(card: DashboardCard, by: -1 | 1, event?: Event) {
  const inMain = mainGroup.value.includes(card)
  const list = inMain ? mainGroup.value : sideCards.value
  const index = list.indexOf(card)
  const to = index + by
  if (index < 0 || to < 0 || to >= list.length) return
  const handle = event?.currentTarget as HTMLElement | undefined
  const top = inMain ? topCard.value : null
  if (top && (card === top || list[to] === top)) {
    // Into or out of the top row, which is not one of the column's items.
    draftOrder.value = moveWithin(
      draftOrder.value,
      list.map((one) => one.key),
      index,
      to,
    )
  } else {
    // The column's items are the group without the top card.
    const at = top ? list.indexOf(top) : -1
    const offset = (i: number) => (at >= 0 && i > at ? i - 1 : i)
    ;(inMain ? mainReorder : sideReorder).move(offset(index), offset(to))
  }
  if (handle) void nextTick(() => refocus(card, handle))
}

/** Keep the focus on the control that moved the card, in its new place if it changed slot. */
function refocus(card: DashboardCard, handle: HTMLElement) {
  if (handle.isConnected) return handle.focus()
  const slot = [...document.querySelectorAll<HTMLElement>('[data-card]')].find(
    (el) => el.dataset.card === card.key,
  )
  const controls = [
    ...(slot?.querySelectorAll<HTMLButtonElement>('.t-dash-slot__bar button') ?? []),
  ]
  const same = controls.find(
    (el) => el.getAttribute('aria-label') === handle.getAttribute('aria-label'),
  )
  ;(same && !same.disabled ? same : controls.find((el) => !el.disabled))?.focus()
}

function onHandleKey(event: KeyboardEvent, card: DashboardCard) {
  const by = event.key === 'ArrowUp' ? -1 : event.key === 'ArrowDown' ? 1 : 0
  if (!by || event.ctrlKey || event.metaKey || event.shiftKey) return
  event.preventDefault()
  move(card, by, event)
}

function canMove(card: DashboardCard, by: -1 | 1) {
  const list = mainGroup.value.includes(card) ? mainGroup.value : sideCards.value
  const to = list.indexOf(card) + by
  return to >= 0 && to < list.length
}

function addCard() {
  editingCard.value = null
  cardDialog.value = true
}

function editCard(card: DashboardCard) {
  editingCard.value = card
  cardDialog.value = true
}

function cardSaved(saved: DashboardCard) {
  const at = cards.value.findIndex((card) => card.key === saved.key)
  if (at >= 0) {
    cards.value = cards.value.map((card) =>
      card.key === saved.key ? { ...saved, hidden: card.hidden } : card,
    )
    return
  }
  cards.value = [...cards.value, saved]
  if (customizing.value) draftOrder.value = [...draftOrder.value, saved.key]
}

async function removeCard(card: DashboardCard) {
  if (!card.id) return
  try {
    await api.deleteDashboardCard(card.id)
    cards.value = cards.value.filter((item) => item.key !== card.key)
    draftOrder.value = draftOrder.value.filter((key) => key !== card.key)
    toast.success(`${cardTitle(card)} is off the dashboard`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The card could not be removed'))
  }
}
</script>

<template>
  <PageShell>
    <DashboardHeader :username="auth.user?.username ?? ''">
      <template v-if="canEdit" #actions>
        <template v-if="customizing">
          <PageAction label="Add card" :disabled="listCardCount >= MAX_LIST_CARDS" @click="addCard">
            <template #icon><Icon name="add" /></template>
          </PageAction>
          <Button @click="cancelCustomizing">Cancel</Button>
          <Button variant="primary" @click="done">Done</Button>
        </template>
        <template v-else>
          <!-- The pencil alone, unframed, at every width: the greeting keeps the
               header's width; the browser's own tooltip names it. -->
          <Button
            v-if="canCustomize"
            :loading="saving"
            icon-only
            variant="quiet"
            shape="round"
            aria-label="Customize dashboard"
            title="Customize dashboard"
            @click="startCustomizing"
          >
            <template #icon><Icon name="edit" :size="14" /></template>
          </Button>
          <PageAction label="Add thing" @click="adding = true">
            <template #icon><Icon name="add" /></template>
          </PageAction>
        </template>
      </template>
    </DashboardHeader>

    <div class="t-stack">
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <Loading v-if="loading" label="Loading…" />

      <template v-else-if="board">
        <div
          v-if="topCard"
          class="t-dash-slot"
          data-card="counts"
          :class="{ 't-dash-slot--editing': customizing }"
        >
          <!-- Across both columns: moved by its buttons, as no column holds it to drag it in. -->
          <div v-if="customizing" class="t-dash-slot__bar">
            <span class="t-dash-slot__title t-line">{{ cardTitle(topCard) }}</span>
            <span class="t-dash-slot__tools">
              <Button
                size="small"
                variant="quiet"
                icon-only
                disabled
                :aria-label="`Move ${cardTitle(topCard)} up`"
                ><template #icon><Icon name="up" :size="16" /></template></Button
              >
              <Button
                size="small"
                variant="quiet"
                icon-only
                :disabled="!canMove(topCard, 1)"
                :aria-label="`Move ${cardTitle(topCard)} down`"
                @click="move(topCard, 1, $event)"
                ><template #icon><Icon name="down" :size="16" /></template></Button
              >
              <Button
                size="small"
                variant="quiet"
                icon-only
                :aria-label="`Hide ${cardTitle(topCard)}`"
                @click="toggleHidden(topCard)"
                ><template #icon><Icon name="hide" :size="16" /></template></Button
              >
            </span>
          </div>
          <div class="t-dash-slot__body" :inert="customizing || undefined">
            <DashboardBuiltinCard
              card-key="counts"
              :board="board"
              :places="places"
              :can-edit="canEdit"
              :customizing="customizing"
            />
          </div>
        </div>

        <Card v-if="empty && !customizing">
          <EmptyState
            title="No things yet"
            description="Start with a place (Garage, Office) and put things inside it, or add a thing on its own."
          />
        </Card>

        <div v-else class="t-cols" :class="{ 't-cols--single': !sideCards.length }">
          <div
            v-for="(group, side) in [mainCards, sideCards]"
            v-show="group.length || (customizing && !side)"
            :key="side"
            :ref="(el) => setColumn(Boolean(side), el)"
            class="t-stack t-dash-column"
            :data-column="side ? 'side' : 'main'"
          >
            <div
              v-for="(card, index) in group"
              :key="card.key"
              class="t-dash-slot"
              :data-card="card.key"
              :class="{ 't-dash-slot--editing': customizing }"
              v-bind="customizing ? (side ? sideReorder : mainReorder).item(index) : {}"
            >
              <div v-if="customizing" class="t-dash-slot__bar">
                <button
                  type="button"
                  class="t-dash-slot__handle ik-reorder-handle"
                  :aria-label="`Move ${cardTitle(card)}`"
                  aria-roledescription="drag handle"
                  :aria-describedby="hintId"
                  title="Drag, or press ↑ ↓, to move"
                  @keydown="onHandleKey($event, card)"
                >
                  <Icon name="drag" :size="18" />
                </button>
                <span class="t-dash-slot__title t-line">{{ cardTitle(card) }}</span>
                <span class="t-dash-slot__tools">
                  <Button
                    size="small"
                    variant="quiet"
                    icon-only
                    :disabled="!canMove(card, -1)"
                    :aria-label="`Move ${cardTitle(card)} up`"
                    @click="move(card, -1, $event)"
                    ><template #icon><Icon name="up" :size="16" /></template></Button
                  >
                  <Button
                    size="small"
                    variant="quiet"
                    icon-only
                    :disabled="!canMove(card, 1)"
                    :aria-label="`Move ${cardTitle(card)} down`"
                    @click="move(card, 1, $event)"
                    ><template #icon><Icon name="down" :size="16" /></template></Button
                  >
                  <Button
                    v-if="card.kind === 'list'"
                    size="small"
                    variant="quiet"
                    icon-only
                    :aria-label="`Edit ${cardTitle(card)}`"
                    @click="editCard(card)"
                    ><template #icon><Icon name="edit" :size="16" /></template></Button
                  >
                  <Button
                    v-if="card.kind === 'list'"
                    size="small"
                    variant="quiet"
                    icon-only
                    :aria-label="`Remove ${cardTitle(card)}`"
                    @click="removeCard(card)"
                    ><template #icon><Icon name="delete" :size="16" /></template></Button
                  >
                  <Button
                    size="small"
                    variant="quiet"
                    icon-only
                    :aria-label="`Hide ${cardTitle(card)}`"
                    @click="toggleHidden(card)"
                    ><template #icon><Icon name="hide" :size="16" /></template></Button
                  >
                </span>
              </div>
              <div class="t-dash-slot__body" :inert="customizing || undefined">
                <DashboardBuiltinCard
                  v-if="card.kind === 'builtin' && card.builtin_key"
                  :card-key="card.builtin_key"
                  :board="board"
                  :places="places"
                  :can-edit="canEdit"
                  :customizing="customizing"
                  @changed="maintenanceChanged"
                />
                <DashboardListCard
                  v-else-if="card.list && card.aggregate && card.result"
                  :title="card.title ?? card.list.name"
                  :list-id="card.list.id"
                  :aggregate="card.aggregate"
                  :field="card.field"
                  :field-label="card.field_label"
                  :unit="card.unit"
                  :result="card.result"
                  :customizing="customizing"
                />
              </div>
            </div>
          </div>
        </div>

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
          >Drag, or press up or down arrow, to move the card.</span
        >
      </template>
    </div>

    <ThingFormModal v-model:show="adding" @saved="added" />
    <DashboardCardDialog v-model:show="cardDialog" :card="editingCard" @saved="cardSaved" />
  </PageShell>
</template>

<style scoped>
/* A column's cards one under another; the kit's slot (the column's ::after) is drawn in it. */
.t-dash-column {
  position: relative;
  min-width: 0;
}
.t-dash-slot {
  min-width: 0;
}
.t-dash-slot--editing {
  display: grid;
  gap: 6px;
  padding: 6px;
  border: 1px dashed var(--color-border);
  border-radius: 14px;
  background: var(--color-surface-1);
}
.t-dash-slot--editing .t-dash-slot__body {
  pointer-events: none;
  opacity: 0.85;
}
.t-dash-slot__bar {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.t-dash-slot__title {
  flex: 1;
  min-width: 0;
  font-weight: 600;
}
.t-dash-slot__tools {
  display: inline-flex;
  gap: 2px;
}
.t-dash-slot__handle {
  display: inline-grid;
  place-items: center;
  width: 34px;
  height: 34px;
  padding: 0;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--color-text-muted);
  cursor: grab;
  touch-action: none;
}
.t-dash-slot__handle:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 1px;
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
