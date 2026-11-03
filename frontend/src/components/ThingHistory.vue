<script setup lang="ts">
import { computed, shallowRef, watch } from 'vue'
import { useMessage } from 'naive-ui'
import {
  AutoLoadMore,
  type CursorPager,
  InlineNotice,
  LoadingState,
  PageCard,
  SectionHeader,
  ToggleField,
  useConfirmAction,
  useStoredChoice,
} from '@inator/ui-kit'
import { isNotFoundFailure, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { ThingEvent } from '../api/contracts'
import { historyRows } from '../lib/history'
import { whenText } from '../lib/things'
import ThingTimeline from './ThingTimeline.vue'

// The Thing page's History card. The page owns the pager (it reloads the
// history after its own changes); this card shows it and deletes entries.
const props = defineProps<{ thingId: string; pager: CursorPager<ThingEvent> }>()

const confirmAction = useConfirmAction()
const message = useMessage()

// Field edits are hidden until asked for, a choice this browser remembers for every Thing.
const editsChoice = useStoredChoice('thinginator.history.edits', ['hidden', 'shown'], 'hidden')
const showEdits = computed({
  get: () => editsChoice.value === 'shown',
  set: (shown: boolean) => {
    editsChoice.value = shown ? 'shown' : 'hidden'
  },
})

// Entries deleted here leave the list at once; a failed delete brings the
// entry back where it was. The pager's own pages stay as loaded.
const deleted = shallowRef<ReadonlySet<string>>(new Set())
watch(
  () => props.thingId,
  () => {
    deleted.value = new Set()
  },
)

const listed = computed(() =>
  historyRows(
    props.pager.items.value.filter((event) => !deleted.value.has(event.id)),
    showEdits.value,
  ),
)
const timeline = computed(() =>
  listed.value.rows.map((row) => ({ ...row, when: whenText(row.at) })),
)
const hiddenText = computed(() => {
  const count = listed.value.hiddenEdits
  return `${count} ${count === 1 ? 'edit' : 'edits'} hidden`
})
const hint = computed(() => {
  if (props.pager.hasMore.value) return ''
  const count = timeline.value.length
  const hidden = listed.value.hiddenEdits
  // Nothing but hidden edits: the card itself says so.
  if (!count && hidden) return ''
  const shown = `${count} ${count === 1 ? 'event' : 'events'}`
  // Short: on a phone the hint shares the header with the switch.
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

async function remove(id: string) {
  const row = listed.value.rows.find((item) => item.id === id)
  if (!row) return
  const confirmed = await confirmAction({
    title: 'Delete this history entry?',
    content: "The thing itself won't change.",
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!confirmed) return
  // A save's row goes with all its entries.
  setDeleted(row.ids, true)
  const results = await Promise.allSettled(
    row.ids.map((entry) => api.deleteThingEvent(props.thingId, entry)),
  )
  // Not found: someone else deleted it already, which is what was asked.
  const failed = row.ids.filter((_entry, index) => {
    const result = results[index]
    return result?.status === 'rejected' && !isNotFoundFailure(result.reason)
  })
  if (!failed.length) return
  setDeleted(failed, false)
  const reason = results.find(
    (result): result is PromiseRejectedResult =>
      result.status === 'rejected' && !isNotFoundFailure(result.reason),
  )?.reason
  message.error(requestFailureMessage(reason, 'The history entry could not be deleted'))
}
</script>

<template>
  <PageCard flush>
    <SectionHeader title="History" :hint="hint" :flush="false" size="sm">
      <template #actions>
        <ToggleField v-model="showEdits" class="t-history__edits" label="Show edits" size="small" />
      </template>
    </SectionHeader>
    <div class="t-history">
      <InlineNotice v-if="pager.loadError.value" tone="error">{{
        pager.loadError.value
      }}</InlineNotice>
      <ThingTimeline v-if="timeline.length" :events="timeline" deletable @delete="remove" />
      <LoadingState v-else-if="pager.loading.value" size="compact" />
      <p
        v-else-if="pager.loaded.value && !pager.hasMore.value && listed.hiddenEdits"
        class="t-history__empty"
      >
        {{ hiddenText }}
      </p>
      <p v-else-if="pager.loaded.value && !pager.hasMore.value" class="t-history__empty">
        No entries left.
      </p>
      <AutoLoadMore :pager="pager" />
    </div>
  </PageCard>
</template>

<style scoped>
/* The timeline's events carry their own 10px row padding. */
.t-history {
  padding: 4px var(--inator-page-card-padding, 20px);
}
.t-history__empty {
  margin: 10px 0;
  color: var(--color-text-muted);
  font-size: 14px;
}
/* The switch sits in the header as a label and a switch, without the field's box. */
.t-history__edits.inator-toggle-field {
  gap: 8px;
  padding: 0;
  border: 0;
  background: none;
}
.t-history__edits :deep(.inator-toggle-field__label) {
  color: var(--color-text-muted);
  font-weight: 500;
  white-space: nowrap;
}
</style>
