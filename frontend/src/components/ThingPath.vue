<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ThingRef } from '../api/contracts'
import { pathText } from '../lib/things'

// Where a Thing lives, on one line. The first place says which part of the
// home, the nearest one is the answer to "where is it"; the places between
// them give way first, folding into one "…", the one nearest the box first:
// "Квартира › Кабінет › … › Коробка 3". Only then is the first place cut,
// down to a letter, and the nearest one last. The whole path is in the title.
const props = defineProps<{
  path: readonly ThingRef[]
  /** Words before the path ("in"). */
  prefix?: string
}>()
const lead = computed(() => (props.prefix ? `${props.prefix}\u00a0` : ''))
const first = computed(() => (props.path.length > 1 ? props.path[0] : undefined))
const nearest = computed(() => props.path.at(-1)?.name ?? '')
const full = computed(() => pathText(props.path))

// A place between them is shown whole or folded, never cut: "G… › S… › T…"
// keeps every place and shows none of them.
const folded = ref(0)
/** How wide a cut first place is, once it ends at its "…" (`tighten`). */
const firstWidth = ref<string>()
const middle = computed(() => props.path.slice(1, -1))
const shown = computed(() => middle.value.slice(0, middle.value.length - folded.value))
const line = ref<HTMLElement>()
const places = ref<HTMLElement>()
const firstName = ref<HTMLElement>()
const cut = (box: HTMLElement | undefined) => !!box && box.scrollWidth > box.clientWidth + 0.5
/** Folds as far as the line needs; `afresh` unfolds first, for a new path
    or a wider line. A line that fits and has nothing folded is only read. */
async function fold(afresh: boolean) {
  if ((afresh && folded.value) || firstWidth.value) {
    if (afresh) folded.value = 0
    firstWidth.value = undefined
    await nextTick()
  }
  while ((cut(places.value) || cut(firstName.value)) && folded.value < middle.value.length) {
    folded.value += 1
    await nextTick()
  }
  tighten()
}

// A cut first place ends where its "…" does, not with the part of a letter
// that did not fit and the space before it ("Garage …   › … › Cable box"):
// it is narrowed to the longest start of its name that fits with the "…",
// less the spaces that start ends in.
function tighten() {
  const box = firstName.value
  const text = box?.firstChild
  if (!box || !(text instanceof Text) || !cut(box)) return
  const room = box.getBoundingClientRect().width
  const range = document.createRange()
  const upTo = (end: number) => {
    range.setStart(text, 0)
    range.setEnd(text, end)
    return range.getBoundingClientRect().width
  }
  const probe = document.createElement('span')
  probe.style.cssText = 'position:absolute;visibility:hidden;white-space:pre'
  probe.textContent = '…'
  box.after(probe)
  const ellipsis = probe.getBoundingClientRect().width
  probe.remove()
  let end = 0
  while (end < text.length && upTo(end + 1) + ellipsis <= room + 0.01) end += 1
  while (end && /\s/.test(text.data[end - 1] ?? '')) end -= 1
  // Half a pixel over, for the layout's rounding; less than any letter.
  if (end) firstWidth.value = `${upTo(end) + ellipsis + 0.5}px`
}
// Watched from the start, as the line and the box it stands in (its places
// are only there with a path of two or more, so a path that grows from one
// place later still folds): the line narrows as a chip beside it appears,
// the box grows back where a fold left the line itself as narrow as the fold.
let observer: ResizeObserver | undefined
const widths = new WeakMap<Element, number>()
// A web font that swaps in (Inter's Cyrillic part loads with the first page
// that shows it) changes the names' widths but not the line's, so the fold
// and the first place's width are measured again when the page's fonts load.
const fonts = typeof document === 'undefined' ? undefined : document.fonts
const refit = () => void fold(true)
onMounted(() => {
  fonts?.addEventListener('loadingdone', refit)
  void fonts?.ready.then(refit)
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
onBeforeUnmount(() => {
  observer?.disconnect()
  fonts?.removeEventListener('loadingdone', refit)
})
watch(
  () => props.path,
  () => {
    folded.value = 0
    void nextTick(() => fold(false))
  },
)
</script>

<template>
  <span ref="line" class="t-path" :title="`${lead}${full}`.replace('\u00a0', ' ')">
    <span v-if="lead" class="t-path__lead">{{ lead }}</span>
    <span ref="places" class="t-path__places">
      <template v-if="first">
        <span ref="firstName" class="t-path__name" :style="{ maxWidth: firstWidth }">{{
          first.name
        }}</span>
        <span v-for="step in shown" :key="step.id" class="t-path__middle">{{
          `\u00a0›\u00a0${step.name}`
        }}</span>
        <span class="t-path__tail">
          <span v-if="folded" class="t-path__fold" :title="full">{{ '\u00a0›\u00a0…' }}</span>
          <span class="t-path__name">{{ `\u00a0›\u00a0${nearest}` }}</span>
        </span>
      </template>
      <span v-else class="t-path__name">{{ nearest }}</span>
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
/* Words before the path ("in"), the places between and the "…" for those
   folded stay whole. */
.t-path__lead,
.t-path__middle,
.t-path__fold {
  flex: none;
}
/* The first place is the one that shrinks; the nearest one, with the "…"
   before it, takes its whole width but leaves the first place 1.6em ("К…"),
   and a name longer than that ends in its own ellipsis. (Shrinking beside the
   first, by any share, a fraction of a pixel would already end it in "…".) */
.t-path__tail {
  display: flex;
  flex: none;
  min-width: 0;
  max-width: calc(100% - 1.6em);
}
.t-path__name {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
