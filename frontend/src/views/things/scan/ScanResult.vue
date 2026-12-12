<script setup lang="ts">
import { Button, Card, CardContent, CardHeader, Icon } from '@inator3000/ui-kit/v2'
import { cardTitle, type Lookup, lookupLine } from './useScan'

// A read code while it is looked up, or one that found no Thing (a Thing
// found opens at once): what it is, why, and Open for what tapping does
// instead (its label's page, the other workspace). Scan another clears it.
defineProps<{ entry: Lookup }>()
const emit = defineEmits<{ open: []; again: [] }>()
</script>

<template>
  <Card as="section" aria-label="Scanned">
    <CardHeader :title="cardTitle(entry)" :description="`Scanned · ${lookupLine(entry)}`">
      <template #icon><Icon name="scan" /></template>
    </CardHeader>
    <CardContent>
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
.t-result__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
