<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  ActionMenu,
  type ActionMenuOption,
  Button,
  Icon,
  Modal,
  useConfirmAction,
  useToast,
} from '@inator/ui-kit/v2'
import { api } from '../api/client'
import type { ThingClass, ThingList, ThingListItem, ThingRef, ThingStatus } from '../api/contracts'
import { type BulkReport, inTurns, reportText, reportTone } from '../lib/bulk'
import { STATUS_LABELS } from '../lib/things'
import ExportModal from './ExportModal.vue'
import PickClassModal from './PickClassModal.vue'
import PickListModal from './PickListModal.vue'
import PlacePicker from './PlacePicker.vue'

// The Things page's bar while selecting, at the foot of the window: how many
// are picked of those loaded, all or none, and what can be done to them all
// at once: Add to list, Add class, Move, Status, Export, Delete. Each change
// goes through a bulk route a Thing at a time; the toast says what came of
// it, and `finish` hands the page the ids that failed, which stay picked.
// Export changes nothing: the picked stay picked. While an action runs
// (`busy`, the page's too) nothing leaves selection: the page must be there
// to take `finish` and load the list again.
const props = defineProps<{
  picked: readonly ThingListItem[]
  /** Every loaded Thing is picked. */
  allPicked: boolean
  loaded: number
  /** How many the search finds, loaded or not; null while unknown. */
  total: number | null
}>()
const emit = defineEmits<{
  pickAll: [on: boolean]
  done: []
  /** An action ran: these failed (picked still), the others changed. */
  finish: [failed: string[]]
}>()

const toast = useToast()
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
// What "all" can reach: the loaded Things, said as such while the search finds more.
const scope = computed(() =>
  props.total !== null && props.total > props.loaded
    ? `${props.loaded} loaded of ${props.total}`
    : '',
)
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
async function setStatus(key: string | number) {
  const status = key as ThingStatus
  busy.value = true
  try {
    const result = await inTurns(
      ids.value,
      (turn) => api.bulkThings({ action: 'status', ids: turn, status }),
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

function openList() {
  failure.value = ''
  listing.value = true
}
function openClass() {
  failure.value = ''
  classing.value = true
}
function openMove() {
  failure.value = ''
  moving.value = true
}
</script>

<template>
  <div class="t-selbar" role="toolbar" aria-label="Selected things">
    <div class="t-selbar__lead">
      <span class="t-selbar__count" aria-live="polite">
        <strong>{{ count }} selected</strong>
        <span v-if="scope" class="t-selbar__scope">{{ scope }}</span>
      </span>
      <Button size="small" variant="quiet" :disabled="busy" @click="emit('pickAll', !allPicked)">
        {{ allPicked ? 'Clear' : scope ? 'Select all loaded' : 'Select all' }}
      </Button>
      <Button
        size="small"
        variant="quiet"
        class="t-selbar__done"
        :disabled="busy"
        @click="emit('done')"
      >
        Done
      </Button>
    </div>
    <div class="t-selbar__actions">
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
        @select="setStatus"
      >
        <template #icon><Icon name="flag" /></template>
      </ActionMenu>
      <Button size="small" :disabled="!count || busy" @click="exporting = true">
        <template #icon><Icon name="download" /></template>
        Export
      </Button>
      <Button size="small" tone="danger" :disabled="!count || busy" @click="remove">
        <template #icon><Icon name="delete" /></template>
        Delete
      </Button>
    </div>
  </div>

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

<style scoped>
/* At the foot of the window while the page scrolls under it, inside the
   page's column (sticky, not fixed: the sidebar keeps its place). */
.t-selbar {
  position: sticky;
  z-index: 20;
  bottom: calc(12px + env(safe-area-inset-bottom, 0px));
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
  padding: 8px 10px 8px 14px;
  border: 1px solid var(--color-border);
  border-radius: 12px;
  background: var(--color-surface-raised, var(--color-surface-2));
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.45);
}
.t-selbar__lead,
.t-selbar__actions {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}
.t-selbar__count {
  display: inline-flex;
  align-items: baseline;
  gap: 8px;
  margin-right: 4px;
  color: var(--color-text-strong);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.t-selbar__scope {
  color: var(--color-text-dim);
  font-size: 12px;
}
/* A phone: the count (how many loaded under it), all and Done on one line;
   the six actions under them in two rows of three, each its icon over its word. */
@media (max-width: 767px) {
  .t-selbar {
    padding: 6px 6px 4px;
    gap: 2px;
  }
  .t-selbar__lead {
    flex: 1 1 100%;
    padding-left: 8px;
  }
  .t-selbar__count {
    flex-direction: column;
    align-items: flex-start;
    gap: 0;
    min-width: 0;
    line-height: 1.25;
  }
  .t-selbar__scope {
    font-size: 11px;
  }
  .t-selbar__done {
    margin-left: auto;
  }
  .t-selbar__actions {
    flex: 1 1 100%;
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 2px;
  }
  .t-selbar__actions :deep(.ik-button) {
    flex-direction: column;
    gap: 3px;
    width: 100%;
    min-width: 0;
    height: auto;
    padding: 6px 2px;
    border-color: transparent;
    background: none;
    font-size: 11.5px;
  }
}
</style>
