<script setup lang="ts">
import { computed } from 'vue'
import type { ThingRef } from '../api/contracts'
import { pathText } from '../lib/things'

// Where a Thing lives, on one line. When the line is too narrow the outer
// places give way first: "Квартира › Ка… › Коробка 3", the box being the
// answer to "where is it"; only a nearest name longer than the line itself
// ends in an ellipsis. The whole path is in the title.
const props = defineProps<{
  path: readonly ThingRef[]
  /** Words before the path ("in"). */
  prefix?: string
}>()
const lead = computed(() => (props.prefix ? `${props.prefix}\u00a0` : ''))
const outer = computed(() => pathText(props.path.slice(0, -1)))
const nearest = computed(() => props.path.at(-1)?.name ?? '')
const full = computed(() => pathText(props.path))
</script>

<template>
  <span class="t-path" :title="`${lead}${full}`.replace('\u00a0', ' ')">
    <span v-if="lead" class="t-path__lead">{{ lead }}</span>
    <span class="t-path__places">
      <template v-if="outer">
        <span class="t-path__outer">{{ outer }}</span>
        <span class="t-path__nearest t-path__nearest--after">{{ `\u00a0›\u00a0${nearest}` }}</span>
      </template>
      <span v-else class="t-path__nearest">{{ nearest }}</span>
    </span>
  </span>
</template>

<style scoped>
.t-path,
.t-path__places {
  display: flex;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
}
/* Words before the path ("in") stay whole. */
.t-path__lead {
  flex: none;
}
/* The outer places shrink first, down to 1.6em ("К…"). The nearest one does
   not shrink beside them (a flex share of a fraction of a pixel would already
   end it in "…"); it is only capped at what the outer places leave, where a
   name longer than that ends in its own ellipsis. */
.t-path__outer {
  flex: 0 1 auto;
  min-width: 1.6em;
  overflow: hidden;
  text-overflow: ellipsis;
}
.t-path__nearest {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.t-path__nearest--after {
  flex: none;
  max-width: calc(100% - 1.6em);
}
</style>
