<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Button,
  FileDropzone,
  type FileListItem,
  FileList,
  Icon,
  icons,
  IK_MOBILE_BREAKPOINT,
  LoadFailure,
  Loading,
  PHOTO_ACCEPT,
  PhotoViewer,
  useMediaQuery,
  useScopedLoader,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { Photo } from '../api/contracts'
import { images, sizeText } from '../lib/files'
import {
  coverKey,
  keptOrder,
  movedEntries,
  type PhotoEntry,
  photoEntries,
  withCover,
} from '../lib/photoList'
import { photoLabel, photoViewerItems } from '../lib/photos'

// The Thing form's photos as one list: the Thing's saved
// photos (an edited Thing) and those picked in the form are the same row, a
// picture of the photo, its name over its type and size (or how its upload
// goes while Save sends it), and at its end Cover (★, filled on the cover:
// the first photo) and Remove. The handle drags a row (Alt+↑ / Alt+↓ move it
// too); Cover makes a photo the first. Nothing is sent until Save: a saved
// photo taken off stays, faded, with Undo (`removed`); a picked one goes at
// once (`files`); the order the user left is `order` (empty: as it was).
// The compact drop zone under the list takes more.
const props = defineProps<{
  /** The edited Thing; none for a new one (only picked photos). */
  thingId?: string
  thingName: string
  /** How each picked file's upload goes while Save sends it (by `fileKey`). */
  uploads?: Readonly<
    Record<string, { state: 'waiting' | 'busy' | 'done' | 'error'; message?: string }>
  >
}>()
const FORMATS = 'JPEG, PNG, WebP or AVIF'
const narrow = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)
const files = defineModel<File[]>('files', { required: true })
const removed = defineModel<string[]>('removed', { required: true })
const order = defineModel<string[]>('order', { required: true })

const saved = ref<Photo[]>([])
const loader = useScopedLoader({
  scope: () => props.thingId || null,
  load: (id: string, { signal }) => api.photos(id, { signal }),
  apply: (loaded) => {
    saved.value = loaded.items
  },
  reset: () => {
    saved.value = []
  },
  errorMessage: (error) => requestFailureMessage(error, 'Photos could not be loaded'),
})

const entries = computed(() => photoEntries(saved.value, files.value, order.value))
const cover = computed(() => coverKey(entries.value, removed.value))
const name = computed(() => props.thingName || 'New thing')

function keep(next: PhotoEntry[]) {
  order.value = keptOrder(next, saved.value, files.value)
}

// The cover says so first on its line: "Cover · image/jpeg · 356.8 KB".
function plainMeta(entry: PhotoEntry) {
  const [type, size] =
    entry.kind === 'saved'
      ? [entry.photo.content_type, entry.photo.size_bytes]
      : [entry.file.type || 'file', entry.file.size]
  return `${entry.key === cover.value ? 'Cover · ' : ''}${type} · ${sizeText(size)}`
}

function uploadMeta(entry: PhotoEntry): Pick<FileListItem, 'meta' | 'state'> {
  if (entry.kind === 'saved') {
    return removed.value.includes(entry.key) ? { state: 'removed' } : { meta: plainMeta(entry) }
  }
  const upload = props.uploads?.[entry.key]
  if (!upload) return { meta: plainMeta(entry) }
  if (upload.state === 'busy') return { meta: 'Uploading…', state: 'busy' }
  if (upload.state === 'waiting') return { meta: 'Waiting to upload' }
  if (upload.state === 'done') return { meta: 'Uploaded' }
  return { meta: upload.message || 'Could not be added', state: 'error' }
}

const items = computed<FileListItem[]>(() =>
  entries.value.map((entry, index) => ({
    key: entry.key,
    label: photoLabel(name.value, index + 1),
    ...(entry.kind === 'saved'
      ? {
          name: entry.photo.name,
          type: entry.photo.content_type,
          size: entry.photo.size_bytes,
          thumbnailUrl: entry.photo.thumbnail_url,
          openable: true,
        }
      : { file: entry.file, openable: false }),
    ...uploadMeta(entry),
  })),
)

function move(from: number, to: number) {
  keep(movedEntries(entries.value, from, to))
}
function makeCover(index: number) {
  if (entries.value[index]?.key === cover.value) return
  keep(withCover(entries.value, index))
}
function remove(index: number) {
  const entry = entries.value[index]
  if (!entry) return
  if (entry.kind === 'new') {
    files.value = files.value.filter((file) => file !== entry.file)
    keep(entries.value)
  } else if (!removed.value.includes(entry.key)) removed.value = [...removed.value, entry.key]
}
function undo(index: number) {
  const key = entries.value[index]?.key
  removed.value = removed.value.filter((id) => id !== key)
}

// The viewer pages through the saved photos in the list's order.
const viewed = computed(() =>
  entries.value.flatMap((entry) => (entry.kind === 'saved' ? [entry.photo] : [])),
)
const viewerItems = computed(() => photoViewerItems(viewed.value, name.value))
const openIndex = ref<number | null>(null)
function open(index: number) {
  const entry = entries.value[index]
  if (entry?.kind !== 'saved') return
  openIndex.value = viewed.value.findIndex((photo) => photo.id === entry.key)
}

const zoneTitle = computed(() =>
  entries.value.length ? 'Add more photos' : 'Drop or choose photos',
)
const takenOff = computed(() => removed.value.length)
</script>

<template>
  <div class="t-form-photos">
    <Loading v-if="loader.loading.value && !saved.length" compact />
    <LoadFailure
      v-else-if="loader.error.value"
      :message="loader.error.value"
      @retry="loader.load"
    />
    <FileList
      v-if="items.length"
      :items="items"
      :images="images"
      reorderable
      openable
      label="Photos"
      @move="move"
      @open="open"
    >
      <template #actions="{ item, index }">
        <template v-if="item.state === 'removed'">
          <Button
            size="small"
            variant="quiet"
            :aria-label="`Undo removing photo ${index + 1}`"
            @click="undo(index)"
            >Undo</Button
          >
        </template>
        <template v-else>
          <Button
            size="small"
            variant="quiet"
            icon-only
            class="t-form-photos__cover"
            :class="{ 't-form-photos__cover--on': item.key === cover }"
            :aria-label="`Cover photo ${index + 1}`"
            :aria-pressed="item.key === cover ? 'true' : 'false'"
            :title="item.key === cover ? 'The cover' : 'Make it the cover'"
            @click="makeCover(index)"
          >
            <template #icon><Icon name="favourite" :size="16" /></template>
          </Button>
          <Button
            size="small"
            variant="quiet"
            tone="danger"
            icon-only
            :aria-label="`Remove photo ${index + 1}`"
            :title="`Remove photo ${index + 1}`"
            @click="remove(index)"
          >
            <template #icon><icons.delete /></template>
          </Button>
        </template>
      </template>
    </FileList>
    <p v-if="takenOff" class="t-form-photos__note" role="status">
      {{
        takenOff === 1 ? 'Save deletes the photo taken off.' : `Save deletes the ${takenOff} photos taken off.`
      }}
    </p>
    <FileDropzone
      v-model="files"
      :accept="PHOTO_ACCEPT"
      multiple
      compact
      :listed="false"
      :title="zoneTitle"
      :more-title="zoneTitle"
      :phone-title="items.length ? 'Add more photos' : 'Choose photos'"
      camera
      active-title="Drop photos here"
      :hint="narrow ? '' : FORMATS"
    />
    <!-- Beside the camera there is no room for them in the zone. -->
    <p v-if="narrow" class="t-form-photos__note">{{ FORMATS }}</p>
    <PhotoViewer
      v-model:index="openIndex"
      :items="viewerItems"
      :images="images"
      originals="open"
      :label="`Photos of ${name}`"
    />
  </div>
</template>

<style scoped>
.t-form-photos {
  display: grid;
  gap: 8px;
  min-width: 0;
}
/* The cover's star filled in the brand's ink; the others' an outline. */
.t-form-photos__cover--on {
  color: var(--color-brand);
}
/* Each shape of the glyph is unfilled by its own attribute: a rule fills it. */
.t-form-photos__cover--on :deep(svg *) {
  fill: currentColor;
}
.t-form-photos__note {
  margin: 0;
  color: var(--color-text-muted);
  font-size: var(--inator-font-caption);
}
</style>
