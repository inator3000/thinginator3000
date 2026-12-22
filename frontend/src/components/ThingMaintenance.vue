<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ActionMenu,
  type ActionMenuOption,
  Card,
  CardAction,
  CardContent,
  CardEmpty,
  CardHeader,
  CardRows,
  icons,
  InlineNotice,
  LoadFailure,
  Loading,
  Row,
  RowTile,
  ToneChip,
  useConfirmAction,
  useScopedLoader,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { MaintenanceEntry, MaintenanceSeries, MaintenanceSpent } from '../api/contracts'
import { useCanEdit, useEditMode } from '../lib/editMode'
import { refreshMaintenanceSummary } from '../lib/maintenanceSummary'
import { useSideCard } from '../lib/sideColumn'
import { dayKey, dueState, entryMeta } from '../lib/maintenance'
import { repeatText } from '../lib/recurrence'
import MaintenanceModal, { type MaintenanceMode } from './MaintenanceModal.vue'

// A Thing's maintenance plan: what is scheduled (the soonest first) and the
// series waiting for their next one. What was done stands in the Thing's
// History, and so does what it cost: `spent` hands the totals to the page for
// History's Maintenance tab. `version`: the page counts up when History changed maintenance.
const props = defineProps<{ thingId: string; version?: number }>()
const emit = defineEmits<{ changed: []; spent: [spent: MaintenanceSpent[]] }>()

// In view mode the card lists entries and nothing else: no add, no card without any.
const edit = useEditMode()
// A viewer reads the entries: no menu, and a row opens nothing.
const canEdit = useCanEdit()
const entries = ref<MaintenanceEntry[]>([])
const series = ref<MaintenanceSeries[]>([])
const limit = ref(500)
const modalOpen = ref(false)
const editing = ref<MaintenanceEntry | null>(null)
const editingSeries = ref<MaintenanceSeries | null>(null)
const mode = ref<MaintenanceMode>('add')
const actionError = ref('')
const confirmAction = useConfirmAction()

const loader = useScopedLoader({
  scope: () => props.thingId || null,
  load: (id: string, { signal }) => api.maintenance(id, { signal }),
  apply: (loaded) => {
    entries.value = loaded.items
    series.value = loaded.series ?? []
    emit('spent', loaded.spent)
    limit.value = loaded.limit
  },
  reset: () => {
    entries.value = []
    series.value = []
    emit('spent', [])
    actionError.value = ''
  },
  errorMessage: (error) => requestFailureMessage(error, 'Maintenance could not be loaded'),
})

watch(
  () => props.version,
  () => void loader.load(),
)

const seriesById = computed(() => new Map(series.value.map((item) => [item.id, item])))
// What is still to do; the done and skipped ones are History's.
const shown = computed(() => entries.value.filter((entry) => !entry.done_on && !entry.skipped_on))
// A series whose open entry was deleted waits here for its next one.
const waiting = computed(() => series.value.filter((item) => !item.open_id))
const planned = computed(() => shown.value.length + waiting.value.length)

// The page's side column waits for the first load: a spinner alone opens none.
useSideCard(() => edit.value || !!planned.value || !!loader.error.value)

// The card counts what is planned; what was spent is History's, next to the done entries.
const hint = computed(() => (planned.value ? String(planned.value) : ''))

function seriesOf(entry: MaintenanceEntry): MaintenanceSeries | null {
  return entry.series_id ? (seriesById.value.get(entry.series_id) ?? null) : null
}

function open(
  entry: MaintenanceEntry | null,
  how: MaintenanceMode = entry ? 'edit' : 'add',
  of: MaintenanceSeries | null = entry ? seriesOf(entry) : null,
) {
  editing.value = entry
  editingSeries.value = of
  mode.value = how
  modalOpen.value = true
}

async function saved() {
  await loader.load()
  emit('changed')
  void refreshMaintenanceSummary()
}

function menu(entry: MaintenanceEntry): ActionMenuOption[] {
  const repeating = !!seriesOf(entry)
  return [
    { key: 'done', label: 'Mark done' },
    ...(repeating ? [{ key: 'skip', label: 'Skip' }] : []),
    { key: 'postpone', label: 'Postpone' },
    { key: 'edit', label: 'Edit' },
    ...(repeating
      ? [
          { key: 'repeat', label: 'Edit repeat' },
          { key: 'stop', label: 'Stop repeating', tone: 'danger' as const },
        ]
      : []),
    { key: 'delete', label: 'Delete', tone: 'danger' },
  ]
}

function waitingMenu(): ActionMenuOption[] {
  return [
    { key: 'plan', label: 'Plan the next one' },
    { key: 'repeat', label: 'Edit repeat' },
    { key: 'stop', label: 'Stop repeating', tone: 'danger' },
  ]
}

async function run(failureText: string, action: () => Promise<unknown>) {
  actionError.value = ''
  try {
    await action()
    await saved()
  } catch (error) {
    actionError.value = requestFailureMessage(error, failureText)
  }
}

async function skip(entry: MaintenanceEntry) {
  const yes = await confirmAction({
    title: `Skip “${entry.title}”?`,
    content: 'This one goes to the history as skipped, and the next one is planned.',
    confirmLabel: 'Skip',
  })
  if (!yes) return
  await run('The entry could not be skipped', () =>
    api.skipMaintenance(props.thingId, entry.id, dayKey(new Date())),
  )
}

async function stop(of: MaintenanceSeries) {
  const yes = await confirmAction({
    title: `Stop repeating “${of.title}”?`,
    content: 'Its next planned entry is deleted; what was done stays in the history.',
    confirmLabel: 'Stop repeating',
    tone: 'danger',
  })
  if (!yes) return
  await run('Repeating could not be stopped', () =>
    api.deleteMaintenanceSeries(props.thingId, of.id),
  )
}

async function remove(entry: MaintenanceEntry) {
  const yes = await confirmAction({
    title: `Delete “${entry.title}”?`,
    content: `${entryMeta(entry)}. The entry goes for everyone in this workspace.`,
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  actionError.value = ''
  try {
    await api.deleteMaintenance(props.thingId, entry.id)
    await saved()
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The entry could not be deleted')
  }
}

function onMenu(entry: MaintenanceEntry, key: string | number) {
  const action = String(key)
  const of = seriesOf(entry)
  if (action === 'done') open(entry, 'done')
  else if (action === 'skip') void skip(entry)
  else if (action === 'postpone') open(entry, 'postpone')
  else if (action === 'edit') open(entry)
  else if (action === 'repeat' && of) open(null, 'repeat', of)
  else if (action === 'stop' && of) void stop(of)
  else if (action === 'delete') void remove(entry)
}

function onWaitingMenu(of: MaintenanceSeries, key: string | number) {
  const action = String(key)
  if (action === 'plan') open(null, 'postpone', of)
  else if (action === 'repeat') open(null, 'repeat', of)
  else if (action === 'stop') void stop(of)
}
</script>

<template>
  <Card v-show="edit || planned || loader.loading.value || loader.error.value">
    <CardHeader title="Maintenance" :hint="hint">
      <template v-if="edit" #actions>
        <CardAction label="Add maintenance" :disabled="entries.length >= limit" @click="open(null)">
          <icons.add />
        </CardAction>
      </template>
    </CardHeader>
    <CardContent v-if="loader.loading.value && !entries.length && !series.length">
      <Loading compact />
    </CardContent>
    <CardContent v-else-if="loader.error.value">
      <LoadFailure :message="loader.error.value" @retry="loader.load" />
    </CardContent>
    <CardEmpty v-else-if="!planned" @click="open(null)">Add maintenance</CardEmpty>
    <template v-else>
      <CardRows aria-label="Scheduled">
        <Row
          v-for="entry in shown"
          :key="entry.id"
          :interactive="canEdit"
          @activate="canEdit && open(entry)"
        >
          <template #leading>
            <RowTile :class="`t-maint__icon--${dueState(entry)?.tone ?? 'info'}`">
              <icons.maintenance />
            </RowTile>
          </template>
          <span class="t-strong t-clamp-2">{{ entry.title }}</span>
          <span class="t-meta t-maint__meta">
            <ToneChip v-if="dueState(entry)" :tone="dueState(entry)?.tone" compact>{{
              dueState(entry)?.text
            }}</ToneChip>
            <ToneChip v-if="seriesOf(entry)" tone="info" compact
              >↻ {{ repeatText(seriesOf(entry)!) }}</ToneChip
            >
            <span class="t-maint__when">{{ entryMeta(entry) }}</span>
          </span>
          <span v-if="entry.notes" class="t-line t-note-line">{{ entry.notes }}</span>
          <template v-if="canEdit" #actions>
            <ActionMenu
              variant="quiet"
              :options="menu(entry)"
              :aria-label="`${entry.title} actions`"
              @select="(key: string | number) => onMenu(entry, key)"
            />
          </template>
        </Row>
        <template v-if="waiting.length">
          <Row v-for="item in waiting" :key="item.id">
            <template #leading>
              <RowTile class="t-maint__icon--skipped"><icons.maintenance /></RowTile>
            </template>
            <span class="t-strong t-clamp-2">{{ item.title }}</span>
            <span class="t-meta t-maint__meta">
              <ToneChip tone="info" compact>↻ {{ repeatText(item) }}</ToneChip>
              <span class="t-maint__when">Nothing planned</span>
            </span>
            <template v-if="canEdit" #actions>
              <ActionMenu
                variant="quiet"
                :options="waitingMenu()"
                :aria-label="`${item.title} actions`"
                @select="(key: string | number) => onWaitingMenu(item, key)"
              />
            </template>
          </Row>
        </template>
      </CardRows>
    </template>
    <CardContent v-if="actionError">
      <InlineNotice tone="error">{{ actionError }}</InlineNotice>
    </CardContent>
    <MaintenanceModal
      v-model:show="modalOpen"
      :thing-id="thingId"
      :entry="editing"
      :series="editingSeries"
      :mode="mode"
      @saved="saved"
    />
  </Card>
</template>

<style scoped>
/* The day and cost wrap under the chip rather than vanish on a phone. */
.t-maint__meta {
  flex-wrap: wrap;
}
.t-maint__when {
  min-width: 0;
  overflow-wrap: anywhere;
}
.t-maint__icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px solid var(--color-border);
  border-radius: 9px;
  background: var(--color-surface-2);
  color: var(--color-text-muted);
}
.t-maint__icon--danger {
  color: var(--color-danger);
}
.t-maint__icon--warning {
  color: var(--color-warning);
}
.t-maint__icon--info {
  color: var(--thing-info);
}
.t-maint__icon--skipped {
  color: var(--color-text-muted);
}
</style>
