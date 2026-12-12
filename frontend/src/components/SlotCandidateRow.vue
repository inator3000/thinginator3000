<script setup lang="ts">
import { Row, ToneChip } from '@inator3000/ui-kit/v2'
import type { SlotCandidate } from '../api/contracts'
import ThingThumb from './ThingThumb.vue'
import ThingPath from './ThingPath.vue'

// One Thing the fill sheet offers: its name, where it is, whether filling
// moves it, and whether it is the one picked (the kit's row draws the check).
const props = defineProps<{
  candidate: SlotCandidate
  picked: boolean
}>()
const emit = defineEmits<{ pick: [] }>()

// Taking a Thing out of where it is is worth a flag.
function movesOut(): boolean {
  return props.candidate.will_move
}
</script>

<template>
  <Row :selected="picked" @activate="emit('pick')">
    <template #leading>
      <ThingThumb :name="candidate.thing.name" :cover="candidate.thing.cover" />
    </template>
    <span class="t-line t-strong">{{ candidate.thing.name }}</span>
    <span class="t-meta">
      <ThingPath v-if="candidate.thing.path.length" :path="candidate.thing.path" prefix="in" />
      <span v-else class="t-line">Top level</span>
      <ToneChip v-if="movesOut()" tone="warning" compact>will move</ToneChip>
    </span>
  </Row>
</template>
