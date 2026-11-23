<script setup lang="ts">
import { computed } from 'vue'
import { Button, Card, CardContent, CardHeader, Icon } from '@inator/ui-kit/v2'
import { cardTitle, type Lookup, lookupLine, moreInside, placeOf } from './useScan'

// A read code's Thing: its name, number and place, what is inside it, and
// Open (or, for no Thing, what tapping does instead). Scan another clears it.
const props = defineProps<{ entry: Lookup }>()
const emit = defineEmits<{ open: []; again: [] }>()

const SHOWN = 4
const thing = computed(() => props.entry.thing)
const line = computed(() => {
  if (props.entry.state !== 'found') return `Scanned · ${lookupLine(props.entry)}`
  const where = thing.value ? placeOf(thing.value) : ''
  return where ? `Scanned · ${where}` : 'Scanned'
})
// 27 inside: HDMI cable · USB-C charger · … and 23 more
const insideLine = computed(() => {
  const total = props.entry.insideTotal ?? 0
  if (!total) return 'Nothing inside'
  const names = (props.entry.inside ?? []).slice(0, SHOWN).map((one) => one.name)
  const more = moreInside(props.entry) + Math.max(0, (props.entry.inside?.length ?? 0) - SHOWN)
  return `${total} inside: ${names.join(' · ')}${more > 0 ? ` and ${more} more` : ''}`
})
</script>

<template>
  <Card as="section" aria-label="Scanned">
    <CardHeader :title="cardTitle(entry)" :description="line" :aside="thing?.asset_label ?? ''">
      <template #icon><Icon name="success" /></template>
    </CardHeader>
    <CardContent>
      <p v-if="entry.state === 'found'" class="t-meta t-result__inside">{{ insideLine }}</p>
      <div class="t-result__actions">
        <Button @click="emit('again')">Scan another</Button>
        <Button variant="primary" :disabled="entry.state === 'loading'" @click="emit('open')">
          Open
          <template #icon-end><Icon name="next" /></template>
        </Button>
      </div>
    </CardContent>
  </Card>
</template>

<style scoped>
/* A long unbroken name (a serial, a model code) breaks rather than widen
   the card: t-meta is a flex box, whose text is no narrower than its
   longest word otherwise. */
.t-result__inside {
  margin: 0 0 12px;
  overflow-wrap: anywhere;
}
.t-result__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
