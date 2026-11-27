<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ActionMenu,
  type ActionMenuOption,
  Button,
  Icon,
  Modal,
  SelectionBar,
  type SelectionScope,
  useConfirmAction,
  useToast,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type {
  BulkEditResult,
  BulkSearchResult,
  ThingClass,
  ThingList,
  ThingListItem,
  ThingRef,
  ThingSearch,
  ThingStatus,
} from '../api/contracts'
import { BULK_MAX, type BulkReport, inTurns, reportText, reportTone } from '../lib/bulk'
import { bySearch, thingsCount } from '../lib/bulkSearch'
import { saveCsv } from '../lib/csvExport'
import { searchQuery } from '../lib/labelPicks'
import { useInsideCount } from '../lib/statusInside'
import { STATUS_LABELS } from '../lib/things'
import BulkEditModal from './BulkEditModal.vue'
import ExportModal from './ExportModal.vue'
import PickClassModal from './PickClassModal.vue'
import PickListModal from './PickListModal.vue'
import PlacePicker from './PlacePicker.vue'
import StatusNoteModal from './StatusNoteModal.vue'

// The Things page's bar while selecting, at the foot of the window: how many
// are picked of those loaded, all or none, and what can be done to them all
// at once: Edit, Add to list, Add class, Move, Status, Export, Export CSV, Print labels, Delete. Each change
// goes through a bulk route a Thing at a time; the toast says what came of
// it, and `finish` hands the page the ids that failed, which stay picked.
//
// "Select all 312" (`scope` by search: more found than loaded) picks every
// Thing the search finds, loaded or not, less those let go. Move, Status,
// Add class and Delete then go to the server as the search
// (`POST /things:bulk-search`), all together: it finds the search again as
// it applies them, and when it finds another count now (a Thing added or
// deleted meanwhile) nothing is changed and the bar asks again with that
// count; a Thing refused fails it whole. Add to list and the exports take
// the Things one by one, so they wait for Things picked so; Print labels
// opens the Labels page with the search itself, less those let go.
// The exports change nothing: the picked stay picked. While an action runs
// (`busy`, the page's too) nothing leaves selection: the page must be there
// to take `finish` and load the list again.
const props = withDefaults(
  defineProps<{
    picked: readonly ThingListItem[]
    /** Every Thing Select all picks is picked. */
    allPicked: boolean
    /** How many are picked, loaded or not (`useRowSelection`'s `count`); the picked ones without it. */
    count?: number
    /** How many Select all picks: "Select all 214" (`useRowSelection`'s `allCount`). */
    allCount?: number | null
    /** What an action goes by: the picked ids (without it), or the search less those let go. */
    scope?: SelectionScope
    /** The search the list was asked with: what an action by search sends. */
    search?: ThingSearch | null
    /** The table's columns as it shows them: what Export CSV writes (left out: the table's default ones). */
    columns?: readonly string[]
    /** The bar's Select all / Clear; Scan's selection has nothing more to pick. */
    pickAll?: boolean
    /** What the bar's ✕ says: Done, or Scan's "Clear the selection". */
    doneLabel?: string
  }>(),
  {
    count: undefined,
    allCount: null,
    scope: undefined,
    search: null,
    columns: undefined,
    pickAll: true,
    doneLabel: 'Done',
  },
)
const emit = defineEmits<{
  pickAll: [on: boolean]
  done: []
  /** An action ran: these failed (picked still), the others changed. */
  finish: [failed: string[]]
  /** The search finds another count now and the user did not go on: load the list again. */
  stale: []
  /** Edit N things applied: the page says so, with its Undo. */
  edited: [result: BulkEditResult]
}>()

const toast = useToast()
const router = useRouter()
const confirmAction = useConfirmAction()
const busy = defineModel<boolean>('busy', { default: false })
const listing = ref(false)
const classing = ref(false)
const exporting = ref(false)
const moving = ref(false)
const editing = ref(false)
const failure = ref('')

const count = computed(() => props.count ?? props.picked.length)
const searchScope = computed(() =>
  props.scope?.kind === 'search' && props.search ? props.scope : null,
)
// Add to list, the exports and the labels go by ids: not for a whole search.
const byIdsOnly = computed(() =>
  searchScope.value ? 'Pick the things one by one for this' : undefined,
)
const ids = computed(() => props.picked.map((thing) => thing.id))
const names = computed(() => new Map(props.picked.map((thing) => [thing.id, thing.name])))
// Where they all are now: the place Move marks "here now", if they share one.
const commonParent = computed(() => {
  const parents = new Set(props.picked.map((thing) => thing.parent_id ?? null))
  return parents.size === 1 ? [...parents][0] : undefined
})

function report(result: BulkReport, text: string) {
  const tone = reportTone(result)
  if (tone === 'success') toast.success(text)
  else if (tone === 'warning') toast.warning(text)
  else toast.error(text)
  emit(
    'finish',
    result.failed.map((one) => one.id),
  )
}

// The whole request refused (the network, the role): said in the open dialog,
// nothing changed, so it stays open and the selection stays as it was.
function refusedWhole(result: BulkReport): boolean {
  return result.done.length + result.unchanged.length === 0 && result.failed.length > 0
}

async function addToList(list: ThingList, note: string | null) {
  busy.value = true
  failure.value = ''
  try {
    const result = await inTurns(
      ids.value,
      (turn) => api.addListItems(list.id, turn, note),
      `They could not be put in “${list.name}”`,
    )
    if (refusedWhole(result) && new Set(result.failed.map((one) => one.message)).size === 1) {
      failure.value = result.failed[0].message
      return
    }
    listing.value = false
    report(
      result,
      reportText(result, 'Added', names.value, {
        where: ` to “${list.name}”`,
        unchanged: (n) => `${n} ${n === 1 ? 'was' : 'were'} in it already`,
      }),
    )
  } finally {
    busy.value = false
  }
}

async function addClass(cls: ThingClass) {
  busy.value = true
  failure.value = ''
  try {
    if (searchScope.value) {
      const result = await actBySearch({ action: 'class', class_id: cls.id }, 'Give').catch(
        inDialog(`“${cls.name}” could not be added`),
      )
      if (result) {
        classing.value = false
        const had = result.unchanged ? `; ${result.unchanged} had it already` : ''
        done(`Gave ${thingsCount(result.done)} the class “${cls.name}”${had}`)
      }
      return
    }
    const result = await inTurns(
      ids.value,
      (turn) => api.bulkThings({ action: 'class', ids: turn, class_id: cls.id }),
      `“${cls.name}” could not be added`,
    )
    if (refusedWhole(result) && new Set(result.failed.map((one) => one.message)).size === 1) {
      failure.value = result.failed[0].message
      return
    }
    classing.value = false
    report(
      result,
      reportText(result, 'Gave', names.value, {
        where: ` the class “${cls.name}”`,
        unchanged: (n) => `${n} had it already`,
      }),
    )
  } finally {
    busy.value = false
  }
}

async function moveTo(parentId: string | null, path: ThingRef[]) {
  busy.value = true
  failure.value = ''
  const where = parentId === null ? ' to the top level' : ` to ${path[path.length - 1]?.name}`
  try {
    if (searchScope.value) {
      const result = await actBySearch({ action: 'move', parent_id: parentId }, 'Move').catch(
        inDialog('They could not be moved'),
      )
      if (result) {
        moving.value = false
        done(`Moved ${thingsCount(result.done)}${where}`)
      }
      return
    }
    const result = await inTurns(
      ids.value,
      (turn) => api.bulkThings({ action: 'move', ids: turn, parent_id: parentId }),
      'It could not be moved',
    )
    if (refusedWhole(result) && new Set(result.failed.map((one) => one.message)).size === 1) {
      failure.value = result.failed[0].message
      return
    }
    moving.value = false
    report(result, reportText(result, 'Moved', names.value, { where }))
  } finally {
    busy.value = false
  }
}

const STATUSES: ThingStatus[] = ['owned', 'wanted', 'gone']
const statusOptions = computed<ActionMenuOption[]>(() =>
  STATUSES.map((status) => ({ key: status, label: STATUS_LABELS[status] })),
)
// Picked Things that hold others ask first: "Also mark the N things inside as
// gone" (unticked); none holding any, or nothing inside to change, it applies at once.
const inside = useInsideCount()
const insideCount = inside.count
const statusTarget = ref<ThingStatus | null>(null)
const askingStatus = ref(false)
async function pickStatus(key: string | number) {
  const status = key as ThingStatus
  const bySearch = searchScope.value
  if (bySearch && props.search) {
    // The whole search first (things not loaded and those let go are said),
    // then what it holds besides itself, asked as for picked ones.
    const label = STATUS_LABELS[status].toLowerCase()
    const yes = await confirmAction({
      title: `Mark ${thingsCount(count.value)} ${label}?`,
      content: `Every thing the search finds${letGo()}, loaded or not.`,
      confirmLabel: `Mark ${label}`,
    })
    if (!yes) return
    if (!(await inside.askBySearch(props.search, bySearch.excludeIds, status))) {
      return setStatus(status, false)
    }
    statusTarget.value = status
    askingStatus.value = true
    return
  }
  const holding = props.picked.some((thing) => thing.children_count > 0)
  if (!holding || !(await inside.ask(ids.value, status))) return setStatus(status, false)
  statusTarget.value = status
  askingStatus.value = true
}
async function confirmStatus(_note: string, alsoInside: boolean) {
  if (!statusTarget.value) return
  await setStatus(statusTarget.value, alsoInside)
  askingStatus.value = false
}
async function setStatus(status: ThingStatus, alsoInside: boolean) {
  const label = STATUS_LABELS[status].toLowerCase()
  busy.value = true
  try {
    if (searchScope.value) {
      const result = await actBySearch(
        { action: 'status', status, ...(alsoInside ? { inside: true } : {}) },
        'Mark',
      ).catch(said)
      if (result) done(`Marked ${thingsCount(result.done)} ${label}`)
      return
    }
    const result = await inTurns(
      ids.value,
      (turn) =>
        api.bulkThings({
          action: 'status',
          ids: turn,
          status,
          ...(alsoInside ? { inside: true } : {}),
        }),
      'Its status could not be set',
    )
    report(result, reportText(result, 'Marked', names.value, { where: ` ${label}` }))
  } finally {
    busy.value = false
  }
}

// " but the 3 you let go": the Things left out of a whole search.
function letGo(): string {
  const left = searchScope.value?.excludeIds.length ?? 0
  return left ? ` but the ${left} you let go` : ''
}

// An action by search. When the server finds another count now, nothing was
// changed: the question says so and goes on with that count if the user
// agrees; if not, the list loads again to show what is there now.
async function actBySearch(
  action:
    | { action: 'move'; parent_id: string | null }
    | { action: 'status'; status: ThingStatus; inside?: boolean }
    | { action: 'class'; class_id: string }
    | { action: 'delete'; children: 'move_to_parent' },
  verb: string,
): Promise<BulkSearchResult | null> {
  const scope = searchScope.value
  const search = props.search
  if (!scope || !search) return null
  const result = await bySearch(
    (n) => api.bulkThingsBySearch({ ...action, search, exclude_ids: scope.excludeIds, count: n }),
    scope.count,
    (now) =>
      confirmAction({
        title: `The search finds ${thingsCount(now)} now`,
        content: `Not ${scope.count}: things were added, changed or deleted meanwhile, and nothing was changed. ${verb} the ${thingsCount(now)} it finds now?`,
        confirmLabel: `${verb} ${now}`,
        tone: action.action === 'delete' ? 'danger' : undefined,
      }),
  )
  if (!result) emit('stale')
  return result
}

// A whole search done: said, selection ends, the list loads again.
function done(text: string) {
  toast.success(text)
  emit('finish', [])
}

// A refusal of an action by search, said in its open dialog (nothing changed: it stays open).
function inDialog(fallback: string) {
  return (error: unknown): null => {
    failure.value = requestFailureMessage(error, fallback)
    return null
  }
}

// A refusal of an action by search with no dialog of its own to say it in.
function said(error: unknown): null {
  toast.error(requestFailureMessage(error, 'Nothing was changed'))
  return null
}

async function removeBySearch() {
  const yes = await confirmAction({
    title: `Delete ${thingsCount(count.value)}?`,
    content: `Every thing the search finds${letGo()}, loaded or not, disappears from your things. What they hold moves up to where they are. To keep one in its history instead, mark it gone.`,
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  busy.value = true
  try {
    const result = await actBySearch(
      { action: 'delete', children: 'move_to_parent' },
      'Delete',
    ).catch(said)
    if (result) done(`Deleted ${thingsCount(result.done)}`)
  } finally {
    busy.value = false
  }
}

// At most this many named in the question; the rest are counted.
const NAMED = 5
async function remove() {
  if (searchScope.value) return removeBySearch()
  const picked = props.picked
  const shown = picked.slice(0, NAMED).map((thing) => `“${thing.name}”`)
  const rest = picked.length - shown.length
  const holding = picked.filter((thing) => thing.children_count > 0).length
  const lead = rest ? `${shown.join(', ')} and ${rest} more` : shown.join(', ')
  const inside = holding
    ? ` What ${holding === 1 ? 'one of them holds moves' : `${holding} of them hold moves`} up to where it is.`
    : ''
  const yes = await confirmAction({
    title: `Delete ${count.value} ${count.value === 1 ? 'thing' : 'things'}?`,
    content: `${lead} ${count.value === 1 ? 'disappears' : 'disappear'} from your things.${inside} To keep one in its history instead, mark it gone.`,
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  busy.value = true
  try {
    const result = await inTurns(
      ids.value,
      (turn) => api.bulkThings({ action: 'delete', ids: turn, children: 'move_to_parent' }),
      'It could not be deleted',
    )
    report(result, reportText(result, 'Deleted', names.value))
  } finally {
    busy.value = false
  }
}

// Export: a ZIP for another Thinginator (its dialog), or Export CSV, the
// picked in their order with the table's columns, at most a bulk request's worth.
const csvBusy = ref(false)
const exportOptions = computed<ActionMenuOption[]>(() => [
  { key: 'zip', label: 'Export ZIP…' },
  {
    key: 'csv',
    label: 'Export CSV',
    disabled: count.value > BULK_MAX,
    reason: count.value > BULK_MAX ? `Up to ${BULK_MAX} picked things at a time` : undefined,
  },
])
function exportAs(key: string | number) {
  if (key === 'zip') exporting.value = true
  else if (key === 'csv') void exportCsv()
}
async function exportCsv() {
  csvBusy.value = true
  try {
    await saveCsv(
      await api.exportPickedCsv(ids.value, props.columns ? [...props.columns] : undefined),
    )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The CSV could not be made'))
  } finally {
    csvBusy.value = false
  }
}

function openList() {
  failure.value = ''
  listing.value = true
}
function openClass() {
  failure.value = ''
  classing.value = true
}
// The picked Things' labels, on the Labels page (nothing changes: they stay
// picked); a whole search goes as the search, less those let go.
function printLabels() {
  const scope = searchScope.value
  if (scope && props.search)
    void router.push({ path: '/labels', query: searchQuery(props.search, scope.excludeIds) })
  else void router.push({ path: '/labels', query: { ids: ids.value.join(',') } })
}

// Edit N things applied (all of them, in one go): selection ends, the page toasts it.
function edited(result: BulkEditResult) {
  emit('edited', result)
  emit('finish', [])
}

function openMove() {
  failure.value = ''
  moving.value = true
}
</script>

<template>
  <!-- The kit's bar: its own surface fixed to the window's bottom, inset
       from the column, whatever the list's length (Misaka 17/19). On a
       desktop one row (ui-kit 1.71.0, variant B): the actions quiet, Delete
       red at rest as the kit's `tone="danger"`, ✕ for Done. -->
  <SelectionBar
    :count="count"
    :all-picked="allPicked"
    :all-count="allCount"
    :busy="busy"
    label="Selected things"
    :pick-all="pickAll"
    :done-label="doneLabel"
    @pick-all="emit('pickAll', $event)"
    @done="emit('done')"
  >
    <template #actions>
      <Button
        size="small"
        :disabled="!count || busy || !!byIdsOnly"
        :title="byIdsOnly"
        @click="openList"
      >
        <template #icon><Icon name="lists" /></template>
        Add to list
      </Button>
      <Button size="small" :disabled="!count || busy" @click="editing = true">
        <template #icon><Icon name="edit" /></template>
        Edit
      </Button>
      <Button size="small" :disabled="!count || busy" @click="openClass">
        <template #icon><Icon name="add" /></template>
        Add class
      </Button>
      <Button size="small" :disabled="!count || busy" @click="openMove">
        <template #icon><Icon name="move" /></template>
        Move
      </Button>
      <ActionMenu
        :options="statusOptions"
        label="Status"
        aria-label="Set the status of the selected things"
        size="small"
        align="start"
        :disabled="!count || busy"
        @select="pickStatus"
      >
        <template #icon><Icon name="flag" /></template>
      </ActionMenu>
      <ActionMenu
        :options="exportOptions"
        label="Export"
        aria-label="Export the selected things"
        size="small"
        align="start"
        :disabled="!count || busy || csvBusy || !!byIdsOnly"
        :title="byIdsOnly"
        @select="exportAs"
      >
        <template #icon><Icon name="download" /></template>
      </ActionMenu>
      <Button size="small" :disabled="!count || busy" @click="printLabels">
        <template #icon><Icon name="scan" /></template>
        Print labels
      </Button>
      <Button size="small" tone="danger" :disabled="!count || busy" @click="remove">
        <template #icon><Icon name="delete" /></template>
        Delete
      </Button>
    </template>
  </SelectionBar>

  <PickListModal
    v-model:show="listing"
    :count="count"
    :busy="busy"
    :failure="failure"
    @pick="addToList"
  />
  <PickClassModal
    v-model:show="classing"
    :count="count"
    :busy="busy"
    :failure="failure"
    @pick="addClass"
  />
  <ExportModal v-model:show="exporting" :picked="picked" />
  <BulkEditModal
    v-if="editing"
    v-model:show="editing"
    :count="count"
    :ids="searchScope ? null : ids"
    :search="searchScope ? search : null"
    :exclude-ids="searchScope?.excludeIds ?? []"
    @applied="edited"
  />
  <StatusNoteModal
    v-model:show="askingStatus"
    :status="statusTarget"
    :count="count"
    :note="false"
    :inside="insideCount"
    :busy="busy"
    failure=""
    @confirm="confirmStatus"
  />
  <!-- `tall`: the list filters as one types and keeps one height. -->
  <Modal
    v-model:show="moving"
    :title="`Move ${count} ${count === 1 ? 'thing' : 'things'}`"
    size="compact"
    tall
    :busy="busy"
  >
    <PlacePicker
      :open="moving"
      :current="commonParent === undefined ? '' : commonParent"
      :moving="count === 1 ? ids[0] : null"
      :busy="busy"
      :failure="failure"
      @pick="moveTo"
    />
  </Modal>
</template>
