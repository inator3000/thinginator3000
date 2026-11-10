<script setup lang="ts">
import { computed } from 'vue'
import { linkParts } from '../lib/links'

// A link field's value on the Thing page: it opens in a new tab, and a long
// address is cut at its end, the host always whole. Anything but an http(s)
// address is shown as text.
const props = defineProps<{ url: string }>()
const parts = computed(() => linkParts(props.url))
</script>

<template>
  <a
    v-if="parts"
    class="t-link"
    :href="parts.href"
    target="_blank"
    rel="noopener noreferrer"
    :title="url"
    ><span class="t-link__host">{{ parts.host }}</span
    ><span v-if="parts.rest" class="t-link__rest">{{ parts.rest }}</span></a
  >
  <span v-else class="t-link--text">{{ url }}</span>
</template>

<style scoped>
.t-link {
  display: inline-flex;
  max-width: 100%;
  min-width: 0;
  color: var(--color-brand);
  text-decoration: none;
  vertical-align: bottom;
}
.t-link:hover .t-link__host,
.t-link:hover .t-link__rest {
  text-decoration: underline;
}
.t-link:focus-visible {
  border-radius: 3px;
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
/* The path gives way first; only a host wider than the line is cut too. */
.t-link__host,
.t-link__rest {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-link__host {
  flex: 0 1 auto;
}
.t-link__rest {
  flex: 0 100000 auto;
}
.t-link--text {
  overflow-wrap: anywhere;
}
</style>
