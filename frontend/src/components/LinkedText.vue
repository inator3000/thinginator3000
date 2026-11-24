<script setup lang="ts">
import { computed } from 'vue'
import { linkedText } from '../lib/linkedText'
import '../styles/things.css'

// Plain text that keeps its lines, its http(s) addresses links that open in a
// new tab and vouch for nothing (`nofollow`). Text, never HTML.
const props = defineProps<{ text: string }>()
const parts = computed(() => linkedText(props.text))
</script>

<template>
  <p class="t-linked">
    <template v-for="(part, index) in parts" :key="index"
      ><a
        v-if="part.href"
        :href="part.href"
        target="_blank"
        rel="noopener noreferrer nofollow"
        class="t-text-link"
        >{{
          part.text
        }}</a
      ><template v-else>{{ part.text }}</template></template
    >
  </p>
</template>

<style scoped>
.t-linked {
  margin: 0;
  color: var(--color-text);
  font-size: 14px;
  line-height: 1.45;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
</style>
