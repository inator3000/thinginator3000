<script setup lang="ts">
import { computed, ref } from 'vue'
import { NIcon } from 'naive-ui'
import { AddOutline, DocumentTextOutline, ImageOutline, ReaderOutline } from '@vicons/ionicons5'
import {
  ActionMenu,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  PageCard,
  SectionHeader,
  ToneChip,
  useScopedLoader,
  CardAction,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../api/client'
import type { ThingDocument } from '../api/contracts'
import { useEditMode } from '../lib/editMode'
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
const confirming = ref<string | null>(null)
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

const icons = { pdf: DocumentTextOutline, image: ImageOutline, text: ReaderOutline }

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

function menu(document: ThingDocument) {
  return [
    { key: 'download', label: 'Download' },
    { key: 'edit', label: 'Rename or change kind' },
    {
      key: 'delete',
      label: confirming.value === document.id ? 'Delete — sure?' : 'Delete',
    },
  ]
}

async function onMenu(document: ThingDocument, key: string | number) {
  const action = String(key)
  if (action === 'download') void download(document)
  else if (action === 'edit') {
    editingDocument.value = document
    documentOpen.value = true
  } else if (action === 'delete') {
    if (confirming.value !== document.id) {
      confirming.value = document.id
      return
    }
    confirming.value = null
    actionError.value = ''
    try {
      await api.deleteDocument(props.thingId, document.id)
      await saved()
    } catch (error) {
      actionError.value = requestFailureMessage(error, 'The document could not be deleted')
    }
  }
}
</script>

<template>
  <!-- Kept mounted while hidden: a file dropped on the page still lands here. -->
  <PageCard
    v-show="edit || documents.length || loader.loading.value || loader.error.value"
    flush
    class="t-drop-zone"
    data-drop="documents"
  >
    <SectionHeader
      title="Documents"
      :hint="documents.length ? String(documents.length) : ''"
      :flush="false"
      size="sm"
    >
      <template v-if="edit" #actions>
        <CardAction label="Add a document" :icon="AddOutline" :disabled="full" @click="add" />
      </template>
    </SectionHeader>
    <LoadingState v-if="loader.loading.value && !documents.length" size="compact" />
    <div v-else-if="loader.error.value" class="t-inset">
      <InlineNotice tone="error">{{ loader.error.value }}</InlineNotice>
    </div>
    <div v-else-if="!documents.length" class="t-inset">
      <button type="button" class="t-empty-action" @click="add">
        <n-icon :size="15" class="t-brand"><AddOutline /></n-icon>
        <span>Add a manual, receipt or warranty card</span>
      </button>
    </div>
    <InteractiveRow
      v-for="(document, index) in documents"
      :key="document.id"
      :last="index === documents.length - 1"
      class="t-docs__row"
      actions-on-mobile
      @activate="download(document)"
    >
      <template #leading>
        <span class="t-docs__icon" :class="`t-docs__icon--${documentIcon(document.content_type)}`">
          <n-icon :size="17"><component :is="icons[documentIcon(document.content_type)]" /></n-icon>
        </span>
      </template>
      <span class="t-line t-strong">{{ document.name }}</span>
      <span class="t-meta">
        <ToneChip v-if="document.kind" compact>{{ DOCUMENT_KIND_LABELS[document.kind] }}</ToneChip>
        <span class="t-line"
          >{{ sizeText(document.size_bytes) }}
          ·
          {{ formatDate(document.created_at.slice(0, 10)) }}</span
        >
      </span>
      <!-- #actions, not #trailing: the kit renders #trailing inside the row's
           download button, so a menu there would download on every click. -->
      <template #actions>
        <ActionMenu
          :options="menu(document)"
          :aria-label="`${document.name} actions`"
          @select="(key: string | number) => onMenu(document, key)"
        />
      </template>
    </InteractiveRow>
    <div v-if="uploading" class="t-inset t-muted">{{ uploading }}</div>
    <div v-if="actionError || problems.length" class="t-inset">
      <InlineNotice tone="error">
        <span v-if="actionError" class="t-docs__problem">{{ actionError }}</span>
        <span v-for="problem in problems" :key="problem" class="t-docs__problem">{{
          problem
        }}</span>
      </InlineNotice>
    </div>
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
  </PageCard>
</template>

<style scoped>
.t-docs__problem {
  display: block;
}
.t-docs__icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px solid var(--color-border);
  border-radius: 9px;
  background: var(--color-surface-2);
  color: var(--color-text-muted);
}
.t-docs__icon--pdf {
  color: var(--color-danger, var(--color-error, #ff8fa1));
}
.t-docs__icon--image {
  color: var(--thing-info);
}
</style>
