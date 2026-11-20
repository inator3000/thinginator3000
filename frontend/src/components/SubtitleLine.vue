<template>
  <template v-if="text">{{ text }}</template>
  <span v-else aria-hidden="true">&nbsp;</span>
</template>

<script setup lang="ts">
// A `PageHeader`'s `#description` whose words come and go (a count before it
// is loaded, a spend on one tab only): with none it holds a blank the line's
// height, hidden from a screen reader, so the header keeps its height and
// what stands under it does not jump. The slot given at all makes the kit
// render the line; an empty `description` prop would drop it.
defineProps<{ text: string }>()
</script>
