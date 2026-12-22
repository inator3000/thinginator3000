<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  ActionMenu,
  type ActionMenuOption,
  Card,
  CardAction,
  CardContent,
  CardEmpty,
  CardHeader,
  CardRows,
  icons,
  InlineNotice,
  LoadFailure,
  Loading,
  PhotoViewer,
  type PhotoViewerAction,
  type PhotoViewerItem,
  Row,
  RowTile,
  ToneChip,
  useConfirmAction,
  useScopedLoader,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { downloadBlob } from '@inator3000/ui-kit/runtime'
import { api } from '../api/client'
import type { ThingDocument } from '../api/contracts'
import { useCanEdit, useEditMode } from '../lib/editMode'
import { useSideCard } from '../lib/sideColumn'
import { documentImages, viewerShows } from '../lib/documentImages'
import { DEMO_UPLOADS_OFF, isDemo } from '../lib/demo'
import { documentIcon, sizeText } from '../lib/files'
import { DOCUMENT_KIND_LABELS, formatDate } from '../lib/things'
import { uploadEach } from '../lib/uploads'
import DocumentModal from './DocumentModal.vue'
import DocumentPreviewModal from './DocumentPreviewModal.vue'
import FileDropHint from './FileDropHint.vue'

const props = defineProps<{
  thingId: string
  /** Files are dragged over the page; `hover`: over this card. */
  drop?: 'page' | 'hover' | null
}>()
const emit = defineEmits<{ changed: [] }>()

// In view mode the card lists documents and nothing else: no add, no card without any.
const edit = useEditMode()
// A viewer opens and downloads; renaming and deleting are an editor's.
const canEdit = useCanEdit()
const documents = ref<ThingDocument[]>([])
const limit = ref(50)
const documentOpen = ref(false)
const editingDocument = ref<ThingDocument | null>(null)
const actionError = ref('')
const confirmAction = useConfirmAction()
const full = computed(() => documents.value.length >= limit.value)
const uploading = ref('')
const problems = ref<string[]>([])

const loader = useScopedLoader({
  scope: () => props.thingId || null,
  load: (id: string, { signal }) => api.documents(id, { signal }),
  apply: (loaded) => {
    documents.value = loaded.items
    limit.value = loaded.limit
  },
  reset: () => {
    documents.value = []
    actionError.value = ''
    problems.value = []
  },
  errorMessage: (error) => requestFailureMessage(error, 'Documents could not be loaded'),
})

const kindIcons = { pdf: icons.document, image: icons.photo, text: icons.note }

function add() {
  // A public demo takes no uploads (the server refuses them too).
  if (isDemo.value) return
  editingDocument.value = null
  documentOpen.value = true
}

async function saved() {
  await loader.load()
  emit('changed')
}

// Files dropped on the page: added as they are, named by the file, one batch
// after another. Answers with the files that went in.
let queue: Promise<unknown> = Promise.resolve()
function addFiles(files: File[]): Promise<File[]> {
  const batch = queue.then(() => upload(files))
  queue = batch
  return batch
}

async function upload(files: File[]): Promise<File[]> {
  problems.value = []
  const { added, problems: failed } = await uploadEach(
    files,
    limit.value - documents.value.length,
    'document',
    (file) => api.uploadDocument(props.thingId, file, {}),
    (text) => (uploading.value = text),
  )
  problems.value = failed
  if (added.length) await saved()
  return added
}

defineExpose({ addFiles })

async function download(document: ThingDocument) {
  actionError.value = ''
  try {
    downloadBlob(await api.fileBlob(document.download_url), document.name)
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The document could not be downloaded')
  }
}

// A tap on a document shows it: a picture in the image viewer the photos use
// (paging through the document pictures), a text file as its text in a
// dialog over the page, a PDF in the browser's own viewer in a tab of its own
// (it pages and zooms there, and a phone hands it to its PDF app). Anything
// else downloads.
const previewing = ref(false)
const previewed = ref<ThingDocument | null>(null)
const opensInTab = (document: ThingDocument) => document.content_type === 'application/pdf'
const isPicture = (document: ThingDocument) => viewerShows(document.content_type)
const previews = (document: ThingDocument) =>
  isPicture(document) || document.content_type === 'text/plain'

// The viewer's pictures, by document id: it stays on its picture while the
// list reloads, and closes when that picture goes. They load only as
// documentImages lets them: an allowlisted raster type, an SVG drawn to a PNG.
const pictures = computed(() => documents.value.filter(isPicture))
const viewerItems = computed<PhotoViewerItem[]>(() =>
  pictures.value.map((document) => ({
    id: document.id,
    previewUrl: document.download_url,
    title: document.name,
    alt: document.name,
    meta: [
      ...(document.kind ? [DOCUMENT_KIND_LABELS[document.kind]] : []),
      `${sizeText(document.size_bytes)} · ${formatDate(document.created_at)}`,
    ],
  })),
)
const pictureImages = documentImages(
  (url) => api.fileBlob(url),
  (url) => documents.value.find((document) => document.download_url === url)?.content_type,
)
watch(
  () => props.thingId,
  () => pictureImages.clear(),
)
onBeforeUnmount(() => pictureImages.clear())
const viewedId = ref<string | null>(null)
const viewedIndex = computed({
  get: () => {
    const place = pictures.value.findIndex((document) => document.id === viewedId.value)
    return place < 0 ? null : place
  },
  set: (place: number | null) => {
    viewedId.value = place === null ? null : (pictures.value[place]?.id ?? null)
  },
})
const viewerError = ref('')
watch(viewedId, () => {
  viewerError.value = ''
})
const viewerActions: PhotoViewerAction[] = [
  { key: 'download', label: 'Download', icon: icons.download },
]
async function onViewerAction(key: string, item: PhotoViewerItem) {
  const document = pictures.value.find((candidate) => candidate.id === item.id)
  if (key !== 'download' || !document) return
  viewerError.value = ''
  try {
    downloadBlob(await api.fileBlob(document.download_url), document.name)
  } catch (error) {
    viewerError.value = requestFailureMessage(error, 'The document could not be downloaded')
  }
}

async function show(document: ThingDocument) {
  actionError.value = ''
  if (isPicture(document)) viewedId.value = document.id
  else if (previews(document)) {
    previewed.value = document
    previewing.value = true
  } else if (opensInTab(document)) await openInTab(document)
  else await download(document)
}

async function openInTab(document: ThingDocument) {
  // Opened in the click itself, so no pop-up blocker stops it; the file
  // goes into it once it is here.
  const tab = window.open('', '_blank')
  try {
    const file = await api.fileBlob(document.download_url)
    if (!tab) {
      downloadBlob(file, document.name)
      return
    }
    const url = URL.createObjectURL(new Blob([file], { type: 'application/pdf' }))
    tab.location.href = url
    // The tab has read it by then; a reload there is a download away.
    setTimeout(() => URL.revokeObjectURL(url), 60_000)
  } catch (error) {
    tab?.close()
    actionError.value = requestFailureMessage(error, 'The document could not be opened')
  }
}

function menu(document: ThingDocument): ActionMenuOption[] {
  return [
    ...(previews(document) ? [{ key: 'show', label: 'Preview' }] : []),
    ...(opensInTab(document) ? [{ key: 'show', label: 'Open' }] : []),
    { key: 'download', label: 'Download' },
    ...(canEdit
      ? [
          { key: 'edit', label: 'Rename or change kind' },
          { key: 'delete', label: 'Delete', tone: 'danger' as const },
        ]
      : []),
  ]
}

async function remove(document: ThingDocument) {
  const yes = await confirmAction({
    title: `Delete “${document.name}”?`,
    content: 'The file goes for everyone in this workspace.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  actionError.value = ''
  try {
    await api.deleteDocument(props.thingId, document.id)
    await saved()
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The document could not be deleted')
  }
}

function onMenu(document: ThingDocument, key: string | number) {
  const action = String(key)
  if (action === 'show') void show(document)
  else if (action === 'download') void download(document)
  else if (action === 'edit') {
    editingDocument.value = document
    documentOpen.value = true
  } else if (action === 'delete') void remove(document)
}

// Without documents the card hides in view mode, unless it has something to say.
const answered = computed(
  () =>
    edit.value ||
    !!documents.value.length ||
    !!loader.error.value ||
    !!uploading.value ||
    !!problems.value.length ||
    !!actionError.value,
)
// The page's side column waits for the first load: a spinner alone opens none.
useSideCard(() => answered.value)
</script>

<template>
  <!-- Kept mounted while hidden: a file dropped on the page still lands here. -->
  <Card v-show="answered || loader.loading.value" class="t-drop-zone" data-drop="documents">
    <CardHeader title="Documents" :hint="documents.length ? String(documents.length) : ''">
      <template v-if="edit" #actions>
        <CardAction
          :label="isDemo ? `Add a document — ${DEMO_UPLOADS_OFF}` : 'Add a document'"
          :disabled="full || isDemo"
          @click="add"
          ><icons.add /></CardAction
        >
      </template>
    </CardHeader>
    <CardContent v-if="loader.loading.value && !documents.length">
      <Loading compact />
    </CardContent>
    <CardContent v-else-if="loader.error.value">
      <LoadFailure :message="loader.error.value" @retry="loader.load" />
    </CardContent>
    <CardEmpty v-else-if="!documents.length" :disabled="isDemo" @click="add">
      {{ isDemo ? `No documents · ${DEMO_UPLOADS_OFF}` : 'Add a manual, receipt or warranty card' }}
    </CardEmpty>
    <CardRows v-else>
      <Row
        v-for="document in documents"
        :key="document.id"
        class="t-docs__row"
        @activate="show(document)"
      >
        <template #leading>
          <RowTile :class="`t-docs__icon--${documentIcon(document.content_type)}`">
            <component :is="kindIcons[documentIcon(document.content_type)]" />
          </RowTile>
        </template>
        <span class="t-strong t-whole">{{ document.name }}</span>
        <span class="t-meta">
          <ToneChip v-if="document.kind" compact>{{
            DOCUMENT_KIND_LABELS[document.kind]
          }}</ToneChip>
          <span class="t-line"
            >{{ sizeText(document.size_bytes) }}
            ·
            {{ formatDate(document.created_at) }}</span
          >
        </span>
        <!-- #actions, not #trailing: #trailing is inside the row's download
             button, so a menu there would download on every click. -->
        <template #actions>
          <ActionMenu
            variant="quiet"
            :options="menu(document)"
            :aria-label="`${document.name} actions`"
            @select="(key: string | number) => onMenu(document, key)"
          />
        </template>
      </Row>
    </CardRows>
    <CardContent v-if="uploading" class="t-muted">{{ uploading }}</CardContent>
    <CardContent v-if="actionError || problems.length">
      <InlineNotice tone="error">
        <span v-if="actionError" class="t-docs__problem">{{ actionError }}</span>
        <span v-for="problem in problems" :key="problem" class="t-docs__problem">{{
          problem
        }}</span>
      </InlineNotice>
    </CardContent>
    <FileDropHint
      v-if="drop"
      :label="full ? 'No room for more documents' : 'Drop to add documents'"
      :hover="drop === 'hover'"
      :full="full"
    />
    <DocumentModal
      v-model:show="documentOpen"
      :thing-id="thingId"
      :document="editingDocument"
      @saved="saved"
    />
    <DocumentPreviewModal v-model:show="previewing" :document="previewed" />
    <PhotoViewer
      v-model:index="viewedIndex"
      :items="viewerItems"
      :images="pictureImages"
      :actions="viewerActions"
      :action-error="viewerError"
      label="Pictures in Documents"
      @action="onViewerAction"
    />
  </Card>
</template>

<style scoped>
.t-docs__problem {
  display: block;
}
.t-docs__icon--pdf {
  color: var(--color-danger, var(--color-error, #ff8fa1));
}
.t-docs__icon--image {
  color: var(--thing-info);
}
</style>
