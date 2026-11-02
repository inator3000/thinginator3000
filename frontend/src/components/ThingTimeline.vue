<script setup lang="ts">
import type { Component } from 'vue'
import { NIcon } from 'naive-ui'
import { ActionMenu, SoftButton, useMediaQuery, CardAction } from '@inator/ui-kit'
import {
  AddOutline,
  BuildOutline,
  CameraOutline,
  CreateOutline,
  EllipsisVerticalOutline,
  ExtensionPuzzleOutline,
  DocumentTextOutline,
  FlagOutline,
  SwapHorizontalOutline,
  TrashOutline,
} from '@vicons/ionicons5'
import type { EventKind } from '../lib/things'

defineProps<{
  events: {
    id: string
    kind: EventKind
    title: string
    meta: string
    note?: string
    when: string
  }[]
  dense?: boolean
  /** Each entry offers "Delete entry"; the parent confirms and deletes. */
  deletable?: boolean
}>()
const emit = defineEmits<{ delete: [id: string] }>()

// With a mouse the bin shows on the row under the pointer (or holding focus);
// a touch screen has no hover, so each row keeps a quiet ⋮ menu instead.
const hover = useMediaQuery('(hover: hover)')
const rowMenu = [{ key: 'delete', label: 'Delete entry' }]

const icons: Record<EventKind, Component> = {
  created: AddOutline,
  edited: CreateOutline,
  moved: SwapHorizontalOutline,
  status: FlagOutline,
  removed: TrashOutline,
  slot: ExtensionPuzzleOutline,
  photo: CameraOutline,
  document: DocumentTextOutline,
  maintenance: BuildOutline,
}
</script>

<template>
  <ol class="t-timeline" :class="{ 't-timeline--dense': dense }">
    <li
      v-for="event in events"
      :key="event.id"
      class="t-timeline__item"
      :class="[`t-timeline__item--${event.kind}`, { 't-timeline__item--deletable': deletable }]"
    >
      <span class="t-timeline__dot">
        <n-icon :size="13"><component :is="icons[event.kind]" /></n-icon>
      </span>
      <div class="t-timeline__body">
        <span class="t-timeline__title">{{ event.title }}</span>
        <span v-if="event.meta" class="t-timeline__meta">{{ event.meta }}</span>
        <span v-if="event.note" class="t-timeline__note">{{ event.note }}</span>
      </div>
      <span class="t-timeline__when t-mono">{{ event.when }}</span>
      <span v-if="deletable" class="t-timeline__action">
        <CardAction
          v-if="hover"
          label="Delete entry"
          :icon="TrashOutline"
          @click="emit('delete', event.id)"
        />
        <ActionMenu
          v-else
          :options="rowMenu"
          :aria-label="`${event.title} actions`"
          @select="emit('delete', event.id)"
        >
          <template #trigger="{ ariaLabel }">
            <SoftButton size="tiny" variant="quiet" icon-only :aria-label="ariaLabel">
              <template #icon
                ><n-icon :size="17"><EllipsisVerticalOutline /></n-icon></template
              >
            </SoftButton>
          </template>
        </ActionMenu>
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
.t-timeline__item--deletable {
  grid-template-columns: 26px minmax(0, 1fr) auto auto;
}
.t-timeline__action {
  display: flex;
  align-items: center;
  margin-left: -6px;
}
/* The bin keeps its place while hidden, so the time does not jump under the pointer. */
@media (hover: hover) {
  .t-timeline__action {
    opacity: 0;
    transition: opacity 120ms ease;
  }
  .t-timeline__item:hover .t-timeline__action,
  .t-timeline__item:focus-within .t-timeline__action {
    opacity: 1;
  }
}
.t-timeline--dense .t-timeline__item {
  padding: 8px 0;
}
</style>
