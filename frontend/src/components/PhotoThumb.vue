<script setup lang="ts">
import { computed } from 'vue'
import type { Photo } from '../api/contracts'
import { useAuthedImage } from '../lib/files'

// One small photo of a Thing's strip, loaded with the API's credentials.
const props = withDefaults(defineProps<{ photo: Photo; more?: number }>(), { more: 0 })
defineEmits<{ open: [] }>()
const src = useAuthedImage(computed(() => props.photo.thumbnail_url))
</script>

<template>
  <button type="button" class="t-thumb" :aria-label="`Open ${photo.name}`" @click="$emit('open')">
    <img v-if="src" :src="src" alt="">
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
.t-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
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
