<script setup lang="ts">
import { computed, ref, shallowRef, useId, watch } from 'vue'
import { NSwitch, useMessage } from 'naive-ui'
import {
  AutoLoadMore,
  type CursorPager,
  InlineNotice,
  LoadingState,
  PageCard,
  SectionHeader,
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

// The last few entries are enough most days; the rest are one tap away, and a
// new Thing on the page starts folded again.
const FOLDED = 5
const expanded = ref(false)

// Field edits are hidden until asked for, a choice this browser remembers for every Thing.
const editsChoice = useStoredChoice('thinginator.history.edits', ['hidden', 'shown'], 'hidden')
const editsLabel = useId()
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
    expanded.value = false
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
const folded = computed(
  () => !expanded.value && (timeline.value.length > FOLDED || props.pager.hasMore.value),
)
const shown = computed(() => (folded.value ? timeline.value.slice(0, FOLDED) : timeline.value))
const showAllText = computed(() =>
  props.pager.hasMore.value ? 'Show all history' : `Show all ${timeline.value.length}`,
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
  // One request: the server deletes a save's entries together, those on a page not loaded yet too.
  setDeleted(row.ids, true)
  try {
    await api.deleteThingEvent(props.thingId, row.id)
  } catch (error) {
    // Not found: someone else deleted it already, which is what was asked.
    if (isNotFoundFailure(error)) return
    setDeleted(row.ids, false)
    message.error(requestFailureMessage(error, 'The history entry could not be deleted'))
  }
}
</script>

<template>
  <PageCard flush>
    <SectionHeader title="History" :hint="hint" :flush="false" size="sm">
      <template #actions>
        <span class="t-history__edits">
          <span :id="editsLabel" class="t-history__edits-label" @click="showEdits = !showEdits"
            >Show edits</span
          >
          <n-switch v-model:value="showEdits" size="small" :aria-labelledby="editsLabel" />
        </span>
      </template>
    </SectionHeader>
    <div class="t-history">
      <InlineNotice v-if="pager.loadError.value" tone="error">{{
        pager.loadError.value
      }}</InlineNotice>
      <ThingTimeline v-if="timeline.length" :events="shown" deletable @delete="remove" />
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
      <button
        v-if="folded"
        type="button"
        class="t-empty-action t-history__more"
        aria-label="Show all history"
        @click="expanded = true"
      >
        {{ showAllText }}
      </button>
      <AutoLoadMore v-else :pager="pager" />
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
/* Under the last shown entry, in line with the entries' text. */
.t-history__more {
  width: auto;
  margin: 2px 0 6px 38px;
  font-size: 12.5px;
}
/* A header switch: its label beside it, quieter than the title. */
.t-history__edits {
  display: flex;
  align-items: center;
  gap: 8px;
}
.t-history__edits-label {
  color: var(--color-text-muted);
  font-size: 13px;
  white-space: nowrap;
  cursor: pointer;
  user-select: none;
}
</style>
