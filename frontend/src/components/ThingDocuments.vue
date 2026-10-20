<script setup lang="ts">
import { ref } from 'vue'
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
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../api/client'
import type { ThingDocument } from '../api/contracts'
import { documentIcon, formatBytes } from '../lib/files'
import { DOCUMENT_KIND_LABELS, formatDate } from '../lib/things'
import CardAction from './CardAction.vue'
import DocumentModal from './DocumentModal.vue'

const props = defineProps<{ thingId: string }>()
const emit = defineEmits<{ changed: [] }>()

const documents = ref<ThingDocument[]>([])
const limit = ref(50)
const documentOpen = ref(false)
const editingDocument = ref<ThingDocument | null>(null)
const actionError = ref('')
const confirming = ref<string | null>(null)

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
  <PageCard flush>
    <SectionHeader
      title="Documents"
      :hint="documents.length ? String(documents.length) : ''"
      :flush="false"
      size="sm"
    >
      <template #actions>
        <CardAction
          label="Add a document"
          :icon="AddOutline"
          :disabled="documents.length >= limit"
          @click="add"
        />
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
          >{{ formatBytes(document.size_bytes) }}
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
    <div v-if="actionError" class="t-inset">
      <InlineNotice tone="error">{{ actionError }}</InlineNotice>
    </div>
    <DocumentModal
      v-model:show="documentOpen"
      :thing-id="thingId"
      :document="editingDocument"
      @saved="saved"
    />
  </PageCard>
</template>

<style scoped>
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
