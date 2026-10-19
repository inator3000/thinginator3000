<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NIcon } from 'naive-ui'
import {
  CameraOutline,
  ChevronBackOutline,
  ChevronForwardOutline,
  ImagesOutline,
  StarOutline,
} from '@vicons/ionicons5'
import {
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
import { formatBytes, PHOTO_ACCEPT, useAuthedImage, useOwnedObjectUrl } from '../lib/files'
import PhotoThumb from './PhotoThumb.vue'

const props = defineProps<{ thingId: string; thingName: string }>()
const emit = defineEmits<{ changed: [] }>()

const isMobile = useMediaQuery('(max-width: 767px)')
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
// Beside the cover there are two slots: the next photo and "Add photo" (two
// photos once no more fit); the last one shown says how many more there are.
const shown = computed(() => others.value.slice(0, full.value ? 2 : 1))
const hidden = computed(() => others.value.length - shown.value.length)
const coverSrc = useAuthedImage(computed(() => cover.value?.thumbnail_url))

function pick(input: HTMLInputElement | null) {
  if (!full.value && !uploading.value) input?.click()
}

async function onPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  input.value = ''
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
  <PageCard>
    <SectionHeader title="Photos" :hint="photos.length ? String(photos.length) : ''" size="sm">
      <template #actions>
        <SoftButton
          v-if="isMobile"
          size="tiny"
          variant="quiet"
          :disabled="full || !!uploading"
          aria-label="Take a photo"
          @click="pick(camera)"
        >
          <template #icon
            ><n-icon><CameraOutline /></n-icon></template
          >
        </SoftButton>
        <SoftButton
          size="tiny"
          variant="quiet"
          :disabled="full || !!uploading"
          @click="pick(picker)"
          >Add photo</SoftButton
        >
      </template>
    </SectionHeader>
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

    <div class="inator-page-card__body">
      <LoadingState v-if="loader.loading.value && !photos.length" size="compact" />
      <InlineNotice v-else-if="loader.error.value" tone="error">{{
        loader.error.value
      }}</InlineNotice>

      <button
        v-else-if="!photos.length"
        type="button"
        class="t-photos__empty"
        :disabled="!!uploading"
        @click="pick(picker)"
      >
        <n-icon :size="26"><ImagesOutline /></n-icon>
        <span class="t-strong">{{ uploading || 'Add photos' }}</span>
        <span v-if="!uploading" class="t-muted">The first one becomes the cover</span>
      </button>

      <div v-else class="t-photos">
        <button type="button" class="t-photos__hero" @click="show(cover!)">
          <img v-if="coverSrc" :src="coverSrc" :alt="cover!.name">
          <span class="t-photos__caption">{{ thingName }} · {{ cover!.name }}</span>
        </button>
        <div class="t-photos__strip">
          <PhotoThumb
            v-for="(photo, index) in shown"
            :key="photo.id"
            :photo="photo"
            :more="index === shown.length - 1 && hidden > 0 ? hidden : 0"
            @open="show(photo)"
          />
          <button
            v-if="shown.length < 2 && !full"
            type="button"
            class="t-photos__add"
            :disabled="!!uploading"
            @click="pick(picker)"
          >
            <n-icon :size="20"><CameraOutline /></n-icon>
            <span>{{ uploading || 'Add photo' }}</span>
          </button>
        </div>
      </div>
      <InlineNotice v-if="problems.length" tone="error" class="t-photos__problems">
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
          :alt="open.name"
          class="t-lightbox__image"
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
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.t-photos__caption {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  overflow: hidden;
  padding: 18px 12px 8px;
  background: linear-gradient(
    transparent,
    color-mix(in srgb, var(--color-surface-0) 78%, transparent)
  );
  color: var(--color-text-strong);
  font-size: 12px;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-photos__strip {
  display: grid;
  grid-template-rows: repeat(2, minmax(0, 1fr));
  gap: 10px;
  min-height: 0;
}
.t-photos__add:hover {
  border-color: var(--color-brand);
}
.t-photos__add {
  display: grid;
  place-items: center;
  min-height: 0;
  padding: 0;
  border-radius: 10px;
  cursor: pointer;
  gap: 4px;
  align-content: center;
  border: 1px dashed var(--color-border-strong);
  background: transparent;
  color: var(--color-text-muted);
  font: inherit;
  font-size: 12.5px;
}
.t-photos__empty {
  display: grid;
  justify-items: center;
  gap: 4px;
  width: 100%;
  padding: 26px 16px;
  border: 1px dashed var(--color-border-strong);
  border-radius: 10px;
  background: transparent;
  color: var(--color-text-muted);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.t-photos__empty:hover {
  border-color: var(--color-brand);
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
    grid-template-rows: none;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .t-photos__strip > * {
    aspect-ratio: 4 / 3;
  }
}
</style>
