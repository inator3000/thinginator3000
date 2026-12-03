<script setup lang="ts">
import { DEMO_CREDITS } from '../../lib/demo'

// Where the demo's data and device pictures come from, under which terms
// (docs/demo.md, backend/scripts/demo/NOTICE), with a link to each. `compact`
// (the line above the account) names them in a few words, the source in each
// link's title; the sign-in page has the whole sentence.
defineProps<{ compact?: boolean }>()
</script>

<template>
  <span v-if="compact" class="demo-credits" data-testid="demo-credits">
    Credits:
    <template v-for="(credit, index) in DEMO_CREDITS" :key="credit.url">
      <template v-if="index"> · </template
      ><a
        class="ik-quiet-link"
        :href="credit.url"
        :title="credit.label"
        target="_blank"
        rel="noopener noreferrer"
        >{{
          credit.short
        }}</a
      >
    </template>
  </span>
  <span v-else class="demo-credits" data-testid="demo-credits">
    <template v-for="(credit, index) in DEMO_CREDITS" :key="credit.url">
      <template v-if="index">; </template>{{ credit.what }}:
      <a class="ik-quiet-link" :href="credit.url" target="_blank" rel="noopener noreferrer">{{
        credit.label
      }}</a>
    </template
    >.
  </span>
</template>
