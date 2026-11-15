<script setup lang="ts">
import { computed, ref } from 'vue'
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
  Loading,
  Row,
  RowTile,
  ToneChip,
  useConfirmAction,
  useScopedLoader,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { MaintenanceEntry, MaintenanceSpent } from '../api/contracts'
import { useCanEdit, useEditMode } from '../lib/editMode'
import { useSideCard } from '../lib/sideColumn'
import { dueState, entryMeta, spentText } from '../lib/maintenance'
import MaintenanceModal from './MaintenanceModal.vue'

// A Thing's maintenance: planned entries on top, then what was done.
const props = defineProps<{ thingId: string }>()
const emit = defineEmits<{ changed: [] }>()

// In view mode the card lists entries and nothing else: no add, no card without any.
const edit = useEditMode()
// A viewer reads the entries: no menu, and a row opens nothing.
const canEdit = useCanEdit()
const entries = ref<MaintenanceEntry[]>([])
const spent = ref<MaintenanceSpent[]>([])
const limit = ref(500)
const modalOpen = ref(false)
const editing = ref<MaintenanceEntry | null>(null)
const markingDone = ref(false)
const actionError = ref('')
const confirmAction = useConfirmAction()

const loader = useScopedLoader({
  scope: () => props.thingId || null,
  load: (id: string, { signal }) => api.maintenance(id, { signal }),
  apply: (loaded) => {
    entries.value = loaded.items
    spent.value = loaded.spent
    limit.value = loaded.limit
  },
  reset: () => {
    entries.value = []
    spent.value = []
    actionError.value = ''
  },
  errorMessage: (error) => requestFailureMessage(error, 'Maintenance could not be loaded'),
})

// The page's side column waits for the first load: a spinner alone opens none.
useSideCard(() => edit.value || !!entries.value.length || !!loader.error.value)

const hint = computed(
  () => spentText(spent.value) || (entries.value.length ? String(entries.value.length) : ''),
)

function open(entry: MaintenanceEntry | null, done = false) {
  editing.value = entry
  markingDone.value = done
  modalOpen.value = true
}

async function saved() {
  await loader.load()
  emit('changed')
}

function menu(entry: MaintenanceEntry): ActionMenuOption[] {
  return [
    ...(entry.done_on ? [] : [{ key: 'done', label: 'Mark done' }]),
    { key: 'edit', label: 'Edit' },
    { key: 'delete', label: 'Delete', tone: 'danger' },
  ]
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
  if (action === 'done') open(entry, true)
  else if (action === 'edit') open(entry)
  else if (action === 'delete') void remove(entry)
}
</script>

<template>
  <Card v-show="edit || entries.length || loader.loading.value || loader.error.value">
    <CardHeader title="Maintenance" :hint="hint">
      <template v-if="edit" #actions>
        <CardAction label="Add maintenance" :disabled="entries.length >= limit" @click="open(null)">
          <icons.add />
        </CardAction>
      </template>
    </CardHeader>
    <CardContent v-if="loader.loading.value && !entries.length">
      <Loading compact />
    </CardContent>
    <CardContent v-else-if="loader.error.value">
      <InlineNotice tone="error">{{ loader.error.value }}</InlineNotice>
    </CardContent>
    <CardEmpty v-else-if="!entries.length" @click="open(null)">Add maintenance</CardEmpty>
    <CardRows v-else>
      <Row
        v-for="entry in entries"
        :key="entry.id"
        :interactive="canEdit"
        @activate="canEdit && open(entry)"
      >
        <template #leading>
          <RowTile
            :class="
              entry.done_on
                ? 't-maint__icon--done'
                : `t-maint__icon--${dueState(entry)?.tone ?? 'info'}`
            "
          >
            <icons.success v-if="entry.done_on" />
            <icons.maintenance v-else />
          </RowTile>
        </template>
        <span class="t-strong t-clamp-2">{{ entry.title }}</span>
        <span class="t-meta t-maint__meta">
          <ToneChip v-if="dueState(entry)" :tone="dueState(entry)?.tone" compact>{{
            dueState(entry)?.text
          }}</ToneChip>
          <span class="t-maint__when">{{ entryMeta(entry) }}</span>
        </span>
        <template v-if="canEdit" #actions>
          <ActionMenu
            :options="menu(entry)"
            :aria-label="`${entry.title} actions`"
            @select="(key: string | number) => onMenu(entry, key)"
          />
        </template>
      </Row>
    </CardRows>
    <CardContent v-if="actionError">
      <InlineNotice tone="error">{{ actionError }}</InlineNotice>
    </CardContent>
    <MaintenanceModal
      v-model:show="modalOpen"
      :thing-id="thingId"
      :entry="editing"
      :mark-done="markingDone"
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
.t-maint__icon--done {
  color: var(--thing-ok);
}
</style>
