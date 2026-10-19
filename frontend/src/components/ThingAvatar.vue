<script setup lang="ts">
import { EntityAvatar } from '@inator/ui-kit'

// Photos come later; until then a Thing shows its initials, a place in the brand tone.
withDefaults(defineProps<{ name: string; place?: boolean; dim?: boolean; size?: number }>(), {
  place: false,
  dim: false,
  size: 36,
})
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
