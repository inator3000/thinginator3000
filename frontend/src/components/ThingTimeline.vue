<script setup lang="ts">
import { type Component, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { Button, CardAction, Icon, icons, useMediaQuery } from '@inator/ui-kit/v2'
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
    when: string
    /** A line per field, under the entry once it is opened. */
    lines?: { title: string; meta: string }[]
    /** A done maintenance entry the reader may change: opened, it offers Edit
     * and Delete, and no bin stands in its time's place. */
    changeable?: boolean
  }[]
  dense?: boolean
  /** Each entry offers "Delete entry"; the parent confirms and deletes. */
  deletable?: boolean
}>()
const emit = defineEmits<{ delete: [id: string]; edit: [id: string] }>()

// The bin takes the time's place at the row's end, after the row's own
// controls in Tab order. With a mouse it shows on the row under the pointer
// or the row keyboard focus is in, and the time comes back as they leave; a touch screen has no hover, so a deletable row shows
// the bin and no time (the parent offers deleting there in edit mode only).
const hover = useMediaQuery('(hover: hover)')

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
  <ol class="t-timeline" :class="{ 't-timeline--dense': dense }">
    <li
      v-for="event in events"
      :key="event.id"
      class="t-timeline__item"
      :class="[
        `t-timeline__item--${event.kind}`,
        { 't-timeline__item--swap': deletable && hover && !event.changeable },
      ]"
    >
      <span class="t-timeline__dot">
        <Icon :size="13"><component :is="eventIcons[event.kind]" /></Icon>
      </span>
      <div class="t-timeline__body">
        <button
          v-if="event.lines?.length || event.changeable"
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
        <span v-if="event.meta" class="t-timeline__meta">{{ event.meta }}</span>
        <span v-if="event.note" class="t-timeline__note">{{ event.note }}</span>
        <span v-if="event.changeable && opened.has(event.id)" class="t-timeline__buttons">
          <Button size="small" variant="soft" @click="emit('edit', event.id)">Edit</Button>
          <Button size="small" variant="quiet" tone="danger" @click="emit('delete', event.id)"
            >Delete</Button
          >
        </span>
        <ul v-if="event.lines?.length && opened.has(event.id)" class="t-timeline__lines">
          <li v-for="(line, index) in event.lines" :key="index">
            {{ line.title
            }}<span v-if="line.meta" class="t-timeline__line-meta">: {{ line.meta }}</span>
          </li>
        </ul>
      </div>
      <span class="t-timeline__end">
        <span v-if="!deletable || hover || event.changeable" class="t-timeline__when t-mono">{{
          event.when
        }}</span>
        <span v-if="deletable && !event.changeable" class="t-timeline__action">
          <CardAction label="Delete entry" @click="emit('delete', event.id)">
            <icons.delete />
          </CardAction>
        </span>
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
.t-timeline__when {
  padding-left: 6px;
  color: var(--color-text-dim);
  font-size: 11.5px;
  white-space: nowrap;
}
/* The time and the bin share one cell at the row's end, the bin at the right
   edge; the cell is as wide as the wider of the two, so nothing jumps when
   they swap. */
.t-timeline__end {
  display: grid;
  align-items: center;
  justify-items: end;
}
.t-timeline__end > * {
  grid-area: 1 / 1;
}
.t-timeline__action {
  display: flex;
  align-items: center;
  /* The 28px button's glyph, not its frame, on the card's inset. */
  margin-right: -6px;
}
.t-timeline__item--swap .t-timeline__action {
  opacity: 0;
  transition: opacity 120ms ease;
}
.t-timeline__item--swap .t-timeline__when {
  transition: opacity 120ms ease;
}
/* The bin shows on the row under the pointer, or on the row keyboard focus is
   in: on its toggle or a link in its title the bin comes up as the next stop,
   on the bin itself it is ringed. While a key has put focus in a row, that
   row's is the only bin shown, whatever row the pointer rests on. A click
   leaves no keyboard focus behind, so the bin goes with the pointer. */
.t-timeline__item--swap:hover .t-timeline__action,
.t-timeline__item--swap:has(:focus-visible) .t-timeline__action {
  opacity: 1;
}
.t-timeline__item--swap:hover .t-timeline__when,
.t-timeline__item--swap:has(:focus-visible) .t-timeline__when {
  opacity: 0;
}
.t-timeline:has(.t-timeline__item :focus-visible)
  .t-timeline__item--swap:hover:not(:has(:focus-visible))
  .t-timeline__action {
  opacity: 0;
}
.t-timeline:has(.t-timeline__item :focus-visible)
  .t-timeline__item--swap:hover:not(:has(:focus-visible))
  .t-timeline__when {
  opacity: 1;
}
@media (prefers-reduced-motion: reduce) {
  .t-timeline__item--swap .t-timeline__action,
  .t-timeline__item--swap .t-timeline__when {
    transition: none;
  }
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
/* Edit and Delete under an opened done entry, in line with its text. */
.t-timeline__buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}
.t-timeline__line-meta {
  color: var(--color-text-muted);
}
.t-timeline--dense .t-timeline__item {
  padding: 8px 0;
}
</style>
