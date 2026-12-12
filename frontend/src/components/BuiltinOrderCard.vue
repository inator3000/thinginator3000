<script setup lang="ts">
import { nextTick, ref, useId } from 'vue'
import { ActionMenu, Card, CardHeader, Icon, ToneChip, useReorder } from '@inator3000/ui-kit/v2'
import type { DraftPlace } from '../lib/builtin'
import { FIELD_TYPE_LABELS } from '../lib/classes'

// A built-in class's fields, its own and the workspace's custom ones, in one
// list in the order every thing's page and edit form show them: the one place
// they are put in order (the Custom fields card moves nothing). Moved with
// the kit's reorder: dragged by the handle, ↑ ↓ on a focused handle, Alt+↑ /
// Alt+↓ anywhere in the row (as the kit's FileList), or Move up / Move down
// in the row's ⋮; the focus goes with the field.
const props = defineProps<{
  places: DraftPlace[]
  blockName: string
  readonly?: boolean
}>()
const emit = defineEmits<{ 'update:order': [order: string[]] }>()

const TYPE_LABELS: Record<string, string> = {
  ...FIELD_TYPE_LABELS,
  date: 'Date',
  money: 'Price and currency',
}

const name = (place: DraftPlace) =>
  place.kind === 'builtin' ? place.name : place.field.name.trim() || 'New field'
const type = (place: DraftPlace) =>
  TYPE_LABELS[place.kind === 'builtin' ? place.type : place.field.type] ?? ''

function moved(from: number, to: number) {
  const order = props.places.map((place) => place.key)
  order.splice(to, 0, ...order.splice(from, 1))
  emit('update:order', order)
}

const hintId = useId()
const list = ref<HTMLElement | null>(null)
const reorder = useReorder({
  container: list,
  enabled: () => !props.readonly,
  handle: '.ik-reorder-handle',
  label: (index) => (props.places[index] ? name(props.places[index]) : 'Field'),
  onMove: moved,
})

// ↑ ↓ on the handle, Alt+↑ / Alt+↓ on anything in the row.
function onKey(event: KeyboardEvent, index: number) {
  if (props.readonly || event.defaultPrevented) return
  const by = event.key === 'ArrowUp' ? -1 : event.key === 'ArrowDown' ? 1 : 0
  if (!by || event.ctrlKey || event.metaKey || event.shiftKey) return
  const target = event.target as HTMLElement
  if (!event.altKey && !target.classList.contains('ik-reorder-handle')) return
  // An open ⋮'s menu keeps its keys.
  if (target.closest('[role="menu"]')) return
  event.preventDefault()
  const to = index + by
  if (to < 0 || to >= props.places.length) return
  // The row is moved in the page, and a moved node loses focus: what had it takes it back.
  reorder.move(index, to)
  void nextTick(() => target.focus())
}

const menu = (index: number) => [
  { key: 'up', label: 'Move up', disabled: index === 0 },
  { key: 'down', label: 'Move down', disabled: index === props.places.length - 1 },
]
</script>

<template>
  <Card>
    <CardHeader title="Order" :hint="String(places.length)" />
    <p class="o-lead">
      How {{ blockName }} lists its fields on every thing's page and in its edit form, two to a row
      (one on a phone).
    </p>
    <ol ref="list" class="o-list" :aria-label="`${blockName} fields in order`">
      <li
        v-for="(place, index) in places"
        :key="place.key"
        class="o-row"
        v-bind="reorder.item(index)"
        data-order-row
        @keydown="onKey($event, index)"
      >
        <button
          v-if="!readonly"
          type="button"
          class="o-handle ik-reorder-handle"
          :aria-label="`Move ${name(place)}`"
          aria-roledescription="drag handle"
          :aria-describedby="hintId"
          title="Drag, or press ↑ ↓, to move"
        >
          <Icon name="drag" :size="18" />
        </button>
        <span class="o-name">
          <span class="t-line t-strong">{{ name(place) }}</span>
          <span class="t-meta"
            >{{ type(place)
            }}<template v-if="place.kind === 'builtin' && place.hidden"> · hidden</template></span
          >
        </span>
        <ToneChip v-if="place.kind === 'builtin'" compact>Built-in</ToneChip>
        <!-- A row's action shown as its icon: quiet, frameless at rest. -->
        <ActionMenu
          v-if="!readonly"
          :options="menu(index)"
          variant="quiet"
          :aria-label="`${name(place)}: move`"
          @select="(key) => reorder.move(index, key === 'up' ? index - 1 : index + 1)"
        />
      </li>
    </ol>
    <span :id="hintId" class="o-spoken"
      >Drag, or press up or down arrow, to move the field. Alt with up or down arrow moves it from
      anywhere in its row.</span
    >
  </Card>
</template>

<style scoped>
.o-lead {
  margin: 0;
  padding: 0 var(--ik-card-inset, 20px) 10px;
  color: var(--color-text-muted);
  font-size: var(--inator-font-caption);
}
.o-list {
  position: relative;
  display: grid;
  margin: 0;
  padding: 0;
  list-style: none;
}
.o-row {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 52px;
  padding: 6px var(--ik-card-inset, 20px) 6px 10px;
  border-top: 1px solid var(--color-border);
  background: var(--color-surface);
}
.o-name {
  display: grid;
  flex: 1;
  min-width: 0;
}
.o-handle {
  display: inline-grid;
  flex: none;
  place-items: center;
  width: 34px;
  height: 34px;
  padding: 0;
  border: 0;
  border-radius: 8px;
  background: none;
  color: var(--color-text-muted);
  cursor: grab;
  touch-action: none;
}
.o-handle:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: -2px;
}
@media (hover: hover) and (pointer: fine) {
  .o-handle:hover {
    background: var(--color-surface-2);
    color: var(--color-text);
  }
}
.ik-reorder-lifted .o-handle {
  cursor: grabbing;
}
/* Words for a screen reader only. */
.o-spoken {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
  white-space: nowrap;
}
</style>
