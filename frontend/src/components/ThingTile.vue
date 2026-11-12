<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import type { ThingSummary } from '../api/contracts'
import { useThingDrag } from '../lib/thingDrag'
import { insideText, thingSubtitle } from '../lib/things'
import { useAuthedImage } from '@inator/ui-kit/v2'
import { images } from '../lib/files'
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
    /** Can be dragged into a slot of the page's Thing, or out of one. */
    draggable?: boolean
  }>(),
  { meta: 'sub', badge: '', figure: '', draggable: false },
)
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
const cover = useAuthedImage(images, () => props.thing.cover?.thumbnail_url)
const sub = computed(() => thingSubtitle(props.thing))
// The path when asked for, or when there is nothing else to say.
const showsPath = computed(
  () => props.thing.path.length > 0 && (props.meta === 'path' || !sub.value),
)
const metaText = computed(() => sub.value || 'Top level')
</script>

<template>
  <RouterLink
    :to="`/things/${thing.id}`"
    class="t-tile"
    :class="{ 't-tile--wanted': wanted, 't-tile--gone': gone }"
    @dragstart="onDragStart"
    @dragend="drag?.end()"
  >
    <span class="t-tile__art" :class="{ 't-tile__art--photo': cover }">
      <img
        v-if="cover"
        :src="cover"
        alt=""
        draggable="false"
        class="t-tile__photo"
        :class="{ 't-tile__photo--dim': gone }"
      >
      <ThingAvatar v-else :name="thing.name" :place="thing.is_place" :dim="gone" :size="52" />
      <span
        v-if="badgeText"
        class="t-tile__badge"
        :class="{ 't-tile__badge--wanted': wanted && !badge }"
        >{{
          badgeText
        }}</span
      >
      <span v-if="thing.asset_label" class="t-mono t-tile__asset">{{ thing.asset_label }}</span>
    </span>
    <span class="t-tile__body">
      <span class="t-tile__name">{{ thing.name }}</span>
      <span v-if="figure" class="t-mono t-tile__meta" :title="figure">{{ figure }}</span>
      <ThingPath v-else-if="showsPath" :path="thing.path" class="t-tile__meta" />
      <span v-else class="t-tile__meta">{{ metaText }}</span>
    </span>
  </RouterLink>
</template>

<style scoped>
/* The tile is the card its cover sits on: the kit's photo tiles paint
   `--ik-card-background` round a photo, so here that is the tile's own
   surface. */
.t-tile {
  --ik-card-background: var(--color-surface-2);
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  height: 100%;
  padding: 8px;
  border: 1px solid var(--color-border);
  border-radius: 12px;
  background: var(--ik-card-background);
  color: inherit;
  text-decoration: none;
  transition: border-color 0.15s;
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
/* Never cropped (as the kit's `PhotoThumb`): the whole photo fitted inside
   the square, on the tile's surface, so a cut-out (a transparent PNG) has no
   box round it and a tall or wide photo keeps its ends. */
.t-tile__art--photo {
  background: var(--ik-card-background);
}
.t-tile__photo {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  border-radius: inherit;
  object-fit: contain;
  object-position: center;
}
.t-tile__photo--dim {
  opacity: 0.55;
}
.t-tile__badge {
  position: absolute;
  top: 7px;
  left: 7px;
  max-width: calc(100% - 14px);
  overflow: hidden;
  padding: 2px 7px;
  border-radius: 999px;
  background: color-mix(in srgb, var(--color-surface-0) 72%, transparent);
  color: var(--color-text-strong);
  font-size: 11px;
  font-weight: 600;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-tile__asset {
  position: absolute;
  right: 7px;
  bottom: 7px;
  padding: 1px 6px;
  border-radius: 6px;
  background: color-mix(in srgb, var(--color-surface-0) 72%, transparent);
  color: var(--color-text-muted);
  font-size: 10.5px;
  line-height: 1.4;
}
.t-tile__badge--wanted {
  background: rgba(245, 196, 81, 0.92);
  color: #1a1202;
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
.t-tile__meta {
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.3;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
