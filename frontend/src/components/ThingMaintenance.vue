<script setup lang="ts">
import { computed, ref } from 'vue'
import { NIcon } from 'naive-ui'
import { AddOutline, BuildOutline, CheckmarkCircleOutline } from '@vicons/ionicons5'
import {
  ActionMenu,
  CardAction,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  PageCard,
  SectionHeader,
  ToneChip,
  useScopedLoader,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { MaintenanceEntry, MaintenanceSpent } from '../api/contracts'
import { useEditMode } from '../lib/editMode'
import { dueState, entryMeta, spentText } from '../lib/maintenance'
import MaintenanceModal from './MaintenanceModal.vue'

// A Thing's maintenance: planned entries on top, then what was done.
const props = defineProps<{ thingId: string }>()
const emit = defineEmits<{ changed: [] }>()

// In view mode the card lists entries and nothing else: no add, no card without any.
const edit = useEditMode()
const entries = ref<MaintenanceEntry[]>([])
const spent = ref<MaintenanceSpent[]>([])
const limit = ref(500)
const modalOpen = ref(false)
const editing = ref<MaintenanceEntry | null>(null)
const markingDone = ref(false)
const actionError = ref('')
const confirming = ref<string | null>(null)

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

function menu(entry: MaintenanceEntry) {
  return [
    ...(entry.done_on ? [] : [{ key: 'done', label: 'Mark done' }]),
    { key: 'edit', label: 'Edit' },
    { key: 'delete', label: confirming.value === entry.id ? 'Delete — sure?' : 'Delete' },
  ]
}

async function onMenu(entry: MaintenanceEntry, key: string | number) {
  const action = String(key)
  if (action === 'done') open(entry, true)
  else if (action === 'edit') open(entry)
  else if (action === 'delete') {
    if (confirming.value !== entry.id) {
      confirming.value = entry.id
      return
    }
    confirming.value = null
    actionError.value = ''
    try {
      await api.deleteMaintenance(props.thingId, entry.id)
      await saved()
    } catch (error) {
      actionError.value = requestFailureMessage(error, 'The entry could not be deleted')
    }
  }
}
</script>

<template>
  <PageCard v-show="edit || entries.length || loader.loading.value || loader.error.value" flush>
    <SectionHeader title="Maintenance" :hint="hint" :flush="false" size="sm">
      <template v-if="edit" #actions>
        <CardAction
          label="Add maintenance"
          :icon="AddOutline"
          :disabled="entries.length >= limit"
          @click="open(null)"
        />
      </template>
    </SectionHeader>
    <LoadingState v-if="loader.loading.value && !entries.length" size="compact" />
    <div v-else-if="loader.error.value" class="t-inset">
      <InlineNotice tone="error">{{ loader.error.value }}</InlineNotice>
    </div>
    <div v-else-if="!entries.length" class="t-inset">
      <button type="button" class="t-empty-action" @click="open(null)">
        <n-icon :size="15" class="t-brand"><AddOutline /></n-icon>
        <span>Add maintenance</span>
      </button>
    </div>
    <InteractiveRow
      v-for="(entry, index) in entries"
      :key="entry.id"
      :last="index === entries.length - 1"
      actions-on-mobile
      @activate="open(entry)"
    >
      <template #leading>
        <span
          class="t-maint__icon"
          :class="
            entry.done_on ? 't-maint__icon--done' : `t-maint__icon--${dueState(entry)?.tone ?? 'info'}`
          "
        >
          <n-icon :size="17">
            <CheckmarkCircleOutline v-if="entry.done_on" />
            <BuildOutline v-else />
          </n-icon>
        </span>
      </template>
      <span class="t-strong t-clamp-2">{{ entry.title }}</span>
      <span class="t-meta t-maint__meta">
        <ToneChip v-if="dueState(entry)" :tone="dueState(entry)?.tone" compact>{{
          dueState(entry)?.text
        }}</ToneChip>
        <span class="t-maint__when">{{ entryMeta(entry) }}</span>
      </span>
      <template #actions>
        <ActionMenu
          :options="menu(entry)"
          :aria-label="`${entry.title} actions`"
          @select="(key: string | number) => onMenu(entry, key)"
        />
      </template>
    </InteractiveRow>
    <div v-if="actionError" class="t-inset">
      <InlineNotice tone="error">{{ actionError }}</InlineNotice>
    </div>
    <MaintenanceModal
      v-model:show="modalOpen"
      :thing-id="thingId"
      :entry="editing"
      :mark-done="markingDone"
      @saved="saved"
    />
  </PageCard>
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
