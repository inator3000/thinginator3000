<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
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

const full = computed(() => photos.value.length >= limit.value)
// No photos: the card is one line that adds the first.
const none = computed(
  () => !photos.value.length && !loader.error.value && !(loader.loading.value && !uploading.value),
)

// The photos are one row of squares, the cover first, that scrolls sideways
// (Misaka 18149): a phone shows one at a time and swipes, a desktop shows
// about two and a half so the cut one says there are more. With a mouse the
// arrows at the edges page through it.
const scroller = ref<HTMLElement | null>(null)
const atStart = ref(true)
const atEnd = ref(true)
const current = ref(0)
const canHover = useMediaQuery('(hover: hover)')

/** One tile and the gap after it: how far the row moves per photo. */
function tileStep(el: HTMLElement) {
  const tile = el.firstElementChild as HTMLElement | null
  if (!tile) return el.clientWidth
  return tile.offsetWidth + (Number.parseFloat(getComputedStyle(el).columnGap) || 0)
}

function measure() {
  const el = scroller.value
  if (!el) return
  const end = el.scrollWidth - el.clientWidth
  atStart.value = el.scrollLeft <= 1
  atEnd.value = el.scrollLeft >= end - 1
  current.value = Math.min(photos.value.length - 1, Math.round(el.scrollLeft / tileStep(el)))
}

function page(direction: 1 | -1) {
  const el = scroller.value
  if (!el) return
  // Every whole tile in view moves out, so the cut one becomes the first.
  const step = tileStep(el)
  const whole = Math.max(1, Math.floor((el.clientWidth + 1) / step))
  el.scrollBy({ left: direction * whole * step, behavior: 'smooth' })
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
          v-for="photo in photos"
          :key="photo.id"
          :photo="photo"
          :label="photoLabel(photo)"
          @open="show(photo)"
        />
      </div>
      <template v-if="canHover && !isMobile && overflows">
        <div
          ref="prevNav"
          class="t-strip__pill t-strip__nav t-strip__nav--prev"
          :class="{ 't-strip__nav--spent': atStart }"
        >
          <CardAction
            label="Previous photos"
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
            label="Next photos"
            :icon="ChevronForwardOutline"
            :disabled="atEnd"
            @click="page(1)"
          />
        </div>
      </template>
      <span v-if="isMobile && photos.length > 1" class="t-strip__pill t-strip__count"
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
    <div v-if="problems.length" class="t-inset" :class="{ 't-photos__problems': !none }">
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
/* The row of squares. Desktop: fixed 220 px squares, so at 1280 two and a
   half show and the cut one says the row goes on. It is only as wide as its
   photos, so one or two photos keep the buttons on the last of them. */
.t-strip {
  position: relative;
  width: fit-content;
  max-width: 100%;
}
.t-strip__scroller {
  display: flex;
  gap: 10px;
  padding: 10px;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scroll-snap-type: x proximity;
  scroll-padding-inline: 10px;
  scrollbar-width: none;
}
.t-strip__scroller::-webkit-scrollbar {
  display: none;
}
.t-strip__scroller > * {
  flex: none;
  width: 220px;
  aspect-ratio: 1;
  scroll-snap-align: start;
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
  right: 18px;
  bottom: 18px;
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
  left: 18px;
}
.t-strip .t-strip__nav--spent {
  visibility: hidden;
}
.t-strip__nav--next {
  right: 18px;
}
.t-strip__count {
  bottom: 12px;
  left: 12px;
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
/* A phone: each photo is the card's full width, square, one per swipe. */
@media (max-width: 767px) {
  .t-strip {
    width: auto;
  }
  .t-strip__scroller {
    gap: 0;
    padding: 0;
    scroll-snap-type: x mandatory;
    scroll-padding-inline: 0;
  }
  .t-strip__scroller > * {
    width: 100%;
    border: 0;
    border-radius: 0;
    scroll-snap-stop: always;
  }
  .t-strip__actions {
    right: 10px;
    bottom: 10px;
  }
}
</style>
