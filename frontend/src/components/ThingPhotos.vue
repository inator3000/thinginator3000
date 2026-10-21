<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { NIcon } from 'naive-ui'
import {
  AddOutline,
  CameraOutline,
  ChevronBackOutline,
  ChevronForwardOutline,
  DownloadOutline,
  ImagesOutline,
  StarOutline,
  TrashOutline,
} from '@vicons/ionicons5'
import {
  CardAction,
  INATOR_MOBILE_BREAKPOINT,
  InlineNotice,
  LoadingState,
  PageCard,
  PHOTO_ACCEPT,
  PhotoViewer,
  ToneChip,
  useMediaQuery,
  useScopedLoader,
  type PhotoViewerAction,
  type PhotoViewerItem,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../api/client'
import type { Photo } from '../api/contracts'
import { isOutsideFileDrag, trackInPageDrags } from '../lib/drag'
import { images } from '../lib/files'
import { photoLabel, photoViewerItems } from '../lib/photos'
import PhotoThumb from './PhotoThumb.vue'

const props = defineProps<{ thingId: string; thingName: string }>()
const emit = defineEmits<{ changed: [] }>()

const isMobile = useMediaQuery(`(max-width: ${INATOR_MOBILE_BREAKPOINT}px)`)
const photos = ref<Photo[]>([])
const limit = ref(20)
const uploading = ref('')
const problems = ref<string[]>([])
// Why the photos could not be reloaded after a delete, until a reload works.
const reloadError = ref('')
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
    reloadError.value = ''
  },
  errorMessage: (error) => requestFailureMessage(error, 'Photos could not be loaded'),
})

const full = computed(() => photos.value.length >= limit.value)
// No photos: the card is one line that adds the first.
const none = computed(
  () => !photos.value.length && !loader.error.value && !(loader.loading.value && !uploading.value),
)

// The photos are one square that scrolls sideways, a photo per view, the
// cover first (Misaka 18160): swipe on a phone, the arrows at the edges or a
// trackpad with a mouse; a counter says which one this is.
const scroller = ref<HTMLElement | null>(null)
const atStart = ref(true)
const atEnd = ref(true)
const current = ref(0)
const canHover = useMediaQuery('(hover: hover)')

function measure() {
  const el = scroller.value
  if (!el) return
  const end = el.scrollWidth - el.clientWidth
  atStart.value = el.scrollLeft <= 1
  atEnd.value = el.scrollLeft >= end - 1
  current.value = Math.min(
    photos.value.length - 1,
    Math.round(el.scrollLeft / Math.max(el.clientWidth, 1)),
  )
}

function page(direction: 1 | -1) {
  const el = scroller.value
  el?.scrollBy({ left: direction * el.clientWidth, behavior: 'smooth' })
}

const resize = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => measure())
watch(scroller, (el, old) => {
  if (old) resize?.unobserve(old)
  if (el) resize?.observe(el)
  measure()
})
watch(
  () => photos.value.length,
  () => void nextTick(measure),
)
onBeforeUnmount(() => resize?.disconnect())

// Both arrows stay while the row overflows; the one with no more that way is
// hidden. If it had the keyboard focus, the focus moves to the other arrow
// once that one is shown (one scroll can go from start to end), instead of
// falling back to the page.
const overflows = computed(() => !(atStart.value && atEnd.value))
const prevNav = ref<HTMLElement | null>(null)
const nextNav = ref<HTMLElement | null>(null)
function handOver(spent: HTMLElement | null, other: HTMLElement | null) {
  if (!spent?.contains(document.activeElement)) return
  void nextTick(() => {
    // Both arrows are gone if the row stopped overflowing meanwhile.
    const target = other?.isConnected
      ? other.querySelector<HTMLButtonElement>('button:not(:disabled)')
      : null
    ;(target ?? scroller.value?.querySelector('button'))?.focus()
  })
}
watch(atStart, (start) => start && handOver(prevNav.value, nextNav.value), { flush: 'pre' })
watch(atEnd, (end) => end && handOver(nextNav.value, prevNav.value), { flush: 'pre' })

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
  if (!added) return
  emit('changed')
  // The new photos join the end of the row: bring them into view.
  await nextTick()
  scroller.value?.scrollTo({ left: scroller.value.scrollWidth, behavior: 'smooth' })
}

// The kit's full-screen viewer, by photo id: it stays on its photo while the
// order changes (a new cover goes first) and closes when the photo goes.
const openId = ref<string | null>(null)
const openIndex = computed({
  get: () => {
    const place = photos.value.findIndex((photo) => photo.id === openId.value)
    return place < 0 ? null : place
  },
  set: (place: number | null) => {
    openId.value = place === null ? null : (photos.value[place]?.id ?? null)
  },
})
const open = computed(() => (openIndex.value === null ? null : photos.value[openIndex.value]))
const busy = ref(false)
const actionError = ref('')
watch(openId, () => {
  actionError.value = ''
})

const viewerItems = computed(() => photoViewerItems(photos.value, props.thingName))
const viewerActions = computed<PhotoViewerAction[]>(() => [
  {
    key: 'cover',
    label: 'Set as cover',
    icon: StarOutline,
    hidden: !open.value || open.value.is_cover,
  },
  { key: 'download', label: 'Download', icon: DownloadOutline },
  {
    key: 'delete',
    label: 'Delete',
    icon: TrashOutline,
    tone: 'danger',
    confirm: {
      title: 'Delete this photo?',
      text: `It is removed from ${props.thingName} for good.`,
      confirmLabel: 'Delete',
    },
  },
])

function show(photo: Photo) {
  openId.value = photo.id
}

function onAction(key: string, item: PhotoViewerItem) {
  const photo = photos.value.find((candidate) => candidate.id === item.id)
  if (!photo) return
  if (key === 'download') void download(photo)
  else if (busy.value) return
  else if (key === 'cover') void makeCover(photo)
  else if (key === 'delete') void remove(photo)
}

async function makeCover(photo: Photo) {
  busy.value = true
  actionError.value = ''
  try {
    photos.value = (await api.setCover(props.thingId, photo.id)).items
    reloadError.value = ''
    emit('changed')
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The cover could not be changed')
  } finally {
    busy.value = false
  }
}

async function remove(photo: Photo) {
  busy.value = true
  actionError.value = ''
  try {
    await api.deletePhoto(props.thingId, photo.id)
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The photo could not be deleted')
    busy.value = false
    return
  }
  // Gone: the viewer closes with it and the strip drops it at once; the
  // reload brings the new cover. A failed reload is said on the card, where
  // the viewer no longer is.
  photos.value = photos.value.filter((item) => item.id !== photo.id)
  try {
    photos.value = (await api.photos(props.thingId)).items
    reloadError.value = ''
  } catch (error) {
    reloadError.value = requestFailureMessage(error, 'The photos could not be reloaded')
  } finally {
    busy.value = false
  }
  emit('changed')
}

async function download(photo: Photo) {
  actionError.value = ''
  try {
    downloadBlob(await images.blob(photo.original_url), photo.name)
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The photo could not be downloaded')
  }
}
</script>

<template>
  <PageCard
    flush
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

    <div v-else-if="loader.loading.value && !photos.length" class="t-inset">
      <LoadingState size="compact" />
    </div>
    <div v-else-if="loader.error.value" class="t-inset">
      <InlineNotice tone="error">{{ loader.error.value }}</InlineNotice>
    </div>

    <div v-else class="t-strip">
      <div ref="scroller" class="t-strip__scroller" @scroll.passive="measure">
        <PhotoThumb
          v-for="(photo, index) in photos"
          :key="photo.id"
          :photo="photo"
          :label="photoLabel(thingName, index + 1)"
          @open="show(photo)"
        />
      </div>
      <template v-if="canHover && overflows">
        <div
          ref="prevNav"
          class="t-strip__pill t-strip__nav t-strip__nav--prev"
          :class="{ 't-strip__nav--spent': atStart }"
        >
          <CardAction
            label="Previous photo"
            :icon="ChevronBackOutline"
            :disabled="atStart"
            @click="page(-1)"
          />
        </div>
        <div
          ref="nextNav"
          class="t-strip__pill t-strip__nav t-strip__nav--next"
          :class="{ 't-strip__nav--spent': atEnd }"
        >
          <CardAction
            label="Next photo"
            :icon="ChevronForwardOutline"
            :disabled="atEnd"
            @click="page(1)"
          />
        </div>
      </template>
      <span v-if="photos.length > 1" class="t-strip__pill t-strip__count"
        >{{ current + 1 }}
        / {{ photos.length }}</span
      >
      <div class="t-strip__pill t-strip__actions">
        <span v-if="uploading" class="t-strip__status">{{ uploading }}</span>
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
      </div>
    </div>
    <div
      v-if="problems.length || reloadError"
      class="t-inset"
      :class="{ 't-photos__problems': !none }"
    >
      <InlineNotice tone="error">
        <span v-for="problem in problems" :key="problem" class="t-photos__problem">{{
          problem
        }}</span>
        <span v-if="reloadError" class="t-photos__problem">{{ reloadError }}</span>
      </InlineNotice>
    </div>
    <PhotoViewer
      v-model:index="openIndex"
      :items="viewerItems"
      :images="images"
      :actions="viewerActions"
      :busy="busy"
      :action-error="actionError"
      originals="open"
      :label="`Photos of ${thingName}`"
      @action="onAction"
    >
      <template #info="{ item }">
        <ToneChip
          v-if="photos.find((photo) => photo.id === item.id)?.is_cover"
          tone="brand"
          compact
        >
          <template #leading
            ><n-icon :size="12"><StarOutline /></n-icon></template
          >
          Cover
        </ToneChip>
      </template>
    </PhotoViewer>
  </PageCard>
</template>

<style scoped>
.t-photos__input {
  display: none;
}
/* One square, a photo per view: the card's full width (the right column on
   a desktop, the page on a phone), never taller than 480 px between the two. */
.t-strip {
  position: relative;
}
.t-strip__scroller {
  display: flex;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scroll-snap-type: x mandatory;
  scrollbar-width: none;
}
.t-strip__scroller::-webkit-scrollbar {
  display: none;
}
.t-strip__scroller > * {
  flex: none;
  width: 100%;
  max-height: 480px;
  aspect-ratio: 1;
  border: 0;
  border-radius: 0;
  scroll-snap-align: start;
  scroll-snap-stop: always;
}
/* A small translucent pill over the photos for each control. */
.t-strip__pill {
  position: absolute;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 2px;
  padding: 2px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: color-mix(in srgb, var(--color-surface-0) 78%, transparent);
  backdrop-filter: blur(6px);
  color: var(--color-text-strong);
}
.t-strip__actions {
  right: 10px;
  bottom: 10px;
}
.t-strip__status {
  padding: 0 6px 0 8px;
  font-size: 12px;
  white-space: nowrap;
}
/* The arrows show while the pointer is on the row. */
.t-strip__nav {
  top: 50%;
  opacity: 0;
  transform: translateY(-50%);
  transition: opacity 0.15s;
}
.t-strip:hover .t-strip__nav,
.t-strip__nav:focus-within {
  opacity: 1;
}
.t-strip__nav--prev {
  left: 10px;
}
.t-strip .t-strip__nav--spent {
  visibility: hidden;
}
.t-strip__nav--next {
  right: 10px;
}
/* Level with the middle of the taller actions pill. */
.t-strip__count {
  bottom: 15px;
  left: 10px;
  padding: 2px 9px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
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
  padding-top: 0;
}
.t-photos__problem {
  display: block;
}
</style>
