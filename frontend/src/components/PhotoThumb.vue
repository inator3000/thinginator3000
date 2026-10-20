<script setup lang="ts">
import { computed } from 'vue'
import type { Photo } from '../api/contracts'
import { useAuthedImage } from '../lib/files'
import PhotoBackdrop from './PhotoBackdrop.vue'

// One photo of a Thing's row, loaded with the API's credentials: all of it,
// over a blurred copy of itself where its shape leaves the tile room.
const props = defineProps<{ photo: Photo; label: string }>()
defineEmits<{ open: [] }>()
const src = useAuthedImage(computed(() => props.photo.thumbnail_url))
</script>

<template>
  <button type="button" class="t-thumb" :aria-label="`Open ${label}`" @click="$emit('open')">
    <PhotoBackdrop v-if="src" :src="src" />
    <img v-if="src" :src="src" alt="" draggable="false">
  </button>
</template>

<style scoped>
.t-thumb {
  position: relative;
  display: block;
  min-height: 0;
  overflow: hidden;
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  background: var(--color-surface-inset);
  cursor: zoom-in;
}
.t-thumb:hover {
  border-color: var(--color-brand);
}
.t-thumb:focus-visible {
  outline: 2px solid color-mix(in srgb, var(--color-brand) 60%, transparent);
  outline-offset: -2px;
}
/* Out of the flow: the tile's box never depends on the photo's shape. */
.t-thumb img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
</style>
