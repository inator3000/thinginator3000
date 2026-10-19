<script setup lang="ts">
import { computed } from 'vue'
import { EntityAvatar } from '@inator/ui-kit'
import type { ThingCover } from '../api/contracts'
import { useAuthedImage } from '../lib/files'

// The cover photo's thumbnail when the Thing has one, else its initials (a
// place in the brand tone) until the photo has loaded.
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
const src = useAuthedImage(computed(() => props.cover?.thumbnail_url))
</script>

<template>
  <EntityAvatar
    :name="name"
    :src="src"
    shape="rounded"
    :tone="place ? 'brand' : 'neutral'"
    :size="size"
    class="t-avatar"
    :class="{ 't-avatar--dim': dim }"
  />
</template>

<style scoped>
.t-avatar--dim {
  opacity: 0.55;
}
</style>
