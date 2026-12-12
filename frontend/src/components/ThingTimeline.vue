<script setup lang="ts">
import { type Component, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { Button, Icon, icons } from '@inator3000/ui-kit/v2'
import type { EventKind, TitlePart } from '../lib/thingEvents'
import '../styles/things.css'

defineProps<{
  events: {
    id: string
    kind: EventKind
    title: string
    meta: string
    note?: string
    /** The title in pieces, when one links to a page ("Fills RAM of [Gaming PC]"). */
    parts?: TitlePart[]
    /** The detail line in pieces, when one links to a page ("from [Garage]"). */
    metaParts?: TitlePart[]
    when: string
    /** A line per field, under the entry once it is opened. */
    lines?: { title: string; meta: string }[]
    /** A done maintenance entry the reader may change: in edit mode its row
     * has a pencil before the bin. */
    changeable?: boolean
  }[]
  dense?: boolean
  /** The page's edit mode: every row ends in its actions, after the time (a
   * pencil on a changeable entry, then the bin); the parent edits, confirms
   * and deletes. Outside it a row has no actions at all. */
  editing?: boolean
}>()
const emit = defineEmits<{ delete: [id: string]; edit: [id: string] }>()

// The times stand in one column at the rows' right edge, whatever the row:
// right-aligned on tabular figures. In edit mode the actions follow in a
// column of their own of one width on every row (a row without a pencil
// keeps its place empty), so the times move left together and the bins
// stand under one another. Nothing lies over a button, so all of it is the
// button; Tab goes through a row's own controls, then its pencil, then its
// bin. Always in sight there: a touch screen has no hover.

// The entries opened to their lines; none is open at first.
const opened = ref<ReadonlySet<string>>(new Set())
function toggle(id: string) {
  const next = new Set(opened.value)
  if (!next.delete(id)) next.add(id)
  opened.value = next
}

const eventIcons: Record<EventKind, Component> = {
  created: icons.add,
  edited: icons.edit,
  moved: icons.move,
  status: icons.flag,
  removed: icons.delete,
  slot: icons.part,
  photo: icons.camera,
  document: icons.document,
  maintenance: icons.maintenance,
  done: icons.maintenance,
}
</script>

<template>
  <ol class="t-timeline" :class="{ 't-timeline--dense': dense, 't-timeline--editing': editing }">
    <li
      v-for="event in events"
      :key="event.id"
      class="t-timeline__item"
      :class="`t-timeline__item--${event.kind}`"
    >
      <span class="t-timeline__dot">
        <Icon :size="13"><component :is="eventIcons[event.kind]" /></Icon>
      </span>
      <div class="t-timeline__body">
        <button
          v-if="event.lines?.length"
          type="button"
          class="t-timeline__toggle"
          :aria-expanded="opened.has(event.id)"
          @click="toggle(event.id)"
        >
          <span class="t-timeline__title">{{ event.title }}</span>
          <Icon class="t-timeline__chevron" :size="14" aria-hidden="true"><icons.expand /></Icon>
        </button>
        <span v-else-if="event.parts" class="t-timeline__title"
          ><template v-for="(part, index) in event.parts" :key="index"
            ><RouterLink v-if="part.to" :to="part.to" class="t-text-link">{{
              part.text
            }}</RouterLink><template v-else>{{ part.text }}</template></template
          ></span
        >
        <span v-else class="t-timeline__title">{{ event.title }}</span>
        <span v-if="event.metaParts" class="t-timeline__meta"
          ><template v-for="(part, index) in event.metaParts" :key="index"
            ><RouterLink v-if="part.to" :to="part.to" class="t-text-link">{{
              part.text
            }}</RouterLink><template v-else>{{ part.text }}</template></template
          ></span
        >
        <span v-else-if="event.meta" class="t-timeline__meta">{{ event.meta }}</span>
        <span v-if="event.note" class="t-timeline__note">{{ event.note }}</span>
        <ul v-if="event.lines?.length && opened.has(event.id)" class="t-timeline__lines">
          <li v-for="(line, index) in event.lines" :key="index">
            {{ line.title
            }}<span v-if="line.meta" class="t-timeline__line-meta">: {{ line.meta }}</span>
          </li>
        </ul>
      </div>
      <span class="t-timeline__when t-mono">{{ event.when }}</span>
      <span v-if="editing" class="t-timeline__actions">
        <Button
          v-if="event.changeable"
          variant="ghost"
          size="small"
          shape="round"
          icon-only
          aria-label="Edit entry"
          title="Edit entry"
          @click="emit('edit', event.id)"
        >
          <template #icon>
            <Icon :size="14"><icons.edit /></Icon>
          </template>
        </Button>
        <span v-else class="t-timeline__slot" aria-hidden="true" />
        <Button
          variant="ghost"
          tone="danger"
          size="small"
          shape="round"
          icon-only
          aria-label="Delete entry"
          title="Delete entry"
          @click="emit('delete', event.id)"
        >
          <template #icon>
            <Icon :size="14"><icons.delete /></Icon>
          </template>
        </Button>
      </span>
    </li>
  </ol>
</template>

<style scoped>
.t-timeline {
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-timeline__item {
  position: relative;
  display: grid;
  grid-template-columns: 26px minmax(0, 1fr) auto;
  align-items: center;
  column-gap: 12px;
  padding: 10px 0;
}
.t-timeline--editing .t-timeline__item {
  grid-template-columns: 26px minmax(0, 1fr) auto auto;
}
.t-timeline__item::before {
  position: absolute;
  top: 0;
  bottom: 0;
  left: 12.5px;
  width: 1px;
  background: var(--color-border);
  content: '';
}
.t-timeline__item:first-child::before {
  top: 50%;
}
.t-timeline__item:last-child::before {
  bottom: 50%;
}
.t-timeline__item:only-child::before {
  display: none;
}
.t-timeline__dot {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border: 1px solid var(--color-border);
  border-radius: 50%;
  background: var(--color-surface-2);
  color: var(--color-text-muted);
}
.t-timeline__item--created .t-timeline__dot {
  border-color: rgba(91, 231, 169, 0.35);
  color: var(--thing-ok);
}
.t-timeline__item--moved .t-timeline__dot {
  border-color: rgba(112, 192, 232, 0.35);
  color: var(--thing-info);
}
.t-timeline__item--status .t-timeline__dot {
  border-color: rgba(245, 196, 81, 0.35);
  color: var(--thing-wanted);
}
.t-timeline__item--slot .t-timeline__dot {
  border-color: color-mix(in srgb, var(--color-brand) 40%, transparent);
  color: var(--color-brand);
}
.t-timeline__item--photo .t-timeline__dot,
.t-timeline__item--document .t-timeline__dot {
  border-color: color-mix(in srgb, var(--thing-info) 35%, transparent);
  color: var(--thing-info);
}
.t-timeline__item--done .t-timeline__dot {
  border-color: rgba(91, 231, 169, 0.35);
  color: var(--thing-ok);
}
.t-timeline__item--removed .t-timeline__dot {
  border-color: color-mix(in srgb, var(--color-brand) 40%, transparent);
  color: var(--color-brand);
}
.t-timeline__body {
  display: grid;
  min-width: 0;
}
.t-timeline__title {
  display: -webkit-box;
  overflow: hidden;
  color: var(--color-text-strong);
  font-size: 14px;
  line-height: 1.3;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.t-timeline__meta {
  margin-top: 1px;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-timeline__note {
  margin-top: 4px;
  color: var(--color-text);
  font-size: 13px;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
/* One column of times at the row's end: right-aligned on figures of one
   width, at least a date's room, so every row's time ends on one edge. */
.t-timeline__when {
  min-width: 10ch;
  color: var(--color-text-dim);
  font-size: 11.5px;
  font-variant-numeric: tabular-nums;
  text-align: right;
  white-space: nowrap;
}
/* Edit mode's actions after the time: two 28px places on every row, the
   pencil's left empty where there is none, so the bins line up. The bin's
   glyph, not its frame, stands on the card's inset. */
.t-timeline__actions {
  display: grid;
  grid-template-columns: 28px 28px;
  gap: 2px;
  align-items: center;
  margin-right: -6px;
  /* The pencil's glyph, not its frame, a gap's width after the time. */
  margin-left: -6px;
}
.t-timeline__slot {
  width: 28px;
}
/* A disclosure row the kit does not have yet (the Thing page's "+ N empty
   fields" wants one too): a native button with the kit's tokens, like the
   kit's own "Add more parameters" in MeasurementEventModal. */
.t-timeline__toggle {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 4px;
  margin: 0;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.t-timeline__toggle:focus-visible {
  border-radius: 4px;
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
.t-timeline__chevron {
  flex: 0 0 auto;
  color: var(--color-text-muted);
  transition: transform 120ms ease;
}
.t-timeline__toggle[aria-expanded='true'] .t-timeline__chevron {
  transform: rotate(180deg);
}
@media (prefers-reduced-motion: reduce) {
  .t-timeline__chevron {
    transition: none;
  }
}
.t-timeline__lines {
  display: grid;
  gap: 4px;
  margin: 6px 0 0;
  padding: 0 0 0 10px;
  border-left: 2px solid var(--color-border);
  list-style: none;
  color: var(--color-text);
  font-size: 13px;
  line-height: 1.35;
  overflow-wrap: anywhere;
}
.t-timeline__line-meta {
  color: var(--color-text-muted);
}
.t-timeline--dense .t-timeline__item {
  padding: 8px 0;
}
</style>
