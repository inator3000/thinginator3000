<script setup lang="ts">
import { type PageAutoLoadPager, usePageAutoLoad } from '@inator3000/ui-kit/v2'

// The end of what a node in the Things tree shows of all it holds, when it
// holds more than a page: the next page loads as this row nears the screen
// (the kit's auto-load), and by a click or Enter on the row. Its words say
// which: how many more, Loading…, or Could not be loaded · Try again.
const props = defineProps<{ pager: PageAutoLoadPager; label: string }>()
const { sentinel } = usePageAutoLoad(() => props.pager)
function bindSentinel(element: unknown): void {
  sentinel.value = element instanceof HTMLElement ? element : null
}
</script>

<template>
  <span :ref="bindSentinel" class="t-tree__more">{{ label }}</span>
</template>
