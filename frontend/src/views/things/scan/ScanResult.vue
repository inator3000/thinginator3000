<script setup lang="ts">
import { computed } from 'vue'
import { Button, Icon } from '@inator/ui-kit/v2'
import { cardTitle, type Lookup, lookupLine, moreInside, placeOf } from './useScan'

// A read code's Thing: its name, number and place, what is inside it, and
// Open (or, for no Thing, what tapping does instead). Scan another clears it.
const props = defineProps<{ entry: Lookup }>()
const emit = defineEmits<{ open: []; again: [] }>()

const thing = computed(() => props.entry.thing)
const where = computed(() => (thing.value ? placeOf(thing.value) : ''))
const insideLine = computed(() => {
  const total = props.entry.insideTotal ?? 0
  return total ? `${total} inside` : 'Nothing inside'
})
</script>

<template>
  <section class="t-result" aria-label="Scanned">
    <div class="t-result__head">
      <span class="t-result__badge"><Icon name="success" /></span>
      <div class="t-result__titles">
        <div class="t-result__kicker">Scanned</div>
        <div class="t-result__name">{{ cardTitle(entry) }}</div>
      </div>
      <span v-if="thing?.asset_label" class="t-result__number">{{ thing.asset_label }}</span>
    </div>
    <div v-if="entry.state === 'found'" class="t-result__meta">
      <span v-if="where">{{ where }}</span>
      <span>{{ insideLine }}</span>
    </div>
    <div v-else class="t-result__meta">{{ lookupLine(entry) }}</div>
    <ul v-if="entry.inside?.length" class="t-result__inside">
      <li v-for="one in entry.inside.slice(0, 4)" :key="one.id">{{ one.name }}</li>
      <li
        v-if="moreInside(entry) + Math.max(0, entry.inside.length - 4) > 0"
        class="t-result__more"
      >
        and {{ moreInside(entry) + Math.max(0, entry.inside.length - 4) }} more
      </li>
    </ul>
    <div class="t-result__actions">
      <Button @click="emit('again')">Scan another</Button>
      <Button variant="primary" :disabled="entry.state === 'loading'" @click="emit('open')">
        Open
        <template #icon-end><Icon name="next" /></template>
      </Button>
    </div>
  </section>
</template>

<style scoped>
.t-result {
  display: grid;
  gap: 10px;
  padding: 14px 16px;
  border: 1px solid var(--color-border);
  border-radius: 14px;
  background: var(--color-surface-raised);
  box-shadow: 0 8px 28px rgb(0 0 0 / 0.18);
}
.t-result__head {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.t-result__badge {
  display: grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: color-mix(in srgb, var(--color-success) 18%, transparent);
  color: var(--color-success);
}
.t-result__titles {
  flex: 1 1 auto;
  min-width: 0;
}
.t-result__kicker {
  color: var(--color-text-dim);
  font-size: 12px;
}
.t-result__name {
  overflow: hidden;
  color: var(--color-text-strong);
  font-size: 16px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-result__number {
  flex: none;
  padding: 2px 8px;
  border-radius: 6px;
  background: var(--color-surface-inset);
  font-family: var(--inator-font-mono, ui-monospace, monospace);
  font-size: 13px;
  font-weight: 700;
}
.t-result__meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-result__inside {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-result__inside li {
  max-width: 100%;
  overflow: hidden;
  padding: 3px 9px;
  border-radius: 999px;
  background: var(--color-surface-inset);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-result__inside .t-result__more {
  background: none;
  color: var(--color-text-dim);
}
.t-result__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
