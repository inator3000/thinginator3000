<script setup lang="ts">
import { EntityAvatar, useAuthedImage } from '@inator/ui-kit/v2'
import { ref, watch } from 'vue'
import type { ThingCover } from '../api/contracts'
import { images } from '../lib/files'

// A Thing at the start of a row: its cover photo whole in a small square
// frame, as on a card's tile, else the kit's avatar with its initials (a
// place in the brand tone) at the frame's full size and with no frame
// behind it, so rows with and without a photo line up.
const props = withDefaults(
  defineProps<{
    name: string
    place?: boolean
    dim?: boolean
    size?: number
    cover?: ThingCover | null
  }>(),
  { place: false, dim: false, size: 36, cover: null },
)
const src = useAuthedImage(images, () => props.cover?.thumbnail_url)
// A photo the browser cannot show leaves the initials.
const broken = ref(false)
watch(src, () => (broken.value = false))

// The frame's padding: what keeps a white product shot off its edge.
const PAD = 3
</script>

<template>
  <span
    class="t-thumb"
    :class="{ 't-thumb--dim': dim, 't-thumb--bare': !src || broken }"
    :style="{ '--t-thumb-size': `${size}px`, '--t-thumb-pad': `${PAD}px` }"
  >
    <img
      v-if="src && !broken"
      :src="src"
      alt=""
      class="t-thumb__photo"
      draggable="false"
      @error="broken = true"
    >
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
/* No photo: the avatar is the whole box, painted as the kit paints it. The
   frame's 8px corners neither show round the avatar's rounder ones (24% of
   the size, above 33px) nor clip the outline off its tighter ones (7px, at
   28px). */
.t-thumb--bare {
  overflow: visible;
  background: transparent;
}
/* The kit's tracking pushes the letters off centre at a fractional device
   pixel ratio. Until ui-kit#215 is released; drop this with that repin. */
.t-thumb--bare :deep(.ik-avatar__initials) {
  letter-spacing: 0;
}
.t-thumb--dim > * {
  opacity: 0.55;
}
</style>
