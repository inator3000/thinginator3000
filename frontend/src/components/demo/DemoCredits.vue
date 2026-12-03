<script setup lang="ts">
import { DEMO_CREDITS } from '../../lib/demo'

// Where the demo's data and device pictures come from (README "Demo
// instance", backend/scripts/demo/NOTICE), with a link to each.
</script>

<template>
  <span class="demo-credits" data-testid="demo-credits">
    <span v-for="credit in DEMO_CREDITS" :key="credit.url" class="demo-credits__item">
      {{ credit.what }}:
      <a :href="credit.url" target="_blank" rel="noopener noreferrer">{{ credit.label }}</a>
    </span>
  </span>
</template>

<style scoped>
.demo-credits__item:not(:last-child)::after {
  content: '; ';
}
.demo-credits__item:last-child::after {
  content: '.';
}
.demo-credits a {
  color: inherit;
  text-decoration: underline;
}
</style>
