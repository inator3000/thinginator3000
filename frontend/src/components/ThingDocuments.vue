<script setup lang="ts">
import { computed, ref } from 'vue'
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
  Loading,
  Row,
  RowTile,
  ToneChip,
  useConfirmAction,
  useScopedLoader,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../api/client'
import type { ThingDocument } from '../api/contracts'
import { useEditMode } from '../lib/editMode'
import { useSideCard } from '../lib/sideColumn'
import { documentIcon, sizeText } from '../lib/files'
import { DOCUMENT_KIND_LABELS, formatDate } from '../lib/things'
import { uploadEach } from '../lib/uploads'
import DocumentModal from './DocumentModal.vue'
import FileDropHint from './FileDropHint.vue'

const props = defineProps<{
  thingId: string
  /** Files are dragged over the page; `hover`: over this card. */
  drop?: 'page' | 'hover' | null
}>()
const emit = defineEmits<{ changed: [] }>()

// In view mode the card lists documents and nothing else: no add, no card without any.
const edit = useEditMode()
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

const menu: ActionMenuOption[] = [
  { key: 'download', label: 'Download' },
  { key: 'edit', label: 'Rename or change kind' },
  { key: 'delete', label: 'Delete', tone: 'danger' },
]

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
  if (action === 'download') void download(document)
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
        <CardAction label="Add a document" :disabled="full" @click="add"><icons.add /></CardAction>
      </template>
    </CardHeader>
    <CardContent v-if="loader.loading.value && !documents.length">
      <Loading compact />
    </CardContent>
    <CardContent v-else-if="loader.error.value">
      <InlineNotice tone="error">{{ loader.error.value }}</InlineNotice>
    </CardContent>
    <CardEmpty v-else-if="!documents.length" @click="add">
      Add a manual, receipt or warranty card
    </CardEmpty>
    <CardRows v-else>
      <!-- data-row-id: the kit finds the row by it, so after a delete focus
           goes to the ⋮ of the row now in its place. -->
      <Row
        v-for="document in documents"
        :key="document.id"
        :data-row-id="document.id"
        class="t-docs__row"
        @activate="download(document)"
      >
        <template #leading>
          <RowTile :class="`t-docs__icon--${documentIcon(document.content_type)}`">
            <component :is="kindIcons[documentIcon(document.content_type)]" />
          </RowTile>
        </template>
        <span class="t-line t-strong">{{ document.name }}</span>
        <span class="t-meta">
          <ToneChip v-if="document.kind" compact>{{
            DOCUMENT_KIND_LABELS[document.kind]
          }}</ToneChip>
          <span class="t-line"
            >{{ sizeText(document.size_bytes) }}
            ·
            {{ formatDate(document.created_at.slice(0, 10)) }}</span
          >
        </span>
        <!-- #actions, not #trailing: #trailing is inside the row's download
             button, so a menu there would download on every click. -->
        <template #actions>
          <ActionMenu
            :options="menu"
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
