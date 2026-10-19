<script setup lang="ts">
import { computed } from 'vue'
import type { Photo } from '../api/contracts'
import { useAuthedImage } from '../lib/files'
import PhotoBackdrop from './PhotoBackdrop.vue'

// One small photo of a Thing's strip, loaded with the API's credentials.
// `whole` shows all of it over a blurred copy instead of a cropped square.
const props = withDefaults(
  defineProps<{ photo: Photo; label: string; more?: number; whole?: boolean }>(),
  {
    more: 0,
    whole: false,
  },
)
defineEmits<{ open: [] }>()
const src = useAuthedImage(computed(() => props.photo.thumbnail_url))
</script>

<template>
  <button
    type="button"
    class="t-thumb"
    :class="{ 't-thumb--whole': whole }"
    :aria-label="`Open ${label}`"
    @click="$emit('open')"
  >
    <PhotoBackdrop v-if="src && whole" :src="src" />
    <img v-if="src" :src="src" alt="" draggable="false">
    <span v-if="more" class="t-thumb__more">+{{ more }}</span>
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
/* Out of the flow: the tile's box never depends on the photo's shape. */
.t-thumb img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.t-thumb--whole img {
  object-fit: contain;
}
.t-thumb__more {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: color-mix(in srgb, var(--color-surface-0) 55%, transparent);
  color: var(--color-text-strong);
  font-size: 18px;
  font-weight: 700;
}
</style>
