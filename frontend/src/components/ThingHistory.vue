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
  useConfirmAction,
} from '@inator/ui-kit'
import { isNotFoundFailure, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { ThingEvent } from '../api/contracts'
import { describeEvent, whenText } from '../lib/things'
import ThingTimeline from './ThingTimeline.vue'

// The Thing page's History card. The page owns the pager (it reloads the
// history after its own changes); this card shows it and deletes entries.
const props = defineProps<{ thingId: string; pager: CursorPager<ThingEvent> }>()

const confirmAction = useConfirmAction()
const message = useMessage()

// Entries deleted here leave the list at once; a failed delete brings the
// entry back where it was. The pager's own pages stay as loaded.
const deleted = shallowRef<ReadonlySet<string>>(new Set())
watch(
  () => props.thingId,
  () => {
    deleted.value = new Set()
  },
)

const events = computed(() =>
  props.pager.items.value.filter((event) => !deleted.value.has(event.id)),
)
const timeline = computed(() =>
  events.value.map((event) => ({
    id: event.id,
    ...describeEvent(event),
    when: whenText(event.created_at),
  })),
)
const hint = computed(() => {
  if (props.pager.hasMore.value) return ''
  const count = events.value.length
  return `${count} ${count === 1 ? 'event' : 'events'}`
})

function setDeleted(id: string, gone: boolean) {
  const next = new Set(deleted.value)
  if (gone) next.add(id)
  else next.delete(id)
  deleted.value = next
}

async function remove(id: string) {
  const confirmed = await confirmAction({
    title: 'Delete this history entry?',
    content: "The thing itself won't change.",
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!confirmed) return
  setDeleted(id, true)
  try {
    await api.deleteThingEvent(props.thingId, id)
  } catch (error) {
    // Not found: someone else deleted it already, which is what was asked.
    if (isNotFoundFailure(error)) return
    setDeleted(id, false)
    message.error(requestFailureMessage(error, 'The history entry could not be deleted'))
  }
}
</script>

<template>
  <PageCard flush>
    <SectionHeader title="History" :hint="hint" :flush="false" size="sm" />
    <div class="t-history">
      <InlineNotice v-if="pager.loadError.value" tone="error">{{
        pager.loadError.value
      }}</InlineNotice>
      <ThingTimeline v-if="timeline.length" :events="timeline" deletable @delete="remove" />
      <LoadingState v-else-if="pager.loading.value" size="compact" />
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
</style>
