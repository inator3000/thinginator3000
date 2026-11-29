<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

// A tile's value on the Thing page (the Details card's, a class's): whole up
// to four lines, wrapped in its tile, and past that cut with "…" (things.css,
// `.t-spec__value`). A cut value is whole in its tooltip, and a tap or a
// click on it (Enter or Space from the keyboard) shows it whole in place;
// another folds it again. One that fits stays plain text: no button, no stop
// for Tab, no tooltip. A screen reader reads it whole either way, the cut is
// only drawn. A link (LinkValue) is one line with its own cut, never four.
const props = defineProps<{
  /** The value as text: the tooltip of a cut one. */
  text: string
}>()

const box = ref<HTMLElement | null>(null)
const cut = ref(false)
const open = ref(false)

/** Whether the value is cut at its fourth line; not while it is open, when nothing is. */
function measure() {
  const element = box.value
  if (!element || open.value) return
  cut.value = element.scrollHeight > element.clientHeight + 1
}

const toggles = computed(() => cut.value || open.value)

function toggle(event: Event) {
  if (!toggles.value) return
  // A drag that selected some of it (a serial to copy) is not a tap.
  const selection = window.getSelection()
  if (
    event.type === 'click' &&
    selection &&
    !selection.isCollapsed &&
    box.value?.contains(selection.anchorNode)
  )
    return
  // Folded again, it shrinks back to four lines: the observer measures it then.
  open.value = !open.value
}

let observer: ResizeObserver | undefined
onMounted(() => {
  measure()
  if (typeof ResizeObserver === 'undefined' || !box.value) return
  // The tile's width (the window, the sidebar) and the font arriving change where it is cut.
  observer = new ResizeObserver(() => measure())
  observer.observe(box.value)
})
onBeforeUnmount(() => observer?.disconnect())

// Another value (an edit saved) is measured again: it may fit now, or no longer.
watch(
  () => props.text,
  () => void nextTick(measure),
)
</script>

<template>
  <span
    ref="box"
    class="t-spec__value"
    :class="{ 't-spec__value--open': open }"
    :title="cut && !open ? text : undefined"
    :role="toggles ? 'button' : undefined"
    :tabindex="toggles ? 0 : undefined"
    :aria-expanded="toggles ? open : undefined"
    @click="toggle"
    @keydown.enter.prevent="toggle"
    @keydown.space.prevent="toggle"
    ><slot /></span
  >
</template>
