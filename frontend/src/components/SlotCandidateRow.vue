<script setup lang="ts">
import { computed } from 'vue'
import { Row, ToneChip } from '@inator3000/ui-kit/v2'
import type { SlotCandidate } from '../api/contracts'
import { quantityMark } from '../lib/things'
import ThingThumb from './ThingThumb.vue'
import ThingPath from './ThingPath.vue'

// One Thing the fill sheet offers: its name, how many, where it is (and the
// slot it fills there), what filling does to it, and whether it is the one
// picked (the kit's row draws the check).
const props = defineProps<{
  candidate: SlotCandidate
  picked: boolean
  /** The slot being filled ("Fans"), said to a screen reader with "takes one". */
  slotName: string
}>()
const emit = defineEmits<{ pick: [] }>()

const quantity = computed(() => props.candidate.thing.quantity ?? 1)
// How many, as the Things list marks it ("×14").
const quantityText = computed(() => (quantity.value > 1 ? quantityMark(quantity.value) : ''))
// Of several, one is split off into the slot and the rest stay: nothing moves
// as a whole. Of one, taking it out of where it is is worth a flag. So
// "takes one" is in the kit's info tone and "will move" in its amber warning:
// side by side in one list, the two must not read as the same note.
const takesOne = computed(() => quantity.value > 1)
const movesOut = computed(() => !takesOne.value && props.candidate.will_move)
</script>

<template>
  <Row :selected="picked" @activate="emit('pick')">
    <template #leading>
      <ThingThumb :name="candidate.thing.name" :cover="candidate.thing.cover" />
    </template>
    <span class="t-line t-strong">{{ candidate.thing.name }}</span>
    <span class="t-meta" :class="{ 'f-cand__meta--slot': candidate.slot_name }">
      <span v-if="quantityText" class="t-mono t-dim" :title="`Quantity: ${quantity}`">{{
        quantityText
      }}</span>
      <ThingPath v-if="candidate.thing.path.length" :path="candidate.thing.path" prefix="in" />
      <span v-else class="t-line">Top level</span>
      <span v-if="candidate.slot_name" class="f-cand__slot" :title="candidate.slot_name"
        >· {{ candidate.slot_name }}</span
      >
    </span>
    <!-- What picking it does, at the row's end before the kit's check and on
         its middle, not down on the meta line: the name and the meta line
         take the rest of the row and are cut short of it. -->
    <template v-if="takesOne || movesOut" #trailing>
      <ToneChip v-if="takesOne" tone="info" compact>
        <span aria-hidden="true">takes one</span>
        <span class="f-cand__spoken">One of {{ quantity }} goes into {{ slotName }}</span>
      </ToneChip>
      <ToneChip v-else tone="warning" compact>will move</ToneChip>
    </template>
  </Row>
</template>

<style scoped>
/* The path as wide as it is, so the slot it fills follows it ("in EVA-04 ·
   Fans"), and the slot takes the rest of the line, as the path does alone. */
.f-cand__meta--slot > .t-path {
  flex: 0 1 auto;
}
.f-cand__slot {
  flex: 1 1 40px;
  /* The "·" as far from the path as from the slot's name: the row's 8px gap
     less the 4px of the space after it. */
  margin-left: -4px;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* Words for a screen reader only. */
.f-cand__spoken {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
