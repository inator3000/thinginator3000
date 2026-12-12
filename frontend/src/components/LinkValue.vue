<script setup lang="ts">
import { computed } from 'vue'
import { Icon } from '@inator3000/ui-kit/v2'
import { linkParts } from '../lib/links'

// A link field's value on the Thing page: the site alone ("amazon.de", no
// `www.`) and an arrow saying it leaves the app (named "opens in a new tab"
// for a screen reader), the whole address on hover; it opens in a new tab.
// Anything but an http(s) address is shown as text. A `label` slot goes before
// the site ("Where to buy · amazon.de"); `nofollow` for a page that vouches for
// none of its links (a list's public link).
const props = defineProps<{ url: string; nofollow?: boolean }>()
const parts = computed(() => linkParts(props.url))
const rel = computed(() => `noopener noreferrer${props.nofollow ? ' nofollow' : ''}`)
</script>

<template>
  <a v-if="parts" class="t-link" :href="parts.href" target="_blank" :rel="rel" :title="url"
    ><span v-if="$slots.label" class="t-link__label"><slot name="label" /></span
    ><span class="t-link__site" :class="{ 't-link__site--after': $slots.label }">{{
      parts.site
    }}</span><Icon label="opens in a new tab"
      ><svg
        viewBox="0 0 16 16"
        stroke="currentColor"
        stroke-width="1.8"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <!-- On the path: the Icon's svg rule fills its svg, and the arrow's head is an open stroke. -->
        <path d="M5 11 11 5M6 5h5v5" fill="none" /></svg
      ></Icon
    ></a
  >
  <span v-else class="t-link--text">{{ url }}</span>
</template>

<style scoped>
.t-link {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  max-width: 100%;
  min-width: 0;
  color: var(--color-brand);
  text-decoration: none;
  vertical-align: bottom;
}
.t-link:hover .t-link__site,
.t-link:hover .t-link__label {
  text-decoration: underline;
}
/* A label stays whole; the site after it gives way, muted. */
.t-link__label {
  flex-shrink: 0;
  white-space: nowrap;
}
.t-link:hover .t-link__site--after {
  text-decoration: none;
}
.t-link__site--after {
  color: var(--color-text-muted);
}
.t-link__site--after::before {
  content: '· ';
}
.t-link:focus-visible {
  border-radius: 3px;
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
/* Only a site wider than the line is cut; the arrow (an Icon, never shrunk) stays. */
.t-link__site {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-link--text {
  overflow-wrap: anywhere;
}
</style>
