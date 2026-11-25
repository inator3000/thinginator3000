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
  useConfirmAction,
  useToast,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { ThingClass, ThingList, ThingListItem, ThingRef, ThingStatus } from '../api/contracts'
import { BULK_MAX, type BulkReport, inTurns, reportText, reportTone } from '../lib/bulk'
import { saveCsv } from '../lib/csvExport'
import { useInsideCount } from '../lib/statusInside'
import { STATUS_LABELS } from '../lib/things'
import ExportModal from './ExportModal.vue'
import PickClassModal from './PickClassModal.vue'
import PickListModal from './PickListModal.vue'
import PlacePicker from './PlacePicker.vue'
import StatusNoteModal from './StatusNoteModal.vue'

// The Things page's bar while selecting, at the foot of the window: how many
// are picked of those loaded, all or none, and what can be done to them all
// at once: Add to list, Add class, Move, Status, Export, Export CSV, Print labels, Delete. Each change
// goes through a bulk route a Thing at a time; the toast says what came of
// it, and `finish` hands the page the ids that failed, which stay picked.
// The exports change nothing: the picked stay picked. While an action runs
// (`busy`, the page's too) nothing leaves selection: the page must be there
// to take `finish` and load the list again.
const props = withDefaults(
  defineProps<{
    picked: readonly ThingListItem[]
    /** Every loaded Thing is picked. */
    allPicked: boolean
    /** "8 loaded of 214" while the search finds more than is loaded (`useRowSelection`'s `loadedOf`). */
    loadedOf: string
    /** The table's columns as it shows them: what Export CSV writes (left out: the table's default ones). */
    columns?: readonly string[]
    /** The bar's Select all / Clear; Scan's selection has nothing more to pick. */
    pickAll?: boolean
    /** What the bar's ✕ says: Done, or Scan's "Clear the selection". */
    doneLabel?: string
  }>(),
  { columns: undefined, pickAll: true, doneLabel: 'Done' },
)
const emit = defineEmits<{
  pickAll: [on: boolean]
  done: []
  /** An action ran: these failed (picked still), the others changed. */
  finish: [failed: string[]]
}>()

const toast = useToast()
const router = useRouter()
const confirmAction = useConfirmAction()
const busy = defineModel<boolean>('busy', { default: false })
const listing = ref(false)
const classing = ref(false)
const exporting = ref(false)
const moving = ref(false)
const failure = ref('')

const count = computed(() => props.picked.length)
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
  busy.value = true
  try {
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
    report(
      result,
      reportText(result, 'Marked', names.value, {
        where: ` ${STATUS_LABELS[status].toLowerCase()}`,
      }),
    )
  } finally {
    busy.value = false
  }
}

// At most this many named in the question; the rest are counted.
const NAMED = 5
async function remove() {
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
// The picked Things' labels, on the label page (nothing changes: they stay picked).
function printLabels() {
  void router.push({ path: '/labels', query: { ids: ids.value.join(',') } })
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
    :loaded-of="loadedOf"
    :busy="busy"
    label="Selected things"
    :pick-all="pickAll"
    :done-label="doneLabel"
    @pick-all="emit('pickAll', $event)"
    @done="emit('done')"
  >
    <template #actions>
      <Button size="small" :disabled="!count || busy" @click="openList">
        <template #icon><Icon name="lists" /></template>
        Add to list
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
        :disabled="!count || busy || csvBusy"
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
