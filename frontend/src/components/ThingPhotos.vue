<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NIcon } from 'naive-ui'
import {
  AddOutline,
  CameraOutline,
  ChevronBackOutline,
  ChevronForwardOutline,
  ImagesOutline,
  StarOutline,
} from '@vicons/ionicons5'
import {
  INATOR_MOBILE_BREAKPOINT,
  InlineNotice,
  LoadingState,
  ModalCard,
  PageCard,
  SectionHeader,
  SoftButton,
  ToneChip,
  useMediaQuery,
  useScopedLoader,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../api/client'
import type { Photo } from '../api/contracts'
import { isOutsideFileDrag, trackInPageDrags } from '../lib/drag'
import { formatBytes, PHOTO_ACCEPT, useAuthedImage, useOwnedObjectUrl } from '../lib/files'
import CardAction from './CardAction.vue'
import PhotoBackdrop from './PhotoBackdrop.vue'
import PhotoThumb from './PhotoThumb.vue'

const props = defineProps<{ thingId: string; thingName: string }>()
const emit = defineEmits<{ changed: [] }>()

const isMobile = useMediaQuery(`(max-width: ${INATOR_MOBILE_BREAKPOINT}px)`)
const photos = ref<Photo[]>([])
const limit = ref(20)
const uploading = ref('')
const problems = ref<string[]>([])
const picker = ref<HTMLInputElement | null>(null)
const camera = ref<HTMLInputElement | null>(null)

const loader = useScopedLoader({
  scope: () => props.thingId || null,
  load: (id: string, { signal }) => api.photos(id, { signal }),
  apply: (loaded) => {
    photos.value = loaded.items
    limit.value = loaded.limit
  },
  reset: () => {
    photos.value = []
    problems.value = []
  },
  errorMessage: (error) => requestFailureMessage(error, 'Photos could not be loaded'),
})

const cover = computed(() => photos.value[0] ?? null)
const others = computed(() => photos.value.slice(1))
const full = computed(() => photos.value.length >= limit.value)
// Beside the cover (under it on a phone, three across), up to two more; the
// last one shown says how many more there are. Beside the cover they show
// whole like the cover; a phone's small strip crops them.
const shown = computed(() => others.value.slice(0, isMobile.value ? 3 : 2))
const hidden = computed(() => others.value.length - shown.value.length)
// No photos: the card is one line that adds the first.
const none = computed(
  () => !photos.value.length && !loader.error.value && !(loader.loading.value && !uploading.value),
)
const coverSrc = useAuthedImage(computed(() => cover.value?.thumbnail_url))

function pick(input: HTMLInputElement | null) {
  if (!full.value && !uploading.value) input?.click()
}

async function onPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  input.value = ''
  await add(files)
}

// Photos dragged onto the card from the desktop — never one of the page's own
// photos nudged with the mouse.
trackInPageDrags()
const dragging = ref(false)
function onDragOver(event: DragEvent) {
  if (!event.dataTransfer || !isOutsideFileDrag(event) || full.value || uploading.value) return
  event.preventDefault()
  event.dataTransfer.dropEffect = 'copy'
  dragging.value = true
}
function onDragLeave(event: DragEvent) {
  const card = event.currentTarget as HTMLElement | null
  if (!card?.contains(event.relatedTarget as Node | null)) dragging.value = false
}
function onDrop(event: DragEvent) {
  dragging.value = false
  if (!isOutsideFileDrag(event)) return
  const files = [...(event.dataTransfer?.files ?? [])]
  if (!files.length || full.value || uploading.value) return
  event.preventDefault()
  void add(files)
}

async function add(files: File[]) {
  if (!files.length) return
  problems.value = []
  const room = limit.value - photos.value.length
  if (files.length > room) {
    problems.value.push(`Only ${room} more ${room === 1 ? 'photo fits' : 'photos fit'}.`)
  }
  const batch = files.slice(0, Math.max(room, 0))
  let added = 0
  for (const [index, file] of batch.entries()) {
    uploading.value = batch.length > 1 ? `Uploading ${index + 1} of ${batch.length}…` : 'Uploading…'
    try {
      photos.value = [...photos.value, await api.uploadPhoto(props.thingId, file)]
      added += 1
    } catch (error) {
      problems.value.push(`${file.name}: ${requestFailureMessage(error, 'could not be added')}`)
    }
  }
  uploading.value = ''
  if (added) emit('changed')
}

// Lightbox
const openIndex = ref<number | null>(null)
const open = computed(() => (openIndex.value === null ? null : photos.value[openIndex.value]))
const showLightbox = computed({
  get: () => open.value !== null,
  set: (value) => {
    if (!value) openIndex.value = null
  },
})
const openThumb = useAuthedImage(computed(() => open.value?.thumbnail_url))
// Up to 25 MB each: never in the thumbnail cache, released when the lightbox moves on.
const openOriginal = useOwnedObjectUrl(computed(() => open.value?.original_url))
const busy = ref(false)
const confirmDelete = ref(false)
const actionError = ref('')
watch(openIndex, () => {
  confirmDelete.value = false
  actionError.value = ''
})

// The name says nothing a reader needs (files are named by the camera); the
// alt text says whose photo it is and which.
function photoLabel(photo: Photo) {
  return `${props.thingName}, photo ${photos.value.indexOf(photo) + 1}`
}

function show(photo: Photo) {
  openIndex.value = photos.value.findIndex((item) => item.id === photo.id)
}
function step(delta: number) {
  if (openIndex.value === null || !photos.value.length) return
  openIndex.value = (openIndex.value + delta + photos.value.length) % photos.value.length
}

async function makeCover() {
  const photo = open.value
  if (!photo) return
  busy.value = true
  actionError.value = ''
  try {
    photos.value = (await api.setCover(props.thingId, photo.id)).items
    openIndex.value = 0
    emit('changed')
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The cover could not be changed')
  } finally {
    busy.value = false
  }
}

async function remove() {
  const photo = open.value
  if (!photo) return
  if (!confirmDelete.value) {
    confirmDelete.value = true
    return
  }
  busy.value = true
  actionError.value = ''
  try {
    await api.deletePhoto(props.thingId, photo.id)
    photos.value = (await api.photos(props.thingId)).items
    openIndex.value = null
    emit('changed')
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The photo could not be deleted')
  } finally {
    busy.value = false
  }
}

async function download() {
  const photo = open.value
  if (!photo) return
  try {
    downloadBlob(await api.fileBlob(photo.original_url), photo.name)
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The photo could not be downloaded')
  }
}
</script>

<template>
  <PageCard
    :flush="none"
    class="t-photos-card"
    :class="{ 't-photos-card--drop': dragging }"
    @dragover="onDragOver"
    @dragleave="onDragLeave"
    @drop="onDrop"
  >
    <input
      ref="picker"
      type="file"
      :accept="PHOTO_ACCEPT"
      multiple
      class="t-photos__input"
      @change="onPicked"
    >
    <input
      ref="camera"
      type="file"
      accept="image/*"
      capture="environment"
      class="t-photos__input"
      @change="onPicked"
    >

    <div v-if="none" class="t-photos__none" :class="{ 't-photos__none--camera': isMobile }">
      <button
        type="button"
        class="t-photos__none-add"
        :disabled="!!uploading || full"
        @click="pick(picker)"
      >
        <span class="t-photos__none-icon"
          ><n-icon :size="18"><ImagesOutline /></n-icon></span
        >
        <span class="t-line">
          <template v-if="uploading">{{ uploading }}</template>
          <template v-else
            ><span class="t-strong">No photos yet</span><span class="t-dim"> · </span
            ><span class="t-brand">Add</span></template
          >
        </span>
      </button>
      <CardAction
        v-if="isMobile"
        label="Take a photo"
        :icon="CameraOutline"
        :disabled="full || !!uploading"
        @click="pick(camera)"
      />
    </div>

    <template v-else>
      <SectionHeader title="Photos" :hint="photos.length ? String(photos.length) : ''" size="sm">
        <template #actions>
          <CardAction
            v-if="isMobile"
            label="Take a photo"
            :icon="CameraOutline"
            :disabled="full || !!uploading"
            @click="pick(camera)"
          />
          <CardAction
            label="Add photos"
            :icon="AddOutline"
            :disabled="full || !!uploading"
            @click="pick(picker)"
          />
        </template>
      </SectionHeader>
      <div class="inator-page-card__body">
        <LoadingState v-if="loader.loading.value && !photos.length" size="compact" />
        <InlineNotice v-else-if="loader.error.value" tone="error">{{
          loader.error.value
        }}</InlineNotice>
        <div
          v-else
          class="t-photos"
          :class="{ 't-photos--single': !others.length, 't-photos--pair': others.length === 1 }"
        >
          <button type="button" class="t-photos__hero" @click="show(cover!)">
            <template v-if="coverSrc">
              <PhotoBackdrop :src="coverSrc" />
              <img :src="coverSrc" :alt="photoLabel(cover!)" draggable="false">
            </template>
          </button>
          <div v-if="shown.length" class="t-photos__strip">
            <PhotoThumb
              v-for="(photo, index) in shown"
              :key="photo.id"
              :photo="photo"
              :label="photoLabel(photo)"
              :more="index === shown.length - 1 && hidden > 0 ? hidden : 0"
              :whole="others.length === 1 || !isMobile"
              @open="show(photo)"
            />
          </div>
        </div>
        <p v-if="uploading" class="t-empty t-photos__uploading">{{ uploading }}</p>
      </div>
    </template>
    <div v-if="problems.length" :class="none ? 't-inset' : 't-photos__problems'">
      <InlineNotice tone="error">
        <span v-for="problem in problems" :key="problem" class="t-photos__problem">{{
          problem
        }}</span>
      </InlineNotice>
    </div>
    <ModalCard
      v-model:show="showLightbox"
      :title="open?.name ?? ''"
      :subtitle="
        open
          ? [
              open.width && open.height ? `${open.width}×${open.height}` : '',
              formatBytes(open.size_bytes),
            ]
              .filter(Boolean)
              .join(' · ')
          : ''
      "
      size="wide"
      :busy="busy"
      :mobile-sheet="false"
    >
      <div v-if="open" class="t-lightbox">
        <img
          v-if="openOriginal || openThumb"
          :src="openOriginal || openThumb"
          :alt="photoLabel(open)"
          class="t-lightbox__image"
          draggable="false"
        >
        <template v-if="photos.length > 1">
          <button
            type="button"
            class="t-lightbox__nav t-lightbox__nav--prev"
            aria-label="Previous photo"
            @click="step(-1)"
          >
            <n-icon :size="20"><ChevronBackOutline /></n-icon>
          </button>
          <button
            type="button"
            class="t-lightbox__nav t-lightbox__nav--next"
            aria-label="Next photo"
            @click="step(1)"
          >
            <n-icon :size="20"><ChevronForwardOutline /></n-icon>
          </button>
        </template>
      </div>
      <InlineNotice v-if="actionError" tone="error">{{ actionError }}</InlineNotice>
      <template #footer>
        <div class="t-lightbox__actions">
          <ToneChip v-if="open?.is_cover" tone="brand" compact>
            <template #leading
              ><n-icon :size="12"><StarOutline /></n-icon></template
            >
            Cover
          </ToneChip>
          <SoftButton v-else size="small" :disabled="busy" @click="makeCover"
            >Make cover</SoftButton
          >
          <SoftButton size="small" variant="quiet" :disabled="busy" @click="download"
            >Download</SoftButton
          >
          <span class="t-lightbox__spacer" />
          <SoftButton size="small" tone="danger" :loading="busy" @click="remove">{{
            confirmDelete ? 'Delete this photo' : 'Delete'
          }}</SoftButton>
        </div>
      </template>
    </ModalCard>
  </PageCard>
</template>

<style scoped>
.t-photos__input {
  display: none;
}
.t-photos {
  display: grid;
  grid-template-columns: minmax(0, 2.6fr) minmax(0, 1fr);
  gap: 10px;
}
.t-photos__hero {
  position: relative;
  display: block;
  aspect-ratio: 4 / 3;
  overflow: hidden;
  padding: 0;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  background: var(--color-surface-inset);
  cursor: zoom-in;
}
.t-photos__hero img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
/* Beside the cover the tiles share exactly its height: the strip is sized as
   if empty, so no photo in it (a tall portrait, say) can grow the row. */
.t-photos__strip {
  display: grid;
  grid-auto-rows: minmax(0, 1fr);
  gap: 10px;
  min-height: 0;
  contain: size;
}
.t-photos__strip > * {
  min-height: 0;
}
/* Two photos: side by side, the same size. */
.t-photos--pair {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.t-photos--pair .t-photos__strip {
  align-self: start;
  contain: none;
}
.t-photos--pair .t-photos__strip > * {
  aspect-ratio: 4 / 3;
}
/* One photo: the photo alone across the card. */
.t-photos--single {
  grid-template-columns: minmax(0, 1fr);
}
.t-photos--single .t-photos__hero {
  aspect-ratio: 16 / 10;
  max-height: 360px;
  width: 100%;
}
.t-photos__uploading {
  margin-top: 10px;
}
/* No photos: one line, the whole of it adds the first. */
.t-photos__none {
  display: flex;
  align-items: center;
  gap: 8px;
}
.t-photos__none--camera {
  padding-right: 12px;
}
.t-photos__none-add {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 12px;
  min-width: 0;
  min-height: 56px;
  padding: 10px var(--inator-page-card-padding, 20px);
  border: 0;
  border-radius: inherit;
  background: none;
  color: var(--color-text);
  font: inherit;
  font-size: 14px;
  text-align: left;
  cursor: pointer;
}
.t-photos__none-add:focus-visible {
  outline: 2px solid color-mix(in srgb, var(--color-brand) 45%, transparent);
  outline-offset: -2px;
}
.t-photos__none-add:disabled {
  cursor: default;
}
.t-photos__none-icon {
  display: grid;
  flex: none;
  place-items: center;
  width: 34px;
  height: 34px;
  border: 1px dashed var(--color-border-strong);
  border-radius: 9px;
  color: var(--color-text-muted);
}
.t-photos__none-add:hover:not(:disabled) .t-photos__none-icon,
.t-photos-card--drop .t-photos__none-icon {
  border-color: var(--color-brand);
  color: var(--color-brand);
}
.t-photos-card--drop {
  outline: 2px dashed var(--color-brand);
  outline-offset: -2px;
}
.t-photos__problems {
  margin-top: 10px;
}
.t-photos__problem {
  display: block;
}
.t-lightbox {
  position: relative;
  display: grid;
  place-items: center;
  min-height: 240px;
  border-radius: 10px;
  background: var(--color-surface-inset);
}
.t-lightbox__image {
  max-width: 100%;
  max-height: min(70vh, 720px);
  border-radius: 10px;
  object-fit: contain;
}
.t-lightbox__nav {
  position: absolute;
  top: 50%;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px solid var(--color-border);
  border-radius: 50%;
  background: color-mix(in srgb, var(--color-surface-0) 72%, transparent);
  color: var(--color-text-strong);
  cursor: pointer;
  transform: translateY(-50%);
}
.t-lightbox__nav--prev {
  left: 10px;
}
.t-lightbox__nav--next {
  right: 10px;
}
.t-lightbox__actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  width: 100%;
}
.t-lightbox__spacer {
  flex: 1;
}
@media (max-width: 767px) {
  .t-photos {
    grid-template-columns: minmax(0, 1fr);
  }
  .t-photos__strip {
    grid-auto-rows: auto;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    contain: none;
  }
  .t-photos__strip > * {
    aspect-ratio: 4 / 3;
  }
  .t-photos--pair {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .t-photos--pair .t-photos__strip {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
