<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Card, CardAction, Icon, icons } from '@inator3000/ui-kit/v2'
import LinkedText from './LinkedText.vue'

// A list's own text (a delivery address, a date), on its page and on its
// public link: one row with its first line. Longer text opens in place from
// that row and stays open or closed per list on this device; text that fits
// the row has nothing to open. Nothing at all without text: the list page's
// ⋯ menu adds one.
const props = withDefaults(
  defineProps<{
    /** Absent or blank: nothing is shown. */
    text?: string | null
    /** What the open or closed state is remembered under: the list's id, or its link's code. */
    storageKey: string
    /** Shows the pencil; the ⋯ menu edits it as well. */
    editable?: boolean
  }>(),
  { text: null, editable: false },
)
const emit = defineEmits<{ edit: [] }>()

const text = computed(() => props.text?.trim() ?? '')
const firstLine = computed(() => text.value.split('\n')[0].trim())
const multiline = computed(() => text.value.includes('\n'))

// A single line opens only when it is cut at the row's width. It is measured
// in whichever form is on screen; the text-only form is the wider one, so the
// two never flip back and forth at the edge.
const row = ref<HTMLElement | null>(null)
const overflowing = ref(false)
const foldable = computed(() => multiline.value || overflowing.value)
function measure() {
  if (multiline.value || !row.value) return
  const line = row.value.querySelector<HTMLElement>('.l-desc__line .t-linked, .l-desc__peek')
  if (line) overflowing.value = line.scrollWidth > line.clientWidth + 1
}
let observer: ResizeObserver | null = null
onMounted(() => {
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => measure())
    if (row.value) observer.observe(row.value)
  }
  measure()
  void document.fonts?.ready.then(measure)
})
onBeforeUnmount(() => observer?.disconnect())
watch(row, (element, before) => {
  if (before) observer?.unobserve(before)
  if (element) observer?.observe(element)
})
watch(text, async () => {
  overflowing.value = false
  await nextTick()
  measure()
})

// Closed by default, open or closed per list.
const storeKey = computed(() => `thinginator.list-description.${props.storageKey}`)
const open = ref(false)
watch(
  storeKey,
  (key) => {
    try {
      open.value = localStorage.getItem(key) === 'open'
    } catch {
      open.value = false
    }
  },
  { immediate: true },
)
function toggle() {
  open.value = !open.value
  try {
    if (open.value) localStorage.setItem(storeKey.value, 'open')
    else localStorage.removeItem(storeKey.value)
  } catch {
    // Private mode: it stays as it is for this visit.
  }
}
const bodyId = `l-desc-${Math.random().toString(36).slice(2, 8)}`
</script>

<template>
  <Card v-if="text" class="l-desc">
    <div ref="row" class="l-desc__row" :class="{ 'l-desc__row--open': foldable && open }">
      <div v-if="!foldable" class="l-desc__line"><LinkedText :text="text" /></div>
      <template v-else>
        <div v-show="open" :id="bodyId" class="l-desc__body"><LinkedText :text="text" /></div>
        <!-- One button whether open or closed, so focus stays on it. Closed, its
             name is the line it shows; open, that line is in the text instead. -->
        <button
          type="button"
          class="l-desc__toggle"
          :aria-expanded="open"
          :aria-controls="bodyId"
          @click="toggle"
        >
          <span class="l-desc__sr">Description</span>
          <span v-if="!open" class="l-desc__peek">{{ firstLine }}</span>
          <span class="l-desc__chevron" aria-hidden="true"><Icon name="expand" /></span>
        </button>
      </template>
      <span v-if="editable" class="l-desc__edit">
        <CardAction label="Edit description" @click="emit('edit')"><icons.edit /></CardAction>
      </span>
    </div>
  </Card>
</template>

<style scoped>
.l-desc__row {
  display: flex;
  align-items: center;
  gap: 4px;
  min-height: 44px;
  padding: 4px 8px 4px 4px;
}
.l-desc__row--open {
  align-items: flex-start;
}
.l-desc__line,
.l-desc__body {
  flex: 1 1 auto;
  min-width: 0;
  padding: 8px 10px;
}
.l-desc__line :deep(.t-linked) {
  overflow: hidden;
  color: var(--color-text-muted);
  text-overflow: ellipsis;
  white-space: nowrap;
}
.l-desc__toggle {
  position: relative;
  display: flex;
  flex: 1 1 auto;
  align-items: center;
  gap: 10px;
  min-width: 0;
  min-height: 36px;
  padding: 0 10px;
  border: 0;
  border-radius: 10px;
  background: none;
  color: var(--color-text-muted);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.l-desc__row--open .l-desc__toggle {
  flex: 0 0 auto;
}
/* Only a mouse lights the row: a touch screen keeps :hover where a finger last pressed. */
@media (hover: hover) and (pointer: fine) {
  .l-desc__toggle:hover {
    background: var(--color-surface-2);
  }
}
.l-desc__toggle:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: -2px;
}
.l-desc__sr {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
.l-desc__peek {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  font-size: 14px;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.l-desc__chevron {
  display: inline-flex;
  flex: 0 0 auto;
  margin-left: auto;
  transition: transform 0.15s;
}
.l-desc__row--open .l-desc__chevron {
  transform: rotate(180deg);
}
/* The pencil: with a mouse, while the row is under it or on focus; on touch or a stylus, always. */
.l-desc__edit {
  display: inline-flex;
  flex: 0 0 auto;
  opacity: 0;
  transition: opacity 0.12s;
}
.l-desc__row--open .l-desc__edit {
  margin-top: 2px;
}
.l-desc__edit:focus-within {
  opacity: 1;
}
@media (hover: hover) and (pointer: fine) {
  .l-desc:hover .l-desc__edit {
    opacity: 1;
  }
}
@media not ((hover: hover) and (pointer: fine)) {
  .l-desc__edit {
    opacity: 1;
  }
}
</style>
