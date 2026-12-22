<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'
import {
  Card,
  CardAction,
  CardContent,
  CardEmpty,
  CardHeader,
  Icon,
  icons,
  IK_MOBILE_BREAKPOINT,
  InlineNotice,
  LoadFailure,
  Loading,
  PHOTO_ACCEPT,
  PhotoViewer,
  type PhotoViewerAction,
  type PhotoViewerItem,
  ToneChip,
  useMediaQuery,
  useScopedLoader,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { downloadBlob } from '@inator3000/ui-kit/runtime'
import { api } from '../api/client'
import type { Photo } from '../api/contracts'
import { useCanEdit, useEditMode } from '../lib/editMode'
import { useSideCard } from '../lib/sideColumn'
import { images } from '../lib/files'
import { DEMO_UPLOADS_OFF, isDemo } from '../lib/demo'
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
// A viewer looks and downloads: no cover to set, nothing to delete.
const canEdit = useCanEdit()
const isMobile = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)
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
// Hidden in view mode without photos; shown while one is on its way or has
// failed, which can happen in view mode (a paste), so the upload and its
// error are never silent.
const shown = computed(
  () =>
    edit.value ||
    !none.value ||
    !!uploading.value ||
    !!problems.value.length ||
    !!reloadError.value,
)
// For the page's side column, a first load that has found nothing yet is no photo.
useSideCard(
  () => shown.value && !(loader.loading.value && !photos.value.length && !uploading.value),
  'photo',
)

const strip = useTemplateRef<InstanceType<typeof PhotoStrip>>('strip')

function pick(input: HTMLInputElement | null) {
  // A public demo takes no uploads (the server refuses them too).
  if (!full.value && !uploading.value && !isDemo.value) input?.click()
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

// The Edit form took photos off or added some: the card shows what is there now.
async function reload() {
  await loader.load()
}

defineExpose({ addFiles: add, reload })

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
    icon: icons.favourite,
    hidden: !canEdit || !open.value || open.value.is_cover,
  },
  { key: 'download', label: 'Download', icon: icons.download },
  {
    key: 'delete',
    label: 'Delete',
    icon: icons.delete,
    tone: 'danger',
    hidden: !canEdit,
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
  <Card v-show="shown" class="t-photos-card t-drop-zone" data-drop="photos">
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

    <!-- A card like the others: its title and its actions in the header, the
         photos framed in the content. No count in the header: the counter
         over the photo says "2 / 5". With no photo yet, the one row that adds
         the first (and the camera in the header on a phone). -->
    <CardHeader title="Photos">
      <template v-if="edit" #actions>
        <CardAction
          v-if="isMobile"
          :label="isDemo ? `Take a photo — ${DEMO_UPLOADS_OFF}` : 'Take a photo'"
          :disabled="full || !!uploading || isDemo"
          @click="pick(camera)"
        >
          <icons.camera />
        </CardAction>
        <CardAction
          :label="isDemo ? `Add photos — ${DEMO_UPLOADS_OFF}` : 'Add photos'"
          :disabled="full || !!uploading || isDemo"
          @click="pick(picker)"
        >
          <icons.add />
        </CardAction>
      </template>
    </CardHeader>
    <CardEmpty v-if="none" :disabled="!!uploading || full || isDemo" @click="pick(picker)">
      {{ uploading || (isDemo ? `No photos · ${DEMO_UPLOADS_OFF}` : 'No photos yet · add one') }}
    </CardEmpty>
    <CardContent v-else>
      <Loading v-if="loader.loading.value && !photos.length" compact />
      <LoadFailure
        v-else-if="loader.error.value"
        :message="loader.error.value"
        @retry="loader.load"
      />
      <PhotoStrip
        v-else
        ref="strip"
        :photos="photos"
        :thing-name="thingName"
        :uploading="uploading"
        @open="show"
      />
    </CardContent>
    <CardContent v-if="problems.length || reloadError">
      <InlineNotice tone="error">
        <span v-for="problem in problems" :key="problem" class="t-photos__problem">{{
          problem
        }}</span>
        <span v-if="reloadError" class="t-photos__problem">{{ reloadError }}</span>
      </InlineNotice>
    </CardContent>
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
          <template #leading><Icon name="favourite" :size="12" /></template>
          Cover
        </ToneChip>
      </template>
    </PhotoViewer>
  </Card>
</template>

<style scoped>
.t-photos__input {
  display: none;
}
.t-photos__problem {
  display: block;
}
</style>
