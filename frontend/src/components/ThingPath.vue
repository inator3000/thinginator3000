<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ThingRef } from '../api/contracts'
import { pathText } from '../lib/things'

// Where a Thing lives, on one line. When the line is too narrow the outer
// places give way first, the one nearest the box first: "Квартира › Ка… ›
// Коробка 3", the box being the answer to "where is it"; only a nearest name
// longer than the line itself ends in an ellipsis. The whole path is in the title.
const props = defineProps<{
  path: readonly ThingRef[]
  /** Words before the path ("in"). */
  prefix?: string
}>()
const lead = computed(() => (props.prefix ? `${props.prefix}\u00a0` : ''))
const nearest = computed(() => props.path.at(-1)?.name ?? '')
const full = computed(() => pathText(props.path))

// Each outer place is cut on its own, so an ellipsis always ends a name, with
// its separator right after it. Room goes to the places root first: each
// takes a thousand times as much of it as the one after it, so the one
// nearest the box is the one cut until it is down to a letter.
const share = (index: number, count: number) => 1000 ** Math.min(count - 1 - index, 12)

// When even a letter of each does not fit, the places nearest the box fold
// into one "…", one at a time, the root staying.
const folded = ref(0)
const outer = computed(() => props.path.slice(0, -1))
const shown = computed(() => outer.value.slice(0, outer.value.length - folded.value))
const line = ref<HTMLElement>()
const places = ref<HTMLElement>()
const overflows = () => !!places.value && places.value.scrollWidth > places.value.clientWidth + 0.5
/** Folds as far as the line needs; `afresh` unfolds first, for a new path
    or a wider line. A line that fits and has nothing folded is only read. */
async function fold(afresh: boolean) {
  if (afresh && folded.value) {
    folded.value = 0
    await nextTick()
  }
  while (overflows() && folded.value < outer.value.length - 1) {
    folded.value += 1
    await nextTick()
  }
}
// Watched from the start, as the line and the box it stands in (its places
// are only there with a path of two or more, so a path that grows from one
// place later still folds): the line narrows as a chip beside it appears,
// the box grows back where a fold left the line itself as narrow as the fold.
let observer: ResizeObserver | undefined
const widths = new WeakMap<Element, number>()
onMounted(() => {
  if (typeof ResizeObserver === 'undefined' || !line.value) return
  observer = new ResizeObserver((entries) => {
    let grew = false
    for (const { target, contentRect } of entries) {
      grew ||= contentRect.width > (widths.get(target) ?? 0)
      widths.set(target, contentRect.width)
    }
    void fold(grew)
  })
  observer.observe(line.value)
  if (line.value.parentElement) observer.observe(line.value.parentElement)
})
onBeforeUnmount(() => observer?.disconnect())
watch(
  () => props.path,
  () => {
    folded.value = 0
    void nextTick(() => fold(false))
  },
)
</script>

<template>
  <span
    ref="line"
    class="t-path"
    :class="{ 't-path--folded': folded }"
    :title="`${lead}${full}`.replace('\u00a0', ' ')"
  >
    <span v-if="lead" class="t-path__lead">{{ lead }}</span>
    <span class="t-path__places">
      <template v-if="outer.length">
        <span ref="places" class="t-path__outer">
          <span
            v-for="(step, index) in shown"
            :key="step.id"
            class="t-path__place"
            :class="{ 't-path__place--after': index }"
            :style="{ flexGrow: share(index, shown.length) }"
          >
            <span v-if="index" class="t-path__sep">{{ '\u00a0›\u00a0' }}</span>
            <span class="t-path__name">{{ step.name }}</span>
          </span>
          <span v-if="folded" class="t-path__sep">{{ '\u00a0›\u00a0…' }}</span>
        </span>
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
/* Folded, the line takes any room its row has left, so a chip beside it
   going away gives it room it is seen to get, and it unfolds. It only folds
   where its row has none to spare. */
.t-path--folded {
  flex-grow: 1;
}
/* Words before the path ("in") stay whole. */
.t-path__lead {
  flex: none;
}
/* The outer places, together, shrink first, down to 1.6em ("К…"). The
   nearest one does not shrink beside them (a flex share of a fraction of a
   pixel would already end it in "…"); it is only capped at what the outer
   places leave, where a name longer than that ends in its own ellipsis. */
.t-path__outer {
  display: flex;
  flex: 0 1 auto;
  min-width: 1.6em;
  overflow: hidden;
}
/* Each place starts from its first letter and an ellipsis (1.6em; the
   separator before it, 1em at most, travels with it) and grows to its whole
   name as room allows; a shorter name stays whole. */
.t-path__place {
  display: flex;
  flex-shrink: 0;
  flex-basis: 1.6em;
  max-width: max-content;
  min-width: 0;
}
.t-path__place--after {
  flex-basis: 2.6em;
}
.t-path__sep {
  flex: none;
}
.t-path__name,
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
