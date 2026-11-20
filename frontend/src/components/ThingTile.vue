<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import type { ThingSummary } from '../api/contracts'
import { useThingDrag } from '../lib/thingDrag'
import { insideText, makerModelText } from '../lib/things'
import { Icon, useAuthedImage } from '@inator/ui-kit/v2'
import { images } from '../lib/files'
import ThingPath from './ThingPath.vue'
import ThingTileFace from './ThingTileFace.vue'

const props = withDefaults(
  defineProps<{
    thing: ThingSummary
    meta?: 'sub' | 'path'
    /** Top-left badge; defaults to wanted/gone or how many are inside. */
    badge?: string
    /** On the second line, in place of what it is or where it lives: what the list is sorted by. */
    figure?: string
    /**
     * The Thing's note in a static list: under the meta, a thin line apart
     * from it, up to two lines and the whole of it on hover.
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
  hold: [event: PointerEvent]
  release: [event: PointerEvent]
}>()
// A long press on a phone picks the tile: the link's own menu stays shut for a finger.
let touched = false
function down(event: PointerEvent) {
  touched = event.pointerType === 'touch'
  if (props.pickable) emit('hold', event)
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
// The chip top left: the badge asked for, or wanted/gone (the face's own),
// or how many are inside.
const faceBadge = computed(() =>
  props.badge || ['wanted', 'gone'].includes(props.thing.status)
    ? props.badge
    : insideText(props.thing.children_count),
)
const cover = useAuthedImage(images, () => props.thing.cover?.thumbnail_url)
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
    <ThingTileFace
      :as="picking ? 'button' : 'a'"
      v-bind="picking ? { type: 'button', 'aria-pressed': selected } : { href }"
      :name="thing.name"
      :photo="cover"
      :status="thing.status"
      :badge="faceBadge"
      :quantity="thing.quantity"
      :asset-label="thing.asset_label"
      :place="thing.is_place"
      :note="note"
      :class="{
        't-tile--pick': picking,
        't-tile--holdable': pickable,
        't-tile--picked': selected,
      }"
      @click="picking ? emit('press', $event) : follow($event, navigate)"
      @dragstart="onDragStart"
      @dragend="drag?.end()"
      @pointerdown="down"
      @pointerup="emit('release', $event)"
      @pointerleave="emit('release', $event)"
      @pointercancel="emit('release', $event)"
      @contextmenu="menu"
    >
      <template v-if="picking" #corner>
        <span class="t-tile__mark" :class="{ 't-tile__mark--on': selected }" aria-hidden="true">
          <Icon v-if="selected" name="done" :size="14" />
        </span>
      </template>
      <template v-if="figure || showsPath || sub" #meta>
        <span v-if="figure" class="t-mono t-tile__meta" :title="figure">{{ figure }}</span>
        <ThingPath v-else-if="showsPath" :path="thing.path" class="t-tile__meta" />
        <span v-else class="t-tile__meta">{{ sub }}</span>
      </template>
    </ThingTileFace>
  </RouterLink>
</template>

<style scoped>
/* The face is ThingTileFace's; here, only what picking adds to it. */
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
</style>
