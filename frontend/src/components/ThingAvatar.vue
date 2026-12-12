<script setup lang="ts">
import { EntityAvatar } from '@inator3000/ui-kit/v2'

// A class's or a Thing's initials; a Thing's
// photo goes in ThingThumb.
withDefaults(
  defineProps<{
    name: string
    dim?: boolean
    size?: number
  }>(),
  { dim: false, size: 36 },
)
</script>

<template>
  <EntityAvatar
    :name="name"
    shape="rounded"
    tone="neutral"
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
