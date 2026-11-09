<script setup lang="ts">
import { useTemplateRef } from 'vue'
import { ChevronBackOutline, ChevronForwardOutline } from '@vicons/ionicons5'
import { CardAction, PhotoThumb, useMediaQuery } from '@inator/ui-kit/v2'
import type { Photo } from '../api/contracts'
import { images } from '../lib/files'
import { usePhotoStrip } from '../lib/photoStrip'
import { photoLabel } from '../lib/photos'

// The photos are one framed square that scrolls sideways, a photo per view,
// the cover first (Misaka 18160): swipe on a phone, the arrows at the edges
// or a trackpad with a mouse; a counter says which one this is. Adding is the
// card header's; an upload under way is said over the photo.
const props = defineProps<{
  photos: Photo[]
  thingName: string
  /** What an upload under way says; empty when none is. */
  uploading: string
}>()
const emit = defineEmits<{ open: [photo: Photo] }>()

const scroller = useTemplateRef<HTMLElement>('scroller')
const prevNav = useTemplateRef<HTMLElement>('prevNav')
const nextNav = useTemplateRef<HTMLElement>('nextNav')
const canHover = useMediaQuery('(hover: hover)')
const { atStart, atEnd, current, overflows, measure, page } = usePhotoStrip(
  scroller,
  prevNav,
  nextNav,
  () => props.photos.length,
)

// Scrolls to the end of the row, where new photos join it.
function showEnd() {
  scroller.value?.scrollTo({ left: scroller.value.scrollWidth, behavior: 'smooth' })
}
defineExpose({ showEnd })
</script>

<template>
  <div class="t-strip">
    <!-- The kit's tile, the whole photo over a blurred copy of itself, loaded
         with the API's credentials; the frame below squares it. -->
    <div ref="scroller" class="t-strip__scroller" @scroll.passive="measure">
      <PhotoThumb
        v-for="(photo, index) in photos"
        :key="photo.id"
        :url="photo.thumbnail_url"
        :images="images"
        :label="photoLabel(thingName, index + 1)"
        whole
        @open="emit('open', photo)"
      />
    </div>
    <template v-if="canHover && overflows">
      <div
        ref="prevNav"
        class="t-strip__pill t-strip__nav t-strip__nav--prev"
        :class="{ 't-strip__nav--spent': atStart }"
      >
        <CardAction label="Previous photo" :disabled="atStart" @click="page(-1)">
          <ChevronBackOutline />
        </CardAction>
      </div>
      <div
        ref="nextNav"
        class="t-strip__pill t-strip__nav t-strip__nav--next"
        :class="{ 't-strip__nav--spent': atEnd }"
      >
        <CardAction label="Next photo" :disabled="atEnd" @click="page(1)">
          <ChevronForwardOutline />
        </CardAction>
      </div>
    </template>
    <span v-if="photos.length > 1" class="t-strip__pill t-strip__count t-mono"
      >{{ current + 1 }}
      / {{ photos.length }}</span
    >
    <span v-if="uploading" class="t-strip__pill t-strip__status">{{ uploading }}</span>
  </div>
</template>

<style scoped>
/* One framed square, a photo per view: the card body's width (the right
   column on a desktop, the page on a phone), never taller than 480 px. The
   frame is the same inset surface the page's other thumbnails sit on. */
.t-strip {
  position: relative;
}
.t-strip__scroller {
  display: flex;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scroll-snap-type: x mandatory;
  scrollbar-width: none;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  background: var(--color-surface-inset);
}
.t-strip__scroller::-webkit-scrollbar {
  display: none;
}
.t-strip__scroller > * {
  flex: none;
  width: 100%;
  max-height: 480px;
  aspect-ratio: 1;
  border: 0;
  border-radius: 0;
  scroll-snap-align: start;
  scroll-snap-stop: always;
}
/* A small translucent pill over the photos for each control. */
.t-strip__pill {
  position: absolute;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: color-mix(in srgb, var(--color-surface-0) 78%, transparent);
  backdrop-filter: blur(6px);
  color: var(--color-text-strong);
}
.t-strip__status {
  right: 10px;
  bottom: 10px;
  padding: 3px 9px;
  font-size: 12px;
  white-space: nowrap;
}
/* The arrows show while the pointer is on the row. */
.t-strip__nav {
  top: 50%;
  opacity: 0;
  transform: translateY(-50%);
  transition: opacity 0.15s;
}
.t-strip:hover .t-strip__nav,
.t-strip__nav:focus-within {
  opacity: 1;
}
.t-strip__nav--prev {
  left: 10px;
}
.t-strip .t-strip__nav--spent {
  visibility: hidden;
}
.t-strip__nav--next {
  right: 10px;
}
.t-strip__count {
  bottom: 10px;
  left: 10px;
  padding: 3px 9px;
  font-size: 12px;
}
</style>
