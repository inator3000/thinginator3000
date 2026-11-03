<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'
import { NIcon } from 'naive-ui'
import {
  AddOutline,
  CameraOutline,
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
  SectionHeader,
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
import { useEditMode } from '../lib/editMode'
import { images } from '../lib/files'
import { photoViewerItems } from '../lib/photos'
import { uploadEach } from '../lib/uploads'
import FileDropHint from './FileDropHint.vue'
import PhotoStrip from './PhotoStrip.vue'

const props = defineProps<{
  thingId: string
  thingName: string
  /** Files are dragged over the page; `hover`: over this card. */
  drop?: 'page' | 'hover' | null
}>()
const emit = defineEmits<{ changed: [] }>()

// In view mode the card shows photos and nothing else: no add, no card without any.
const edit = useEditMode()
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

const strip = useTemplateRef<InstanceType<typeof PhotoStrip>>('strip')

function pick(input: HTMLInputElement | null) {
  if (!full.value && !uploading.value) input?.click()
}

function onPicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = [...(input.files ?? [])]
  input.value = ''
  add(files)
}

// Files from the picker, the page's drop or a paste: one batch after another.
let queue = Promise.resolve()
function add(files: File[]) {
  queue = queue.then(() => upload(files))
}

async function upload(files: File[]) {
  problems.value = []
  const { added, problems: failed } = await uploadEach(
    files,
    limit.value - photos.value.length,
    'photo',
    async (file) => {
      photos.value = [...photos.value, await api.uploadPhoto(props.thingId, file)]
    },
    (text) => (uploading.value = text),
  )
  problems.value = failed
  if (!added.length) return
  emit('changed')
  // The new photos join the end of the row: bring them into view.
  await nextTick()
  strip.value?.showEnd()
}

defineExpose({ addFiles: add })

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
  <!-- Kept mounted while hidden: a photo dropped on the page still lands here. -->
  <PageCard v-show="edit || !none" flush class="t-photos-card t-drop-zone" data-drop="photos">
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
      <!-- A card like the others: its title and its actions in the header,
           the photos framed in the body. -->
      <!-- No count in the header: the counter over the photo says "2 / 5". -->
      <SectionHeader title="Photos" :flush="false" size="sm">
        <template v-if="edit" #actions>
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
      <div class="t-inset">
        <LoadingState v-if="loader.loading.value && !photos.length" size="compact" />
        <InlineNotice v-else-if="loader.error.value" tone="error">{{
          loader.error.value
        }}</InlineNotice>
        <PhotoStrip
          v-else
          ref="strip"
          :photos="photos"
          :thing-name="thingName"
          :uploading="uploading"
          @open="show"
        />
      </div>
    </template>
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
    <FileDropHint
      v-if="drop"
      :label="full ? 'No room for more photos' : 'Drop to add photos'"
      :hover="drop === 'hover'"
      :full="full"
    />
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
.t-photos__none-add:hover:not(:disabled) .t-photos__none-icon {
  border-color: var(--color-brand);
  color: var(--color-brand);
}
.t-photos__problems {
  padding-top: 0;
}
.t-photos__problem {
  display: block;
}
</style>
