<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import type { ThingSummary } from '../api/contracts'
import { useThingDrag } from '../lib/thingDrag'
import { insideText, makerModelText } from '../lib/things'
import { Icon, ToneChip, useAuthedImage } from '@inator/ui-kit/v2'
import { images } from '../lib/files'
import { isSquarePhoto } from '../lib/photos'
import ThingAvatar from './ThingAvatar.vue'
import ThingPath from './ThingPath.vue'

const props = withDefaults(
  defineProps<{
    thing: ThingSummary
    meta?: 'sub' | 'path'
    /** Top-left badge; defaults to wanted/gone or how many are inside. */
    badge?: string
    /** On the second line, in place of what it is or where it lives: what the list is sorted by. */
    figure?: string
    /**
     * The Thing's note in a static list: a line of its own under the meta,
     * marked with the note icon, up to two lines and the whole of it on hover.
     */
    note?: string
    /** Can be dragged into a slot of the page's Thing, or out of one. */
    draggable?: boolean
    /**
     * One of a list to pick from (the Things page selecting): the tile is a
     * button with a mark at its top right, filled when picked. Left out, it
     * is the link to the Thing's page.
     */
    selected?: boolean
    /** A plain click on the link is the page's (`press`); a modified one opens a tab as ever. */
    pickable?: boolean
  }>(),
  {
    meta: 'sub',
    badge: '',
    figure: '',
    note: '',
    draggable: false,
    selected: undefined,
    pickable: false,
  },
)
const emit = defineEmits<{
  press: [event: MouseEvent]
  /** A finger (or the pointer) went down on it, for a long press to pick it. */
  hold: []
  release: []
}>()
// A long press on a phone picks the tile: the link's own menu stays shut for a finger.
let touched = false
function down(event: PointerEvent) {
  touched = event.pointerType === 'touch'
  if (props.pickable) emit('hold')
}
function menu(event: MouseEvent) {
  if (props.pickable && touched) event.preventDefault()
}
const picking = computed(() => props.selected !== undefined)
// The link leaves a new tab (a modified or middle click) to the browser; a
// plain click, or a shift-click to pick a run, is the page's when it picks.
function follow(event: MouseEvent, navigate: (event: MouseEvent) => unknown) {
  if (props.pickable && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.altKey) {
    event.preventDefault()
    emit('press', event)
    return
  }
  void navigate(event)
}
const drag = useThingDrag()
// A tile is a link, which the browser drags on its own: only a draggable one
// carries the Thing, and it carries the tile's picture, not the link's.
function onDragStart(event: DragEvent) {
  if (props.draggable) drag?.start(event, props.thing, event.currentTarget as Element | null)
}
// Wanted is a wishlist, as bright as what is owned; only what is gone fades.
const wanted = computed(() => props.thing.status === 'wanted')
const gone = computed(() => props.thing.status === 'gone')
const badgeText = computed(
  () =>
    props.badge ||
    (wanted.value ? 'Wanted' : gone.value ? 'Gone' : insideText(props.thing.children_count)),
)
// How many, on the frame and never in place of the line under the name, so
// it shows however the list is sorted.
// The status chip in the warning tone for Wanted (not for a badge the list
// asked for); every other chip's word in the strong text colour, the muted
// grey being too dim on the dark ground under it.
const badgeWanted = computed(() => wanted.value && !props.badge)
const STRONG = 'var(--color-text-strong)'
const quantityText = computed(() => (props.thing.quantity > 1 ? `×${props.thing.quantity}` : ''))
const cover = useAuthedImage(images, () => props.thing.cover?.thumbnail_url)
// A square photo fills the frame; another shape shows whole inside it.
const square = ref(false)
watch(cover, () => (square.value = false))
const sub = computed(() => makerModelText(props.thing))
// The path when asked for, or when there is nothing else to say. A Thing
// with no place has no path to show: the line says what it is, or is left out.
const showsPath = computed(
  () => props.thing.path.length > 0 && (props.meta === 'path' || !sub.value),
)
</script>

<template>
  <!-- Selecting, a button that picks it; otherwise the link to its page. -->
  <RouterLink v-slot="{ href, navigate }" :to="`/things/${thing.id}`" custom>
    <component
      :is="picking ? 'button' : 'a'"
      v-bind="picking ? { type: 'button', 'aria-pressed': selected } : { href }"
      class="t-tile"
      :class="{
        't-tile--wanted': wanted,
        't-tile--gone': gone,
        't-tile--pick': picking,
        't-tile--holdable': pickable,
        't-tile--picked': selected,
      }"
      @click="picking ? emit('press', $event) : follow($event, navigate)"
      @dragstart="onDragStart"
      @dragend="drag?.end()"
      @pointerdown="down"
      @pointerup="emit('release')"
      @pointerleave="emit('release')"
      @pointercancel="emit('release')"
      @contextmenu="menu"
    >
      <span
        v-if="picking"
        class="t-tile__mark"
        :class="{ 't-tile__mark--on': selected }"
        aria-hidden="true"
      >
        <Icon v-if="selected" name="done" :size="14" />
      </span>
      <span class="t-tile__art">
        <img
          v-if="cover"
          :src="cover"
          alt=""
          draggable="false"
          class="t-tile__photo"
          :class="{ 't-tile__photo--dim': gone, 't-tile__photo--square': square }"
          @load="square = isSquarePhoto($event.target as HTMLImageElement)"
        >
        <ThingAvatar v-else :name="thing.name" :place="thing.is_place" :dim="gone" :size="52" />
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
          :title="`Quantity: ${thing.quantity}`"
        >
          <ToneChip compact :color="STRONG">{{ quantityText }}</ToneChip>
        </span>
        <span v-if="thing.asset_label" class="t-tile__chip t-tile__asset">
          <ToneChip compact :color="STRONG">{{ thing.asset_label }}</ToneChip>
        </span>
      </span>
      <span class="t-tile__body">
        <span class="t-tile__name">{{ thing.name }}</span>
        <span v-if="figure" class="t-mono t-tile__meta" :title="figure">{{ figure }}</span>
        <ThingPath v-else-if="showsPath" :path="thing.path" class="t-tile__meta" />
        <span v-else-if="sub" class="t-tile__meta">{{ sub }}</span>
        <span v-if="note" class="t-tile__note" :title="note">
          <Icon name="note" :size="13" class="t-tile__note-icon" />
          <span class="t-tile__note-text">{{ note }}</span>
        </span>
      </span>
    </component>
  </RouterLink>
</template>

<style scoped>
.t-tile {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  height: 100%;
  padding: 8px;
  border: 1px solid var(--color-border);
  border-radius: 12px;
  background: var(--color-surface-2);
  color: inherit;
  text-decoration: none;
  font: inherit;
  text-align: left;
  transition: border-color 0.15s;
}
.t-tile--pick {
  position: relative;
  width: 100%;
  cursor: pointer;
  user-select: none;
}
.t-tile--holdable {
  -webkit-touch-callout: none;
}
.t-tile--picked,
.t-tile--picked:hover {
  border-color: var(--color-brand);
  background: color-mix(in srgb, var(--color-brand) 8%, var(--color-surface-2));
}
/* The pick mark over the frame's top right: a ring, filled with the brand and a check when picked. */
.t-tile__mark {
  position: absolute;
  z-index: 1;
  top: 13px;
  right: 13px;
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border: 1.5px solid var(--color-text-muted);
  border-radius: 50%;
  background: rgba(8, 9, 12, 0.72);
  color: var(--color-brand-fg, #1a1207);
}
.t-tile__mark--on {
  border-color: var(--color-brand);
  background: var(--color-brand);
}
.t-tile:hover,
.t-tile:focus-visible {
  border-color: var(--color-brand);
  outline: none;
}
/* The keyboard's ring, not a clicked tile's: the kit keeps
   `data-inator-modality` on <html> and turns outline rings off after a
   pointer; this one is a border. */
:root[data-inator-modality='pointer'] .t-tile:focus-visible:not(:hover) {
  border-color: var(--color-border);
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
/* The note is the list's own word on the Thing, not more of its meta: the
   body text colour, upright, a little apart from the line above and marked
   with the note icon. */
.t-tile__note {
  display: flex;
  gap: 5px;
  align-items: flex-start;
  min-width: 0;
  margin-top: 4px;
  color: var(--color-text);
  font-size: 12px;
  line-height: 1.35;
}
.t-tile__note-icon {
  flex: none;
  margin-top: 1.5px;
  color: var(--color-text-muted);
}
.t-tile__note-text {
  display: -webkit-box;
  min-width: 0;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.t-tile__meta {
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
