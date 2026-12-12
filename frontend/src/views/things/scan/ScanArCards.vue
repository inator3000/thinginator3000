<script setup lang="ts">
import type { ScannedCode as SeenCode } from '@inator3000/ui-kit/codes'
import { cardStyle, cardTitle, type Lookup, lookupLine, moreInside } from './useScan'

// What's inside: a card under each code in view (the scanner's overlay slot),
// the Thing's name, number and what is directly inside it; a tap opens it.
defineProps<{ cards: { value: string; box: SeenCode['box']; lookup: Lookup }[] }>()
const emit = defineEmits<{ open: [entry: Lookup] }>()
</script>

<template>
  <button
    v-for="card in cards"
    :key="card.value"
    type="button"
    class="t-ar"
    :style="cardStyle(card.box)"
    @click="emit('open', card.lookup)"
  >
    <span class="t-ar__title">{{ cardTitle(card.lookup) }}</span>
    <span v-if="card.lookup.thing?.asset_label" class="t-ar__number">{{
      card.lookup.thing.asset_label
    }}</span>
    <template v-if="card.lookup.state === 'found'">
      <span v-if="!card.lookup.inside?.length" class="t-ar__line">Nothing inside</span>
      <ul v-else class="t-ar__inside" :aria-label="`Inside ${card.lookup.thing?.name}`">
        <li v-for="one in card.lookup.inside" :key="one.id">{{ one.name }}</li>
        <li v-if="moreInside(card.lookup) > 0" class="t-ar__more">
          and {{ moreInside(card.lookup) }} more
        </li>
      </ul>
    </template>
    <span v-else class="t-ar__line">{{ lookupLine(card.lookup) }}</span>
  </button>
</template>

<style scoped>
/* A card under its code, centred on it, kept inside the picture's width. */
.t-ar {
  position: absolute;
  display: grid;
  gap: 3px;
  width: max-content;
  max-width: min(260px, 80%);
  padding: 10px 12px;
  border: 0;
  border-radius: 12px;
  background: rgb(255 255 255 / 0.95);
  box-shadow: 0 6px 24px rgb(0 0 0 / 0.35);
  color: #111;
  font: inherit;
  text-align: left;
  transform: translateX(-50%);
  cursor: pointer;
}
.t-ar__title {
  font-size: 15px;
  font-weight: 600;
  overflow-wrap: anywhere;
}
.t-ar__number {
  font-family: var(--inator-font-mono, ui-monospace, monospace);
  font-size: 12px;
  font-weight: 700;
}
.t-ar__line,
.t-ar__inside {
  color: #444;
  font-size: 13px;
}
.t-ar__inside {
  margin: 2px 0 0;
  padding-left: 16px;
}
.t-ar__more {
  margin-left: -16px;
  color: #666;
  list-style: none;
}
</style>
