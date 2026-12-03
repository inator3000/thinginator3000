<script setup lang="ts">
import { DEMO_CREDITS } from '../../lib/demo'

// Where the demo's data and device pictures come from, under which terms
// (README "Demo instance", backend/scripts/demo/NOTICE), with a link to each.
</script>

<template>
  <span class="demo-credits" data-testid="demo-credits">
    <template v-for="(credit, index) in DEMO_CREDITS" :key="credit.url">
      <template v-if="index">; </template>{{ credit.what }}:
      <a class="ik-quiet-link" :href="credit.url" target="_blank" rel="noopener noreferrer">{{
        credit.label
      }}</a>
    </template
    >.
  </span>
</template>
