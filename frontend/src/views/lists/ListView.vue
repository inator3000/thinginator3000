<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ActionMenu,
  type ActionMenuOption,
  Button,
  Card,
  CardContent,
  createLatestRequestGate,
  EmptyState,
  Field,
  FormStack,
  Icon,
  icons,
  IK_MOBILE_BREAKPOINT,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
  PageAction,
  PageHeader,
  PageShell,
  SortChip,
  TextInput,
  requestFailureMessage,
  useConfirmAction,
  useListKeys,
  useMediaQuery,
  useReorder,
  useToast,
} from '@inator3000/ui-kit/v2'
import { isApiError } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import type {
  BuiltinClass,
  ListItem,
  ListReservation,
  ListReservations,
  ReservationMode,
  ThingClass,
  ThingList,
  ThingSummary,
} from '../../api/contracts'
import AddThingsModal from '../../components/AddThingsModal.vue'
import ListDescription from '../../components/ListDescription.vue'
import ListDescriptionModal from '../../components/ListDescriptionModal.vue'
import ListNameModal from '../../components/ListNameModal.vue'
import ShareListModal from '../../components/ShareListModal.vue'
import ThingsTable from '../../components/ThingsTable.vue'
import ThingTile from '../../components/ThingTile.vue'
import ThingTree from '../../components/ThingTree.vue'
import ViewToggle from '../../components/ViewToggle.vue'
import { hiddenColumns } from '../../lib/builtin'
import { createSerialSaves } from '../../lib/serialSaves'
import { listPath, listSort, MANUAL, moved, stateOf, takeOutQuestion } from '../../lib/lists'
import {
  classFieldColumns,
  DEFAULT_COLUMNS,
  fieldColumns,
  ORDER_COLUMN,
  pickerOptions,
  tableColumns,
} from '../../lib/thingTable'
import { slotNamesOf, slotOrderOf } from '../../lib/thingTree'
import { useNamedTitle } from '../../lib/pageTitle'
import {
  apiSort,
  naturalDirection,
  offeredSorts,
  SORT_MENU,
  savedView,
  shownView,
  sortFigure,
  type ThingSortDirection,
  type ThingView,
} from '../../lib/view'
import { useSettingsStore } from '../../stores/settings'
import { useSaveShortcut } from '../../lib/saveShortcut'
import '../../styles/things.css'

// A static list's page: the Things put in it, as rows, cards or a table,
// each with its note, in the list's own order or a Things sort. Owners and
// editors add Things, write a note, move a Thing (drag it by its handle, or
// up and down), take it out, and what they choose to show it in (view,
// columns, sort) is the list's, for everyone. A viewer may look at it in
// another view or sort; that stays on their screen.
const route = useRoute()
const router = useRouter()
const toast = useToast()
const confirmAction = useConfirmAction()
const canEdit = useSettingsStore().canEdit()

const listId = computed(() => String(route.params.id))
const list = ref<ThingList | null>(null)
// The tab names the list (renamed, too); "List" until it is read.
useNamedTitle(() => (list.value?.id === listId.value ? list.value.name : null))
const items = ref<ListItem[]>([])
// Whether this list's Things have answered once: until then it is loading
// them, not empty.
const itemsRead = ref(false)
const loading = ref(true)
const missing = ref(false)
const failure = ref('')

// Tree, Cards or Table, as on the Things page: the same switch, and the same
// stored values (the first view is kept as `rows`, read as the tree).
const view = ref<ThingView>('tree')
const columns = ref<string[]>([...DEFAULT_COLUMNS])
// The columns pinned after Name in its Columns, held at the table's left edge.
const pins = ref<string[]>([])
const sortKey = ref<string>(MANUAL)
const direction = ref<ThingSortDirection>('asc')
const manual = computed(() => sortKey.value === MANUAL)

const classList = ref<ThingClass[]>([])
const hiddenBuiltins = ref<string[]>([])
// The fields the workspace added to Details and Purchase: columns like a class's.
const builtinList = ref<BuiltinClass[]>([])
const fieldInfo = computed(() => classFieldColumns(classList.value, builtinList.value))
const columnOptions = computed(() => pickerOptions(fieldInfo.value, hiddenBuiltins.value))
const askedFields = computed(() => (view.value === 'table' ? fieldColumns(columns.value) : []))
const things = computed(() => items.value.map((item) => item.thing))
const notes = computed(() => new Map(items.value.map((item) => [item.thing.id, item.note])))
const inList = computed(() => new Set(things.value.map((thing) => thing.id)))
const figure = (thing: ListItem['thing']) => (manual.value ? '' : sortFigure(sortKey.value, thing))
// The table's # column is the list's own order: sorted by it, its header says so.
const tableSort = computed(() =>
  manual.value
    ? { key: ORDER_COLUMN, direction: 'asc' as const }
    : { key: sortKey.value, direction: direction.value },
)
// Each Thing's place in the list's own order (1, 2, …), whatever it is sorted by now.
const ownOrder = computed(
  () =>
    new Map(
      items.value
        .map((item, index) => ({ id: item.thing.id, position: item.position, index }))
        .sort((a, b) => a.position - b.position || a.index - b.index)
        .map((one, at) => [one.id, at + 1]),
    ),
)
function sortTable(key: string, toward: ThingSortDirection) {
  // The order has one way: its # header puts the list back in it.
  if (key === ORDER_COLUMN) sortTo(MANUAL, 'asc')
  else sortTo(key, toward)
}
// The tree opens a Thing into its contents, slots named as on the Things page.
const slotNames = computed(() => slotNamesOf(classList.value))
const slotOrder = computed(() => slotOrderOf(classList.value))
const thingTree = ref<InstanceType<typeof ThingTree> | null>(null)
const noteOf = (thing: ListItem['thing']) => notes.value.get(thing.id) ?? ''

// Its own order, then the Things page's Sort menu: less a field the workspace's pages leave out.
const sorts = computed(() => {
  const offered: readonly string[] = offeredSorts(hiddenBuiltins.value)
  return [
    { value: MANUAL, label: 'Own order', menuLabel: 'Own order' },
    ...SORT_MENU.filter((one) => offered.includes(one.value)),
  ]
})
const sortOptions = computed(() => {
  if (sorts.value.some((one) => one.value === sortKey.value)) return sorts.value
  // A table column's sort shows as one more, chosen, row.
  const label = tableColumns([sortKey.value], fieldInfo.value)[0]?.label ?? sortKey.value
  return [...sorts.value, { value: sortKey.value, label, menuLabel: label }]
})

let itemsAsk = 0
async function loadItems() {
  const ask = ++itemsAsk
  failure.value = ''
  const sort = manual.value
    ? { sort: MANUAL }
    : { ...apiSort(sortKey.value), direction: direction.value }
  try {
    const body = await api.listItems(listId.value, { fields: askedFields.value, ...sort })
    if (ask === itemsAsk) {
      items.value = body.items
      itemsRead.value = true
    }
  } catch (error) {
    if (ask === itemsAsk)
      failure.value = requestFailureMessage(error, 'The list could not be loaded')
  }
}

// The latest list opened wins: one left before it answered is not drawn.
const listGate = createLatestRequestGate()
async function load() {
  const request = listGate.start()
  if (list.value?.id !== listId.value) {
    list.value = null
    items.value = []
    reservations.value = null
  }
  loading.value = true
  itemsRead.value = false
  missing.value = false
  failure.value = ''
  try {
    const found = await api.getList(listId.value)
    if (!request.isCurrent()) return
    // A saved search is the Things page with its search.
    if (found.kind !== 'static') {
      await router.replace(listPath(found))
      return
    }
    list.value = found
    const state = stateOf(found)
    // Its first view is the tree, as on the Things page.
    view.value = shownView(found.view, { tree: true })
    columns.value = state.columns
    pins.value = state.pins
    sortKey.value = state.sort
    direction.value = state.direction
    void loadReservations()
    await loadItems()
  } catch (error) {
    if (!request.isCurrent()) return
    if (isApiError(error) && error.status === 404) missing.value = true
    else failure.value = requestFailureMessage(error, 'The list could not be loaded')
  } finally {
    if (request.isCurrent()) loading.value = false
  }
}
async function loadColumns() {
  try {
    const [classes, builtins] = await Promise.all([
      api.classes(),
      api.builtinClasses().catch(() => null),
    ])
    classList.value = classes.items
    if (builtins) {
      hiddenBuiltins.value = hiddenColumns(builtins.items)
      builtinList.value = builtins.items
    }
  } catch {
    // The table shows its built-in columns only.
  }
}
onMounted(() => {
  void load()
  void loadColumns()
})
watch(listId, () => void load())
watch(
  () => askedFields.value.join(','),
  () => {
    if (list.value) void loadItems()
  },
)

/** The list as a save answered, unless another is open by now. */
function took(saved: ThingList) {
  if (list.value?.id === saved.id) list.value = saved
}
// What it is shown in is the list's, saved for everyone by its editors.
async function keep(patch: Parameters<typeof api.updateList>[1]) {
  if (!canEdit || !list.value) return
  try {
    took(await api.updateList(list.value.id, patch))
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The list could not be saved'))
  }
}
function showAs(next: ThingView) {
  view.value = next
  void keep({ view: savedView(next) })
}
function showColumns(next: string[]) {
  columns.value = next
  void keep({ columns: next })
}
function pinColumns(next: string[]) {
  pins.value = next
  void keep({ pins: next })
}
function sortTo(key: string, toward: ThingSortDirection) {
  sortKey.value = key
  direction.value = toward
  void loadItems()
  void keep(listSort(key, toward))
}
function pickSort(key: string) {
  // Where a sort starts, as on the Things page.
  sortTo(key, naturalDirection(key))
}

// Its own order: moved here at once, kept by the server, one save at a time,
// so quick moves end in the last one's order; an order made before someone
// else changed the list is refused, and the list reloads.
let kept: string[] = []
const orderSaves = createSerialSaves<string[]>(async (id, order) => {
  try {
    await api.reorderList(id, order)
    if (list.value?.id === id) kept = order
    return true
  } catch (error) {
    // The moves after this one build on it: they go too.
    orderSaves.drop(id)
    const here = list.value?.id === id
    if (isApiError(error) && error.status === 409) {
      toast.error('The list changed meanwhile: here it is as it is now')
      if (here) await loadItems()
    } else {
      // Back to the order the server has.
      const place = (item: ListItem) => {
        const at = kept.indexOf(item.thing.id)
        return at < 0 ? kept.length : at
      }
      if (here) items.value = [...items.value].sort((a, b) => place(a) - place(b))
      toast.error(requestFailureMessage(error, 'The order could not be saved'))
    }
    return false
  }
})
function move(from: number, to: number) {
  if (!list.value || from === to) return
  const ids = (all: readonly ListItem[]) => all.map((item) => item.thing.id)
  if (!orderSaves.busy.value) kept = ids(items.value)
  items.value = moved(items.value, from, to)
  orderSaves.save(list.value.id, ids(items.value))
}
// Dragged into place with the kit's reorder: a row by its handle, a card
// (and a row on a phone) anywhere on it (a finger after a long press). The arrows and the ⋮'s
// moves are the same move, said to a screen reader as a drop is.
const reorderable = computed(() => canEdit && manual.value)
const itemName = (index: number) => items.value[index]?.thing.name ?? ''
// On a phone a row keeps only its ⋮, so the name, meta and note have the
// row's width: no handle and no arrows beside it. Its moves are in the ⋮,
// and the row is dragged as a card is (a finger after a long press).
const narrow = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)
// The tree's rows end in the list's buttons: as wide as a handle, ↑, ↓ and
// the ⋮ where they show, the ⋮ alone on a phone, nothing for a viewer.
const treeEnd = computed(() =>
  !canEdit ? undefined : manual.value && !narrow.value ? '116px' : undefined,
)
const rowOrder = useReorder({
  container: () => thingTree.value?.$el as HTMLElement | undefined,
  enabled: reorderable,
  // Read by the kit at each press and each render, so it follows the width.
  get handle() {
    return narrow.value ? undefined : '.ik-reorder-handle'
  },
  label: itemName,
  onMove: move,
})
const tilesGrid = ref<HTMLElement | null>(null)
// The keys over the tiles as the grid lays them out (the ⋮ on each keeps its own Tab stop).
useListKeys(tilesGrid, { items: '.t-tile', layout: 'grid' })
const tileOrder = useReorder({
  container: tilesGrid,
  enabled: reorderable,
  label: itemName,
  onMove: move,
})
// The Table view's rows: moved with their ↑/↓ only (no handle there, so no
// drag), and told "position N of M" as the other views are.
const thingsTable = ref<InstanceType<typeof ThingsTable> | null>(null)
const tableOrder = useReorder({
  container: () => thingsTable.value?.$el as HTMLElement | undefined,
  enabled: reorderable,
  handle: '.ik-reorder-handle',
  label: itemName,
  onMove: move,
})
const order = computed(() =>
  view.value === 'cards' ? tileOrder : view.value === 'table' ? tableOrder : rowOrder,
)

function itemMenu(index: number): ActionMenuOption[] {
  const last = items.value.length - 1
  // A card has no arrows beside it, nor a row on a phone: one place either
  // way is in its menu.
  const steps = manual.value && (view.value === 'cards' || (view.value === 'tree' && narrow.value))
  const [earlier, later] =
    view.value === 'cards' ? ['Move earlier', 'Move later'] : ['Move up', 'Move down']
  return [
    { label: 'Edit note', key: 'note' },
    ...(steps && index > 0 ? [{ label: earlier, key: 'earlier' }] : []),
    ...(steps && index < last ? [{ label: later, key: 'later' }] : []),
    ...(manual.value && index > 0 ? [{ label: 'Move to top', key: 'top' }] : []),
    ...(manual.value && index < last ? [{ label: 'Move to bottom', key: 'bottom' }] : []),
    ...(items.value[index] ? reservationMenu(items.value[index].thing) : []),
    { type: 'divider', key: 'before-remove' },
    { label: 'Remove from list', key: 'remove', tone: 'danger' },
  ]
}
// What visitors of the list's link reserved, in `shown` mode: on each Thing
// "Reserved · Anna", and its ⋮ removes one. In `surprise` mode nothing here.
const reservations = ref<ListReservations | null>(null)
async function loadReservations() {
  const current = list.value
  if (!current || current.reservations !== 'shown') {
    reservations.value = null
    return
  }
  // The list shows without them; the share dialog says what went wrong.
  const held = await api.listReservations(current.id).catch(() => null)
  if (list.value?.id === current.id) reservations.value = held
}
const reservedBy = computed(() => {
  const map = new Map<string, ListReservation[]>()
  for (const row of reservations.value?.items ?? []) {
    map.set(row.thing_id, [...(map.get(row.thing_id) ?? []), row])
  }
  return map
})
const holder = (row: ListReservation) => row.name ?? 'anonymous'
function reservedLabel(thing: ThingSummary): string {
  const rows = reservedBy.value.get(thing.id)
  if (!rows?.length) return ''
  const total = rows.reduce((sum, row) => sum + row.count, 0)
  const names = rows.map(holder).join(', ')
  if (total > thing.quantity) return `Over-reserved · ${names}`
  const head =
    thing.quantity > 1 && total < thing.quantity
      ? `${total} of ${thing.quantity} reserved`
      : 'Reserved'
  return `${head} · ${names}`
}
function reservationMenu(thing: ThingSummary): ActionMenuOption[] {
  return (reservedBy.value.get(thing.id) ?? []).map((row) => ({
    label: `Remove reservation · ${holder(row)}`,
    key: `unreserve:${row.id}`,
  }))
}
async function unreserve(id: string) {
  if (!list.value) return
  try {
    await api.removeReservation(list.value.id, id)
    if (reservations.value?.items) {
      const items = reservations.value.items.filter((row) => row.id !== id)
      const total = items.reduce((sum, row) => sum + row.count, 0)
      reservations.value = { ...reservations.value, items, total }
    }
    toast.success('Reservation removed: it can be reserved again')
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The reservation could not be removed'))
  }
}
function reservationsChanged(mode: ReservationMode, held: ListReservations | null) {
  if (list.value) list.value = { ...list.value, reservations: mode }
  reservations.value = mode === 'shown' ? held : null
}

function itemAction(key: string | number, index: number) {
  const item = items.value[index]
  if (!item) return
  if (typeof key === 'string' && key.startsWith('unreserve:')) {
    void unreserve(key.slice('unreserve:'.length))
    return
  }
  if (key === 'note') openNote(item)
  else if (key === 'earlier') order.value.move(index, index - 1)
  else if (key === 'later') order.value.move(index, index + 1)
  else if (key === 'top') order.value.move(index, 0)
  else if (key === 'bottom') order.value.move(index, items.value.length - 1)
  else if (key === 'remove') void remove(item)
}

async function remove(item: ListItem) {
  const from = list.value
  if (!from) return
  if (!(await confirmAction(takeOutQuestion(item.thing.name, from.name)))) return
  // The server takes an order only of the Things it has.
  await orderSaves.idle()
  try {
    // The list asked about, even if the page has gone on to another since.
    await api.removeListItem(from.id, item.thing.id)
    if (list.value?.id === from.id) {
      items.value = items.value.filter((one) => one.thing.id !== item.thing.id)
      list.value = { ...list.value, item_count: items.value.length }
    }
    toast.success(`“${item.thing.name}” taken out of the list`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'It could not be taken out'))
  }
}
function added(item: ListItem) {
  // Put in last; in another sort, the server says where it goes. The add's
  // answer carries no class fields, so a table showing some asks again.
  if (manual.value && askedFields.value.length === 0) items.value = [...items.value, item]
  else void loadItems()
  if (list.value) list.value = { ...list.value, item_count: (list.value.item_count ?? 0) + 1 }
}
const addingThings = ref(false)

// A Thing's note in this list.
const noteFor = ref<ListItem | null>(null)
const noteText = ref('')
const noteBusy = ref(false)
const noteFailure = ref('')
const noteShown = computed({
  get: () => noteFor.value !== null,
  set: (open) => {
    if (!open) noteFor.value = null
  },
})
function openNote(item: ListItem) {
  noteFor.value = item
  noteText.value = item.note ?? ''
  noteFailure.value = ''
}
// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut({
  active: () => noteShown.value,
  ready: () => noteText.value.trim() !== (noteFor.value?.note ?? ''),
  save: () => saveNote(),
  within: () => saveButton.value,
})

async function saveNote() {
  const item = noteFor.value
  if (!item || !list.value || noteBusy.value) return
  noteBusy.value = true
  noteFailure.value = ''
  try {
    const saved = await api.updateListItem(
      list.value.id,
      item.thing.id,
      noteText.value.trim() || null,
    )
    items.value = items.value.map((one) =>
      one.thing.id === saved.thing.id ? { ...one, note: saved.note } : one,
    )
    noteFor.value = null
  } catch (error) {
    noteFailure.value = requestFailureMessage(error, 'The note could not be saved')
  } finally {
    noteBusy.value = false
  }
}

const pageMenu = computed<ActionMenuOption[]>(() => [
  { label: 'Rename', key: 'rename' },
  { label: list.value?.description ? 'Edit description' : 'Add description', key: 'describe' },
  { label: 'Share link…', key: 'share' },
  { type: 'divider', key: 'before-delete' },
  { label: 'Delete list', key: 'delete', tone: 'danger' },
])
const renaming = ref(false)
async function rename(name: string) {
  if (!list.value) return
  took(await api.updateList(list.value.id, { name }))
}
// The list's own text (a delivery address, a date), for every member and its public link.
const describing = ref(false)
async function describe(description: string | null) {
  if (!list.value) return
  took(await api.updateList(list.value.id, { description }))
}
const sharing = ref(false)
function shared(on: boolean) {
  if (list.value) list.value = { ...list.value, shared: on }
}
async function pageAction(key: string | number) {
  if (key === 'rename') renaming.value = true
  if (key === 'describe') describing.value = true
  if (key === 'share') sharing.value = true
  if (key !== 'delete' || !list.value) return
  const doomed = list.value
  const yes = await confirmAction({
    title: `Delete “${doomed.name}”?`,
    content:
      'The list and its notes go for everyone in this workspace. The things stay as they are.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  try {
    await api.deleteList(doomed.id)
    toast.success(`“${doomed.name}” deleted`)
    await router.push('/lists')
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The list could not be deleted'))
  }
}
const subtitle = computed(() => {
  const count = list.value?.item_count ?? items.value.length
  const things = `${count} ${count === 1 ? 'thing' : 'things'} · picked by hand`
  return list.value?.shared ? `${things} · shared by link` : things
})
</script>

<template>
  <PageShell>
    <Loading v-if="loading && !list" label="Loading the list…" />
    <Card v-else-if="!list">
      <EmptyState
        :title="missing ? 'This list is gone' : 'Something went wrong'"
        :description="missing ? 'It was deleted, or it was never here.' : failure"
      >
        <template #actions>
          <Button @click="router.push('/lists')">All lists</Button>
        </template>
      </EmptyState>
    </Card>

    <template v-else>
      <PageHeader :title="list.name" :description="subtitle">
        <template v-if="canEdit" #actions>
          <ActionMenu :options="pageMenu" aria-label="List actions" @select="pageAction" />
          <PageAction label="Add things" @click="addingThings = true">
            <template #icon><Icon name="add" /></template>
          </PageAction>
        </template>
      </PageHeader>

      <div class="t-stack">
        <ListDescription
          :text="list.description"
          :storage-key="list.id"
          :editable="canEdit"
          @edit="describing = true"
        />
        <Card>
          <CardContent padding="compact">
            <div class="l-toolbar">
              <SortChip
                class="t-sort"
                size="small"
                :field="sortKey"
                :options="sortOptions"
                :direction="manual ? undefined : direction"
                @update:field="pickSort"
                @update:direction="sortTo(sortKey, $event)"
              />
              <ViewToggle
                :model-value="view"
                table
                tree
                icon-only="phone"
                @update:model-value="showAs"
              />
            </div>
          </CardContent>
        </Card>

        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>

        <Card v-if="!itemsRead && !failure">
          <CardContent><Loading label="Loading its things…" /></CardContent>
        </Card>

        <Card v-else-if="!items.length && !failure">
          <EmptyState
            title="Nothing in this list yet"
            description="Put things in from here, or from a thing's page: ⋮, then Add to list."
          >
            <template v-if="canEdit" #actions>
              <Button variant="primary" @click="addingThings = true">Add things</Button>
            </template>
          </EmptyState>
        </Card>

        <Card v-else-if="view === 'table'">
          <ThingsTable
            ref="thingsTable"
            :row-attrs="(_thing, index) => tableOrder.item(index)"
            :columns="columns"
            :pins="pins"
            :items="things"
            :options="columnOptions"
            :fields="fieldInfo"
            :sort="tableSort"
            :notes="notes"
            :order="ownOrder"
            @update:columns="showColumns"
            @update:pins="pinColumns"
            @sort="sortTable($event.key, $event.direction)"
            :quantity-steps="canEdit"
          >
            <template v-if="canEdit" #actions="{ thing, index }">
              <template v-if="manual">
                <Button
                  icon-only
                  size="small"
                  variant="quiet"
                  :disabled="index === 0"
                  :aria-label="`Move ${thing.name} up`"
                  @click="order.move(index, index - 1)"
                >
                  <template #icon><icons.up /></template>
                </Button>
                <Button
                  icon-only
                  size="small"
                  variant="quiet"
                  :disabled="index === items.length - 1"
                  :aria-label="`Move ${thing.name} down`"
                  @click="order.move(index, index + 1)"
                >
                  <template #icon><icons.down /></template>
                </Button>
              </template>
              <ActionMenu
                :options="itemMenu(index)"
                :aria-label="`${thing.name}: list item actions`"
                variant="quiet"
                size="small"
                @select="itemAction($event, index)"
              />
            </template>
          </ThingsTable>
        </Card>

        <Card v-else-if="view === 'tree'">
          <ThingTree
            ref="thingTree"
            roots
            :label="`Things in ${list.name}`"
            :matches="things"
            :slot-names="slotNames"
            :slot-order="slotOrder"
            :places="[]"
            :figure="figure"
            :note="noteOf"
            :flag="reservedLabel"
            :row-attrs="(_thing, index) => rowOrder.item(index)"
            :end-width="treeEnd"
          >
            <template v-if="canEdit" #actions="{ thing, index }">
              <template v-if="manual && !narrow">
                <span
                  class="l-handle ik-reorder-handle"
                  role="img"
                  :aria-label="`Drag ${thing.name} to move it`"
                  :title="'Drag to move'"
                  ><Icon name="drag" :size="18" /></span
                >
                <Button
                  icon-only
                  size="small"
                  variant="quiet"
                  :disabled="index === 0"
                  :aria-label="`Move ${thing.name} up`"
                  @click="rowOrder.move(index, index - 1)"
                >
                  <template #icon><icons.up /></template>
                </Button>
                <Button
                  icon-only
                  size="small"
                  variant="quiet"
                  :disabled="index === items.length - 1"
                  :aria-label="`Move ${thing.name} down`"
                  @click="rowOrder.move(index, index + 1)"
                >
                  <template #icon><icons.down /></template>
                </Button>
              </template>
              <ActionMenu
                :options="itemMenu(index)"
                :aria-label="`${thing.name}: list item actions`"
                variant="quiet"
                size="small"
                @select="itemAction($event, index)"
              />
            </template>
          </ThingTree>
        </Card>

        <Card v-else>
          <CardContent>
            <div ref="tilesGrid" class="t-tiles">
              <!-- The card is the Thing's tile; its note and its ⋮ are on it,
                   the ⋮ over the picture's top right corner, outside the
                   tile's link. -->
              <div
                v-for="(item, index) in items"
                :key="item.thing.id"
                class="l-tile"
                v-bind="tileOrder.item(index)"
              >
                <ThingTile
                  :thing="item.thing"
                  :figure="figure(item.thing)"
                  :note="item.note ?? ''"
                  :badge="reservedLabel(item.thing)"
                />
                <span v-if="canEdit" class="l-tile__menu">
                  <ActionMenu
                    :options="itemMenu(index)"
                    :aria-label="`${item.thing.name}: list item actions`"
                    variant="quiet"
                    size="small"
                    shape="round"
                    @select="itemAction($event, index)"
                  />
                </span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <AddThingsModal
        v-if="canEdit"
        v-model:show="addingThings"
        :list-id="list.id"
        :in-list="inList"
        @added="added"
      />
      <ShareListModal
        v-if="canEdit"
        v-model:show="sharing"
        :list="list"
        @shared="shared"
        @reservations="reservationsChanged"
      />
      <ListDescriptionModal
        v-if="canEdit"
        v-model:show="describing"
        :initial="list.description"
        :save="describe"
      />
      <ListNameModal
        v-model:show="renaming"
        title="Rename list"
        action="Rename"
        :initial="list.name"
        :save="rename"
      />
      <Modal
        v-model:show="noteShown"
        :title="noteFor ? `Note on ${noteFor.thing.name}` : 'Note'"
        size="compact"
        :busy="noteBusy"
        :dirty="noteText.trim() !== (noteFor?.note ?? '')"
      >
        <form @submit.prevent="saveNote">
          <FormStack>
            <Field
              label="Note"
              hint="In this list only: “the 50mm one”, “for Dad”. Empty: no note."
              :error="noteFailure"
            >
              <TextInput v-model="noteText" :maxlength="200" aria-label="Note" autocomplete="off" />
            </Field>
          </FormStack>
        </form>
        <template #footer="{ requestClose }">
          <ModalFooter>
            <Button :disabled="noteBusy" @click="requestClose">Cancel</Button>
            <Button
              ref="saveButton"
              v-bind="saveKeys"
              variant="primary"
              :loading="noteBusy"
              @click="saveNote"
              >Save</Button
            >
          </ModalFooter>
        </template>
      </Modal>
    </template>
  </PageShell>
</template>

<style scoped>
.l-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
}
.l-handle {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  color: var(--color-text-muted);
}
/* A card lifted by the kit's reorder keeps the tile's corner. */
.l-tile {
  position: relative;
  min-width: 0;
  --ik-reorder-radius: 12px;
}
/* The ⋮ on the card, over the picture's top right corner (the tile's 8px
   inside and the chips' 7px), on the chips' near-black ground so it reads
   over a white product shot. */
.l-tile__menu {
  position: absolute;
  z-index: 1;
  top: 13px;
  right: 13px;
  display: flex;
  border-radius: 999px;
  background: rgba(8, 9, 12, 0.72);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.5);
  backdrop-filter: blur(6px);
}
</style>
