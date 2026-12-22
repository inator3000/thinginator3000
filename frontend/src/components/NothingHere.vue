<script setup lang="ts">
import { Card, EmptyState } from '@inator3000/ui-kit/v2'

// A page that has nothing to show for its address: the kit's empty state,
// its title the page's heading (the kit draws it as a plain line).
defineProps<{ title: string; description: string }>()
defineSlots<{ actions?: () => unknown }>()
</script>

<template>
  <Card>
    <EmptyState>
      <h1 class="ik-empty-state__title t-nothing__title">{{ title }}</h1>
      <p class="t-nothing__text">{{ description }}</p>
      <template #actions><slot name="actions" /></template>
    </EmptyState>
  </Card>
</template>

<style scoped>
/* The 6px the empty state keeps between its own title and description. */
.t-nothing__title {
  margin-bottom: 6px;
}
.t-nothing__text {
  margin: 0;
  overflow-wrap: anywhere;
}
</style>
