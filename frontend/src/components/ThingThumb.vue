<script setup lang="ts">
import { EntityAvatar, Icon, useAuthedImage } from '@inator/ui-kit/v2'
import { ref, watch } from 'vue'
import type { ThingCover } from '../api/contracts'
import { images } from '../lib/files'
import { isSquarePhoto } from '../lib/photos'

// A Thing at the start of a row: its cover photo whole in a small square
// frame (a square photo filling it), as on a card's tile, else the kit's avatar with its initials (a
// place in the brand tone) at the frame's full size and with no frame
// behind it, so rows with and without a photo line up. With `placeholder`
// "photo" a Thing without one has a picture's glyph in the empty frame
// instead (Scan's selection: what is missing there is the photo).
const props = withDefaults(
  defineProps<{
    name: string
    place?: boolean
    dim?: boolean
    size?: number
    cover?: ThingCover | null
    placeholder?: 'initials' | 'photo'
  }>(),
  { place: false, dim: false, size: 36, cover: null, placeholder: 'initials' },
)
const src = useAuthedImage(images, () => props.cover?.thumbnail_url)
// A photo the browser cannot show leaves the initials.
const broken = ref(false)
// A square photo fills the frame; another shape shows whole inside it.
const square = ref(false)
watch(src, () => {
  broken.value = false
  square.value = false
})

// The frame's padding: what keeps a white product shot off its edge.
const PAD = 3
</script>

<template>
  <span
    class="t-thumb"
    :class="{ 't-thumb--dim': dim, 't-thumb--bare': (!src || broken) && placeholder === 'initials' }"
    :style="{ '--t-thumb-size': `${size}px`, '--t-thumb-pad': `${PAD}px` }"
  >
    <img
      v-if="src && !broken"
      :src="src"
      alt=""
      class="t-thumb__photo"
      :class="{ 't-thumb__photo--square': square }"
      draggable="false"
      @load="square = isSquarePhoto($event.target as HTMLImageElement)"
      @error="broken = true"
    >
    <Icon
      v-else-if="placeholder === 'photo'"
      name="photo"
      :size="Math.round(size / 2)"
      class="t-thumb__glyph"
    />
    <EntityAvatar
      v-else
      :name="name"
      shape="rounded"
      :tone="place ? 'brand' : 'neutral'"
      :size="size"
    />
  </span>
</template>

<style scoped>
/* The tile's inset frame (ThingTile .t-tile__art), at row size. */
.t-thumb {
  position: relative;
  display: inline-grid;
  flex: none;
  place-items: center;
  width: var(--t-thumb-size);
  height: var(--t-thumb-size);
  overflow: hidden;
  border-radius: 8px;
  background: var(--color-surface-inset);
}
/* Never cropped: the whole photo, a little way in from the frame's edge; a
   cut-out (a transparent PNG) sits on the frame's colour. */
.t-thumb__photo {
  position: absolute;
  inset: var(--t-thumb-pad);
  width: calc(100% - 2 * var(--t-thumb-pad));
  height: calc(100% - 2 * var(--t-thumb-pad));
  border-radius: 3px;
  object-fit: contain;
  object-position: center;
}
/* A square photo has the frame's shape: edge to edge, the frame rounding it. */
.t-thumb__photo--square {
  inset: 0;
  width: 100%;
  height: 100%;
  border-radius: 0;
}
/* No photo: the avatar is the whole box, painted as the kit paints it. The
   frame's 8px corners neither show round the avatar's rounder ones (24% of
   the size, above 33px) nor clip the outline off its tighter ones (7px, at
   28px). */
.t-thumb--bare {
  overflow: visible;
  background: transparent;
}
.t-thumb__glyph {
  color: var(--color-text-muted);
}
.t-thumb--dim > * {
  opacity: 0.55;
}
</style>
