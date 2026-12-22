<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, useId, watch } from 'vue'
import {
  AutoLoadMore,
  Button,
  Card,
  CardContent,
  CardHeader,
  ConfirmDialog,
  type CursorPager,
  Icon,
  icons,
  LoadFailure,
  Loading,
  TextTabs,
  useConfirmAction,
  useToast,
} from '@inator3000/ui-kit/v2'
import { isNotFoundFailure, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { HistoryKind, MaintenanceEntry, MaintenanceSpent, ThingEvent } from '../api/contracts'
import { useCanEdit, useEditMode } from '../lib/editMode'
import { type HistoryRows, historyRows, rowWhen } from '../lib/history'
import { entryMeta, spentText } from '../lib/maintenance'
import { refreshMaintenanceSummary } from '../lib/maintenanceSummary'
import MaintenanceModal, { type MaintenanceMode } from './MaintenanceModal.vue'
import ThingTimeline from './ThingTimeline.vue'

// The Thing page's History card: what changed and what was done (its done
// maintenance entries, on the day each was done). The page owns the pager (it
// reloads the history after its own changes) and its filter; this card shows
// them, deletes entries, logs a done one ("+ Log") and edits or deletes a done
// one as maintenance (in edit mode, its row's pencil and bin), telling the page (its Maintenance card plans).
// `spent`: what the Thing's done maintenance cost, which the Maintenance tab says.
const props = defineProps<{
  thingId: string
  pager: CursorPager<ThingEvent>
  spent?: readonly MaintenanceSpent[]
}>()
const kind = defineModel<HistoryKind>('kind', { default: 'all' })
const emit = defineEmits<{ 'maintenance-changed': [] }>()

const toast = useToast()
const confirmAction = useConfirmAction()

const panelId = useId()

// The maintenance form: "+ Log" (a done entry, no plan) or a done entry's pencil.
// Made the first time it is asked for: most visits to a Thing log nothing.
const formMade = ref(false)
const formOpen = ref(false)
const formMode = ref<MaintenanceMode>('log')
const formEntry = ref<MaintenanceEntry | null>(null)

// The last few entries are enough most days; the rest are one tap away, and a
// new Thing on the page starts folded again.
const FOLDED = 5
const expanded = ref(false)

// Edits (fields, photos, documents, classes) are left out of the first tab
// outside the page's edit mode, which counts them instead: it is then
// "Important", and "All" in edit mode (the same filter, so nothing reloads).
// Changes shows them whatever the mode, and Maintenance has none.
const showEdits = useEditMode()
const hidesEdits = computed(() => kind.value === 'all' && !showEdits.value)
const kinds = computed<{ label: string; value: HistoryKind }[]>(() => [
  { label: showEdits.value ? 'All' : 'Important', value: 'all' },
  { label: 'Maintenance', value: 'maintenance' },
  { label: 'Changes', value: 'changes' },
])
const kindLabel = computed(() => kinds.value.find((tab) => tab.value === kind.value)?.label ?? '')
// An entry's actions (its pencil and bin, after its time) are edit mode's,
// with a mouse and on a touch screen alike; a viewer changes no entry.
const canEdit = useCanEdit()
const editing = computed(() => canEdit && showEdits.value)

// Entries deleted here leave the list at once; a failed delete brings the
// entry back where it was. The pager's own pages stay as loaded.
const deleted = shallowRef<ReadonlySet<string>>(new Set())
// The entry a delete is asked about; the question closes with the Thing it was asked on.
const asked = shallowRef<HistoryRows['rows'][number] | null>(null)
const confirming = ref(false)
watch(
  () => props.thingId,
  () => {
    deleted.value = new Set()
    expanded.value = false
    asked.value = null
    confirming.value = false
    formOpen.value = false
  },
)

const listed = computed(() =>
  historyRows(
    props.pager.items.value.filter((event) => !deleted.value.has(event.id)),
    !hidesEdits.value,
  ),
)
// The next page comes as the card's end nears, counted in the rows it shows:
// Important leaves the edits out, and a page of only edits adds none, which
// pauses the reading on "Load more" rather than walking the whole history.
const rowsPager = {
  hasMore: () => props.pager.hasMore.value,
  canAppend: () => props.pager.canAppend.value,
  loadingMore: () => props.pager.loadingMore.value,
  loadMoreError: () => props.pager.loadMoreError.value,
  append: () => props.pager.append(),
  items: () => listed.value.rows,
}
const timeline = computed(() =>
  listed.value.rows.map((row) => ({
    ...row,
    when: rowWhen(row),
    changeable: canEdit && !!row.maintenance,
  })),
)
// Folded once there is more than a fold's worth; short of it, the next page
// is read on (Important's first page may hold few rows, or none, but edits).
const folded = computed(
  () =>
    !expanded.value &&
    timeline.value.length >= FOLDED &&
    (timeline.value.length > FOLDED || props.pager.hasMore.value),
)
const shown = computed(() => (folded.value ? timeline.value.slice(0, FOLDED) : timeline.value))
const showAllText = computed(() =>
  props.pager.hasMore.value ? 'Show all history' : `Show all ${timeline.value.length}`,
)
const hiddenText = computed(() => {
  const count = listed.value.hiddenEdits
  return `${count} ${count === 1 ? 'edit' : 'edits'} hidden. Changes shows ${count === 1 ? 'it' : 'them'}.`
})
// The Maintenance tab adds what the done entries cost, the whole history's, loaded or not.
const hint = computed(() => {
  const counted = eventsHint.value
  const cost = kind.value === 'maintenance' ? spentText(props.spent ?? []) : ''
  return counted && cost ? `${counted} · ${cost}` : counted || cost
})
const eventsHint = computed(() => {
  if (props.pager.hasMore.value) return ''
  const count = timeline.value.length
  const hidden = listed.value.hiddenEdits
  // Nothing but hidden edits: the card itself says so.
  if (!count && hidden) return ''
  const shown = `${count} ${count === 1 ? 'event' : 'events'}`
  return hidden ? `${shown} · ${hidden} hidden` : shown
})

function setDeleted(ids: readonly string[], gone: boolean) {
  const next = new Set(deleted.value)
  for (const id of ids) {
    if (gone) next.add(id)
    else next.delete(id)
  }
  deleted.value = next
}

function remove(id: string) {
  const row = listed.value.rows.find((item) => item.id === id)
  if (!row) return
  if (row.maintenance) {
    void removeEntry(row.maintenance)
    return
  }
  asked.value = row
  confirming.value = true
}

async function openForm(mode: MaintenanceMode, entry: MaintenanceEntry | null = null) {
  formMode.value = mode
  formEntry.value = entry
  formMade.value = true
  // Made closed, then opened: the form fills itself in as it opens.
  await nextTick()
  formOpen.value = true
}

function edit(id: string) {
  const entry = listed.value.rows.find((item) => item.id === id)?.maintenance
  if (entry) void openForm('edit', entry)
}

/** Maintenance changed here: History, the Maintenance card and the nav's count follow. */
function maintenanceChanged() {
  void props.pager.reset()
  emit('maintenance-changed')
  void refreshMaintenanceSummary()
}

// A done entry is deleted as maintenance, as its card always did: asked
// about by name, gone for everyone.
async function removeEntry(entry: MaintenanceEntry) {
  const yes = await confirmAction({
    title: `Delete “${entry.title}”?`,
    content: `${entryMeta(entry)}. The entry goes for everyone in this workspace.`,
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  try {
    await api.deleteMaintenance(props.thingId, entry.id)
  } catch (error) {
    if (!isNotFoundFailure(error)) {
      toast.error(requestFailureMessage(error, 'The entry could not be deleted'))
      return
    }
  }
  maintenanceChanged()
}

async function removeConfirmed() {
  const row = asked.value
  asked.value = null
  if (!row) return
  // One request: the server deletes a save's entries together, those on a page not loaded yet too.
  setDeleted(row.ids, true)
  try {
    await api.deleteThingEvent(props.thingId, row.id)
  } catch (error) {
    // Not found: someone else deleted it already, which is what was asked.
    if (isNotFoundFailure(error)) return
    setDeleted(row.ids, false)
    toast.error(requestFailureMessage(error, 'The history entry could not be deleted'))
  }
}
</script>

<template>
  <Card>
    <CardHeader title="History" :hint="hint">
      <template v-if="canEdit" #actions>
        <Button size="small" variant="ghost" @click="void openForm('log')">
          <template #icon>
            <Icon :size="14"><icons.add /></Icon>
          </template>
          Log
        </Button>
      </template>
    </CardHeader>
    <CardContent class="t-history__tabs">
      <TextTabs v-model="kind" :tabs="kinds" :panel-id="panelId" aria-label="Show in History" />
    </CardContent>
    <div :id="panelId" role="tabpanel" class="t-history" :aria-label="`History: ${kindLabel}`">
      <LoadFailure
        v-if="pager.loadError.value"
        :message="pager.loadError.value"
        @retry="pager.reset"
      />
      <ThingTimeline
        v-if="timeline.length"
        :events="shown"
        :editing="editing"
        @delete="remove"
        @edit="edit"
      />
      <Loading v-else-if="pager.loading.value" compact />
      <p v-else-if="pager.loaded.value && listed.hiddenEdits" class="t-history__empty">
        {{ hiddenText }}
      </p>
      <p v-else-if="pager.loaded.value && !pager.hasMore.value" class="t-history__empty">
        {{ kind === 'maintenance' ? 'Nothing done yet.' : 'No entries left.' }}
      </p>
      <button
        v-if="folded"
        type="button"
        class="t-empty-action t-history__more"
        aria-label="Show all history"
        @click="expanded = true"
      >
        {{ showAllText }}
      </button>
      <AutoLoadMore v-else :pager="rowsPager" />
    </div>
    <!-- The page moves this card across its one-column breakpoint (ThingView):
         a dialog moved with it would leave the top layer, so they live on body. -->
    <Teleport to="body">
      <ConfirmDialog
        v-model:show="confirming"
        title="Delete this history entry?"
        content="The thing itself won't change."
        confirm-label="Delete"
        tone="danger"
        @confirm="removeConfirmed"
        @cancel="asked = null"
      />
      <MaintenanceModal
        v-if="formMade"
        v-model:show="formOpen"
        :thing-id="thingId"
        :entry="formEntry"
        :mode="formMode"
        @saved="maintenanceChanged"
      />
    </Teleport>
  </Card>
</template>

<style scoped>
/* The timeline's events carry their own 10px row padding. */
.t-history {
  padding: 4px var(--ik-card-inset, 20px);
}
.t-history__empty {
  margin: 10px 0;
  color: var(--color-text-muted);
  font-size: 14px;
}
/* The filter's tabs stand right above the entries, as the Maintenance card's did. */
.t-history__tabs {
  padding-bottom: 0;
}
/* Under the last shown entry, in line with the entries' text. */
.t-history__more {
  width: auto;
  margin: 2px 0 6px 38px;
  font-size: 12.5px;
}
</style>
