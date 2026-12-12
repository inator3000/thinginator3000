<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { RouterLink } from 'vue-router'
import { Card, CardAction, CardContent, CardEmpty, CardHeader, icons } from '@inator3000/ui-kit/v2'
import type { Thing } from '../api/contracts'
import { loadTagLooks } from '../lib/tagLooks'
import TagChip from './TagChip.vue'
import type { ThingFormFocus } from '../lib/thingForm'
import { useEditMode } from '../lib/editMode'
import { useSideCard } from '../lib/sideColumn'

// The Notes & tags card; in edit mode each empty part offers to add it, in
// view mode there is no card without notes or tags. A tag opens Things
// filtered by it (an address to share, the Things page's own tag filter);
// each draws its icon and colour (the Tags page) once the tags are read.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()
const edit = useEditMode()
onMounted(() => {
  void loadTagLooks()
})
const has = computed(() => !!props.thing.notes || props.thing.tags.length > 0)
useSideCard(() => edit.value || has.value)
</script>

<template>
  <Card v-if="edit || has">
    <CardHeader title="Notes & tags">
      <template v-if="edit" #actions>
        <CardAction label="Edit notes & tags" @click="emit('edit', 'notes')">
          <icons.edit />
        </CardAction>
      </template>
    </CardHeader>
    <CardContent v-if="thing.notes || thing.tags.length || !edit">
      <p v-if="thing.notes" class="t-notes">{{ thing.notes }}</p>
      <div v-if="edit || thing.tags.length" class="t-tags">
        <RouterLink
          v-for="tag in thing.tags"
          :key="tag"
          :to="{ path: '/things', query: { tag } }"
          class="t-tag-link"
          :aria-label="`Things tagged ${tag}`"
        >
          <TagChip :name="tag" />
        </RouterLink>
        <button v-if="edit" type="button" class="t-tags__add" @click="emit('edit', 'tags')"
          >+ tag</button
        >
      </div>
    </CardContent>
    <!-- Nothing recorded yet: the one row that adds it (the tags follow once there are notes). -->
    <CardEmpty v-else @click="emit('edit', 'notes')">Add notes or tags</CardEmpty>
  </Card>
</template>

<style scoped>
.t-notes {
  margin: 0;
  color: var(--color-text);
  font-size: 14px;
  line-height: 1.45;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.t-notes + .t-tags {
  margin-top: 10px;
}
.t-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.t-tag-link {
  display: inline-flex;
  max-width: 100%;
  border-radius: 999px;
  color: inherit;
  text-decoration: none;
}
/* A 20px chip: its press area reaches 26px tall, short of the next wrapped
   line's (the row's gap is 6px), without spacing the tags out. */
.t-tag-link {
  position: relative;
}
.t-tag-link::after {
  content: '';
  position: absolute;
  inset: -3px 0;
}
.t-tag-link .ik-chip {
  cursor: pointer;
  transition: filter 0.15s ease;
}
.t-tag-link:hover .ik-chip {
  filter: brightness(1.25);
}
.t-tag-link:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
.t-tags__add {
  display: inline-flex;
  align-items: center;
  min-height: 32px;
  padding: 0 8px 0 4px;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--color-brand);
  font: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
}
/* Pressed: the quiet tint the kit's SoftButton shows, since the tap highlight
   is gone (ui-kit 1.24.1) and the button has no hover of its own. */
.t-tags__add:active:not(:disabled) {
  background: rgba(255, 255, 255, 0.075);
}
</style>
