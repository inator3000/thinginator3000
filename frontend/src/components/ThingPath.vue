<script setup lang="ts">
import { computed } from 'vue'
import type { ThingRef } from '../api/contracts'
import { pathText } from '../lib/things'

// Where a Thing lives, on one line. When the line is too narrow the outer
// places give way, never the nearest one: "Квартира › Ка… › Коробка 3", the
// box being the answer to "where is it". The whole path is in the title.
const props = defineProps<{
  path: readonly ThingRef[]
  /** Words before the path ("in"). */
  prefix?: string
}>()
const outer = computed(() => pathText(props.path.slice(0, -1)))
const nearest = computed(() => props.path.at(-1)?.name ?? '')
const full = computed(() => pathText(props.path))
</script>

<template>
  <span class="t-path" :title="prefix ? `${prefix} ${full}` : full">
    <span v-if="prefix" class="t-path__fixed">{{ prefix }}&nbsp;</span>
    <span v-if="outer" class="t-path__outer">{{ outer }}</span>
    <span class="t-path__nearest">{{ outer ? ` › ${nearest}` : nearest }}</span>
  </span>
</template>

<style scoped>
.t-path {
  display: flex;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
}
.t-path__fixed {
  flex: none;
}
.t-path__outer {
  flex: 0 1 auto;
  min-width: 1.6em;
  overflow: hidden;
  text-overflow: ellipsis;
}
.t-path__nearest {
  flex: 0 0 auto;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
