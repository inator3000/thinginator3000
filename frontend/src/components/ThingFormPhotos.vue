<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Button,
  Icon,
  icons,
  InlineNotice,
  Loading,
  PhotoThumb,
  PhotoViewer,
  ToneChip,
  useScopedLoader,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { Photo } from '../api/contracts'
import { images } from '../lib/files'
import { photoLabel, photoViewerItems } from '../lib/photos'

// The Edit form's photos of a Thing, in the page's order (the cover first): a
// tap opens one in the image viewer; Remove takes one off and the form's Save
// deletes it (`removed`, the ids taken off), Undo brings it back. Adding is
// the field's drop zone under them.
const props = defineProps<{ thingId: string; thingName: string }>()
const removed = defineModel<string[]>('removed', { required: true })

const photos = ref<Photo[]>([])
const loader = useScopedLoader({
  scope: () => props.thingId || null,
  load: (id: string, { signal }) => api.photos(id, { signal }),
  apply: (loaded) => {
    photos.value = loaded.items
  },
  reset: () => {
    photos.value = []
  },
  errorMessage: (error) => requestFailureMessage(error, 'Photos could not be loaded'),
})

const isRemoved = (photo: Photo) => removed.value.includes(photo.id)
function remove(photo: Photo) {
  if (!isRemoved(photo)) removed.value = [...removed.value, photo.id]
}
function undo(photo: Photo) {
  removed.value = removed.value.filter((id) => id !== photo.id)
}

const viewerItems = computed(() => photoViewerItems(photos.value, props.thingName))
const openIndex = ref<number | null>(null)
</script>

<template>
  <div class="t-form-photos">
    <Loading v-if="loader.loading.value && !photos.length" compact />
    <InlineNotice v-else-if="loader.error.value" tone="error">{{
      loader.error.value
    }}</InlineNotice>
    <ul v-else-if="photos.length" class="t-form-photos__list">
      <li
        v-for="(photo, index) in photos"
        :key="photo.id"
        class="t-form-photos__item"
        :class="{ 't-form-photos__item--removed': isRemoved(photo) }"
      >
        <span class="t-form-photos__thumb">
          <PhotoThumb
            :url="photo.thumbnail_url"
            :images="images"
            :label="photoLabel(thingName, index + 1)"
            @open="openIndex = index"
          />
          <ToneChip v-if="photo.is_cover" tone="brand" compact class="t-form-photos__cover">
            <template #leading><Icon name="favourite" :size="12" /></template>
            Cover
          </ToneChip>
        </span>
        <Button
          v-if="isRemoved(photo)"
          size="small"
          variant="quiet"
          :aria-label="`Undo removing photo ${index + 1}`"
          @click="undo(photo)"
          >Undo</Button
        >
        <Button
          v-else
          size="small"
          variant="quiet"
          tone="danger"
          icon-only
          :aria-label="`Remove photo ${index + 1}`"
          :title="`Remove photo ${index + 1}`"
          @click="remove(photo)"
        >
          <template #icon><icons.delete /></template>
        </Button>
      </li>
    </ul>
    <p v-if="removed.length" class="t-form-photos__note" role="status">
      {{
        removed.length === 1 ? 'Save deletes the photo taken off.' : `Save deletes the ${removed.length} photos taken off.`
      }}
    </p>
    <PhotoViewer
      v-model:index="openIndex"
      :items="viewerItems"
      :images="images"
      originals="open"
      :label="`Photos of ${thingName}`"
    />
  </div>
</template>

<style scoped>
.t-form-photos__list {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-form-photos__item {
  display: grid;
  justify-items: center;
  gap: 4px;
  width: 84px;
}
.t-form-photos__thumb {
  position: relative;
  display: block;
  width: 84px;
  height: 84px;
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 10px;
}
.t-form-photos__thumb :deep(.ik-photo-thumb) {
  width: 100%;
  height: 100%;
}
.t-form-photos__cover {
  position: absolute;
  bottom: 4px;
  left: 4px;
  pointer-events: none;
}
/* Taken off: still there until Save, faded and crossed out by its Undo. */
.t-form-photos__item--removed .t-form-photos__thumb {
  opacity: 0.35;
}
.t-form-photos__note {
  margin: 8px 0 0;
  color: var(--color-text-muted);
  font-size: var(--inator-font-caption);
}
</style>
