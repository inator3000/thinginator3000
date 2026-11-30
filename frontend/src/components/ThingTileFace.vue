<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ToneChip } from '@inator/ui-kit/v2'
import { isSquarePhoto } from '../lib/photos'
import { quantityMark } from '../lib/things'
import ThingAvatar from './ThingAvatar.vue'

// A Thing's tile as it looks, whatever it does: the frame, the photo (or the
// initials) in its inset frame with the chips over it, the name, the line
// under it and the note. ThingTile makes it the link to the Thing's page or a
// button to pick it; a list's public page shows it to someone with no account,
// a button that opens the Thing in a dialog.
const props = withDefaults(
  defineProps<{
    name: string
    /** The photo's address, ready to show (an authed blob or a public URL). */
    photo?: string | null
    status?: string
    /** The chip top left; left out, wanted or gone, or nothing. */
    badge?: string
    quantity?: number
    assetLabel?: string | null
    place?: boolean
    note?: string
    /** The element the tile is: a link, a button, or (shown, not used) a plain box. */
    as?: 'a' | 'button' | 'div'
  }>(),
  {
    photo: null,
    status: 'owned',
    badge: '',
    quantity: 1,
    assetLabel: null,
    place: false,
    note: '',
    as: 'div',
  },
)
// Wanted is a wishlist, as bright as what is owned; only what is gone fades.
const wanted = computed(() => props.status === 'wanted')
const gone = computed(() => props.status === 'gone')
const badgeText = computed(
  () => props.badge || (wanted.value ? 'Wanted' : gone.value ? 'Gone' : ''),
)
// The status chip in the warning tone for Wanted (not for a badge the list
// asked for); every other chip's word in the strong text colour, the muted
// grey being too dim on the dark ground under it.
const badgeWanted = computed(() => wanted.value && !props.badge)
const STRONG = 'var(--color-text-strong)'
// How many, on the frame and never in place of the line under the name.
const quantityText = computed(() => quantityMark(props.quantity))
// A square photo fills the frame; another shape shows whole inside it.
const square = ref(false)
watch(
  () => props.photo,
  () => (square.value = false),
)
</script>

<template>
  <component
    :is="as"
    class="t-tile"
    :class="{ 't-tile--wanted': wanted, 't-tile--gone': gone, 't-tile--active': as !== 'div' }"
  >
    <slot name="corner" />
    <span class="t-tile__art">
      <img
        v-if="photo"
        :src="photo"
        alt=""
        draggable="false"
        class="t-tile__photo"
        :class="{ 't-tile__photo--dim': gone, 't-tile__photo--square': square }"
        @load="square = isSquarePhoto($event.target as HTMLImageElement)"
      >
      <ThingAvatar v-else :name="name" :place="place" :dim="gone" :size="52" />
      <span
        v-if="badgeText"
        class="t-tile__chip t-tile__badge"
        :class="{ 't-tile__chip--warning': badgeWanted }"
      >
        <ToneChip v-if="badgeWanted" tone="warning" compact>{{ badgeText }}</ToneChip>
        <ToneChip v-else compact :color="STRONG">{{ badgeText }}</ToneChip>
      </span>
      <span
        v-if="quantityText"
        class="t-tile__chip t-tile__quantity"
        :title="`Quantity: ${quantity}`"
      >
        <ToneChip compact :color="STRONG">{{ quantityText }}</ToneChip>
      </span>
      <span v-if="assetLabel" class="t-tile__chip t-tile__asset">
        <ToneChip compact :color="STRONG">{{ assetLabel }}</ToneChip>
      </span>
    </span>
    <span class="t-tile__body">
      <span class="t-tile__name">{{ name }}</span>
      <slot name="under-name" />
      <span v-if="$slots.meta || $slots.end" class="t-tile__metarow">
        <slot name="meta" />
        <slot name="end" />
      </span>
      <span v-if="note" class="t-tile__note" :title="note">{{ note }}</span>
      <slot name="foot" />
    </span>
  </component>
</template>

<style scoped>
.t-tile {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  height: 100%;
  padding: 8px;
  /* Its border at rest: a picked tile (ThingTile) sets the brand here, so
     the pointer's and the keys' looks below come on top of it. */
  border: 1px solid var(--t-tile-border, var(--color-border));
  border-radius: 12px;
  background: var(--color-surface-2);
  color: inherit;
  text-decoration: none;
  font: inherit;
  text-align: left;
  transition: border-color 0.15s;
}
/* Only a tile that does something lights up under the pointer or the
   keyboard. Only a pointer that hovers: a touch screen keeps `:hover` on the
   tile a finger last pressed, and a press that became a scroll left it lit. */
@media (hover: hover) and (pointer: fine) {
  .t-tile--active:hover {
    border-color: var(--color-brand);
  }
}
.t-tile--active:focus-visible {
  border-color: var(--color-brand);
  outline: none;
}
/* The keyboard's ring, not a clicked tile's: the kit keeps
   `data-inator-modality` on <html> and turns outline rings off after a
   pointer; this one is a border, back to the tile's own at rest. */
:root[data-inator-modality='pointer'] .t-tile--active:focus-visible:not(:hover) {
  border-color: var(--t-tile-border, var(--color-border));
}
.t-tile--wanted,
.t-tile--gone {
  border-style: dashed;
}
.t-tile__art {
  position: relative;
  display: grid;
  place-items: center;
  aspect-ratio: 1;
  overflow: hidden;
  border-radius: 9px;
  background: var(--color-surface-inset);
}
/* A photo goes in the same inset frame as the initials: never cropped, the
   whole of it fitted a little way in from the frame's edge, so a white
   product shot does not run into the frame and a cut-out (a transparent PNG)
   sits on the frame's colour. A square photo has the frame's shape: it fills
   it edge to edge, the frame's corners rounding it. */
.t-tile__photo {
  position: absolute;
  inset: 8px;
  width: calc(100% - 16px);
  height: calc(100% - 16px);
  border-radius: 4px;
  object-fit: contain;
  object-position: center;
}
.t-tile__photo--square {
  inset: 0;
  width: 100%;
  height: 100%;
  border-radius: 0;
}
.t-tile__photo--dim {
  opacity: 0.55;
}
/* The chips on the frame: the state top left, how many bottom left, the
   asset ID bottom right. Each is the kit's chip as it draws itself, on a
   near-black ground of the tile's own tinted with the chip's tone
   (movieinator's poster chips), so it reads over a white product photo as
   well as over the frame. The kit has no chip for over a picture; this
   ground belongs there when it gets one. */
.t-tile__chip {
  --t-chip-tone: var(--color-text-muted);
  position: absolute;
  display: flex;
  min-width: 0;
  border-radius: 999px;
  background: color-mix(in srgb, var(--t-chip-tone) 16%, rgba(8, 9, 12, 0.92));
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.68);
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.72);
  backdrop-filter: blur(6px) saturate(120%);
}
.t-tile__chip--warning {
  --t-chip-tone: var(--color-warning, #fbbf24);
}
.t-tile__badge {
  top: 7px;
  left: 7px;
  max-width: calc(100% - 14px);
}
.t-tile__quantity {
  bottom: 7px;
  left: 7px;
  max-width: calc(40% - 10px);
}
.t-tile__asset {
  right: 7px;
  bottom: 7px;
  max-width: calc(60% - 10px);
}
.t-tile__body {
  display: grid;
  gap: 2px;
  min-width: 0;
  padding: 0 2px 2px;
}
.t-tile__name {
  display: -webkit-box;
  min-height: calc(2 * 1.25em);
  overflow: hidden;
  color: var(--color-text-strong);
  font-size: 13.5px;
  font-weight: 600;
  line-height: 1.25;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.t-tile--gone .t-tile__name {
  color: var(--color-text-muted);
}
.t-tile__metarow {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  min-height: calc(12px * 1.3);
}
/* The line under the name, whoever writes it: one line, cut at its end. */
:slotted(.t-tile__meta) {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}
/* The note is the list's own word on the Thing, not more of its meta: the
   body text colour, upright, under a thin line in the card's border colour
   across the text. A card with no note has no line. */
.t-tile__note {
  display: -webkit-box;
  min-width: 0;
  margin-top: 5px;
  padding-top: 7px;
  overflow: hidden;
  border-top: 1px solid var(--color-border);
  color: var(--color-text);
  font-size: 12px;
  line-height: 1.35;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
</style>
