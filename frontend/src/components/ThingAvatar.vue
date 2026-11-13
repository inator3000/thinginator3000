<script setup lang="ts">
import { EntityAvatar } from '@inator/ui-kit/v2'

// A class's or a Thing's initials (a place in the brand tone); a Thing's
// photo goes in ThingThumb.
withDefaults(
  defineProps<{
    name: string
    place?: boolean
    dim?: boolean
    size?: number
  }>(),
  { place: false, dim: false, size: 36 },
)
</script>

<template>
  <EntityAvatar
    :name="name"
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
