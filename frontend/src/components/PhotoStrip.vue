<script setup lang="ts">
import { useTemplateRef } from 'vue'
import {
  AddOutline,
  CameraOutline,
  ChevronBackOutline,
  ChevronForwardOutline,
} from '@vicons/ionicons5'
import { CardAction, useMediaQuery } from '@inator/ui-kit'
import type { Photo } from '../api/contracts'
import { usePhotoStrip } from '../lib/photoStrip'
import { photoLabel } from '../lib/photos'
import PhotoThumb from './PhotoThumb.vue'

// The photos are one square that scrolls sideways, a photo per view, the
// cover first (Misaka 18160): swipe on a phone, the arrows at the edges or a
// trackpad with a mouse; a counter says which one this is.
const props = defineProps<{
  photos: Photo[]
  thingName: string
  /** What an upload under way says; empty when none is. */
  uploading: string
  /** No room for another photo. */
  full: boolean
  /** Offer the camera too (a phone). */
  camera: boolean
}>()
const emit = defineEmits<{ open: [photo: Photo]; add: []; shoot: [] }>()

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
    <div ref="scroller" class="t-strip__scroller" @scroll.passive="measure">
      <PhotoThumb
        v-for="(photo, index) in photos"
        :key="photo.id"
        :photo="photo"
        :label="photoLabel(thingName, index + 1)"
        @open="emit('open', photo)"
      />
    </div>
    <template v-if="canHover && overflows">
      <div
        ref="prevNav"
        class="t-strip__pill t-strip__nav t-strip__nav--prev"
        :class="{ 't-strip__nav--spent': atStart }"
      >
        <CardAction
          label="Previous photo"
          :icon="ChevronBackOutline"
          :disabled="atStart"
          @click="page(-1)"
        />
      </div>
      <div
        ref="nextNav"
        class="t-strip__pill t-strip__nav t-strip__nav--next"
        :class="{ 't-strip__nav--spent': atEnd }"
      >
        <CardAction
          label="Next photo"
          :icon="ChevronForwardOutline"
          :disabled="atEnd"
          @click="page(1)"
        />
      </div>
    </template>
    <span v-if="photos.length > 1" class="t-strip__pill t-strip__count"
      >{{ current + 1 }}
      / {{ photos.length }}</span
    >
    <div class="t-strip__pill t-strip__actions">
      <span v-if="uploading" class="t-strip__status">{{ uploading }}</span>
      <CardAction
        v-if="camera"
        label="Take a photo"
        :icon="CameraOutline"
        :disabled="full || !!uploading"
        @click="emit('shoot')"
      />
      <CardAction
        label="Add photos"
        :icon="AddOutline"
        :disabled="full || !!uploading"
        @click="emit('add')"
      />
    </div>
  </div>
</template>

<style scoped>
/* One square, a photo per view: the card's full width (the right column on
   a desktop, the page on a phone), never taller than 480 px between the two. */
.t-strip {
  position: relative;
}
.t-strip__scroller {
  display: flex;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scroll-snap-type: x mandatory;
  scrollbar-width: none;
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
.t-strip__actions {
  right: 10px;
  bottom: 10px;
}
.t-strip__status {
  padding: 0 6px 0 8px;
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
/* Level with the middle of the taller actions pill. */
.t-strip__count {
  bottom: 15px;
  left: 10px;
  padding: 2px 9px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
</style>
