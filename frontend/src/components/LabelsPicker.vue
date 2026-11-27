<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { Button, Icon, InlineNotice, Loading, SearchInput } from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { ThingListItem } from '../api/contracts'
import ThingPath from './ThingPath.vue'
import ThingThumb from './ThingThumb.vue'

// The Labels page's search for what to print: Things and places found by a
// search (the Things search language: plain words, `tag:box`, `place:garage`),
// each added with Add, a place with everything anywhere in it with Add all
// inside. What is picked already says so.
const props = defineProps<{
  /** The ids picked already. */
  picked: ReadonlySet<string>
  /** Adding (a place's contents loading): the buttons wait. */
  busy?: boolean
}>()
const emit = defineEmits<{
  add: [thing: ThingListItem]
  addWithin: [place: ThingListItem]
}>()

const query = ref('')
const results = shallowRef<ThingListItem[]>([])
const state = ref<'idle' | 'loading' | 'ready' | 'failed'>('idle')
const failure = ref('')
const more = ref(false)
let timer: ReturnType<typeof setTimeout> | undefined
let asked = 0

async function search(text: string) {
  const mine = ++asked
  state.value = 'loading'
  try {
    const page = await api.listThings({ q: text, limit: 30 })
    if (mine !== asked) return
    results.value = page.items
    more.value = page.has_more
    state.value = 'ready'
  } catch (error) {
    if (mine !== asked) return
    failure.value = requestFailureMessage(error, 'The search did not work')
    state.value = 'failed'
  }
}
watch(query, (text) => {
  clearTimeout(timer)
  const trimmed = text.trim()
  if (!trimmed) {
    asked++
    results.value = []
    state.value = 'idle'
    return
  }
  timer = setTimeout(() => void search(trimmed), 250)
})
onBeforeUnmount(() => clearTimeout(timer))

const shown = computed(() =>
  results.value.map((one) => ({ thing: one, picked: props.picked.has(one.id) })),
)
</script>

<template>
  <div class="t-labels-picker">
    <SearchInput
      v-model="query"
      placeholder="Search things and places to add…"
      aria-label="Search things and places to add"
    />
    <Loading v-if="state === 'loading' && !results.length" label="Searching…" />
    <InlineNotice v-else-if="state === 'failed'" tone="error">{{ failure }}</InlineNotice>
    <p v-else-if="state === 'ready' && !results.length" class="t-labels-picker__none">
      Nothing found.
    </p>
    <section v-if="results.length" class="t-labels-picker__found" aria-label="Search results">
      <header class="t-labels-picker__head">
        <span>Found {{ results.length }}{{ more ? '+' : '' }}</span>
        <Button size="small" variant="ghost" @click="query = ''">Done</Button>
      </header>
      <ul class="t-labels-picker__results" aria-label="Found">
        <li v-for="one in shown" :key="one.thing.id" class="t-labels-picker__row">
          <ThingThumb
            v-if="one.thing.cover"
            :name="one.thing.name"
            :place="one.thing.is_place"
            :cover="one.thing.cover"
          />
          <span v-else class="t-labels-picker__glyph">
            <Icon :name="one.thing.is_place ? 'places' : 'tag'" />
          </span>
          <div class="t-labels-picker__copy">
            <strong>{{ one.thing.name }}</strong>
            <span class="t-labels-picker__meta">
              <span v-if="one.thing.asset_label">{{ one.thing.asset_label }}</span>
              <ThingPath v-if="one.thing.path.length" :path="one.thing.path" prefix="in" />
            </span>
          </div>
          <div class="t-labels-picker__actions">
            <Button
              v-if="one.thing.is_place"
              size="small"
              variant="quiet"
              :disabled="busy"
              :aria-label="`Add ${one.thing.name} and everything in it`"
              @click="emit('addWithin', one.thing)"
            >
              Add all inside
            </Button>
            <Button
              size="small"
              :variant="one.picked ? 'quiet' : 'soft'"
              :disabled="busy || one.picked"
              :aria-label="one.picked ? `${one.thing.name} is added` : `Add ${one.thing.name}`"
              @click="emit('add', one.thing)"
            >
              {{ one.picked ? 'Added' : 'Add' }}
            </Button>
          </div>
        </li>
      </ul>
      <p v-if="more" class="t-labels-picker__none t-labels-picker__more"
        >More are found: say more to narrow it.</p
      >
    </section>
  </div>
</template>

<style scoped>
.t-labels-picker {
  display: grid;
  gap: 10px;
  min-width: 0;
}
.t-labels-picker__found {
  display: grid;
  gap: 4px;
  min-width: 0;
  padding: 6px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  background: var(--color-surface-inset, var(--color-surface-2));
}
.t-labels-picker__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 4px 0 6px;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 600;
}
.t-labels-picker__glyph {
  display: grid;
  flex: none;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 8px;
  background: var(--color-surface-2, var(--color-surface-inset));
  color: var(--color-text-muted);
}
.t-labels-picker__more {
  padding: 0 6px 4px;
}
.t-labels-picker__results {
  display: grid;
  gap: 2px;
  max-height: 320px;
  margin: 0;
  padding: 0;
  overflow: auto;
  list-style: none;
}
.t-labels-picker__row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  padding: 6px 4px;
  border-radius: 8px;
}
.t-labels-picker__row:hover {
  background: var(--color-surface-hover, var(--color-surface-inset));
}
.t-labels-picker__copy {
  display: grid;
  flex: 1 1 auto;
  min-width: 0;
  font-size: 14px;
}
.t-labels-picker__copy strong {
  overflow: hidden;
  color: var(--color-text-strong);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-labels-picker__meta {
  display: flex;
  gap: 8px;
  min-width: 0;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12px;
  white-space: nowrap;
}
.t-labels-picker__actions {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 4px;
}
.t-labels-picker__none {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
</style>
