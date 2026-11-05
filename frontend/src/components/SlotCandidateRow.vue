<script setup lang="ts">
import { Icon } from '@inator/ui-kit/v2'
import { CheckmarkCircle, EllipseOutline } from '@vicons/ionicons5'
import { InteractiveRow, ToneChip } from '@inator/ui-kit'
import type { SlotCandidate } from '../api/contracts'
import ThingAvatar from './ThingAvatar.vue'
import ThingPath from './ThingPath.vue'

// One Thing the fill sheet offers: its name, where it is, whether filling
// moves it, and whether it is the one picked.
const props = defineProps<{
  candidate: SlotCandidate
  picked: boolean
  last: boolean
}>()
const emit = defineEmits<{ pick: [] }>()

// Taking a Thing out of another Thing (or its slot) is worth a flag; out of a
// box or a shelf it is just where it was kept.
function movesOut(): boolean {
  const candidate = props.candidate
  const holder = candidate.thing.path.at(-1)
  return candidate.will_move && (!!candidate.thing.slot_field_id || !holder?.is_place)
}
</script>

<template>
  <InteractiveRow :last="last" @activate="emit('pick')">
    <template #leading><ThingAvatar :name="candidate.thing.name" /></template>
    <span class="t-line t-strong">{{ candidate.thing.name }}</span>
    <span class="t-meta">
      <ThingPath v-if="candidate.thing.path.length" :path="candidate.thing.path" prefix="in" />
      <span v-else class="t-line">Top level</span>
      <ToneChip v-if="movesOut()" tone="warning" compact>will move</ToneChip>
    </span>
    <template #trailing>
      <Icon :size="20" :class="picked ? 't-brand' : 't-dim'">
        <CheckmarkCircle v-if="picked" />
        <EllipseOutline v-else />
      </Icon>
    </template>
  </InteractiveRow>
</template>
