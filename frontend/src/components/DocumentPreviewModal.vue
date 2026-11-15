<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { Button, InlineNotice, Loading, Modal, ModalFooter } from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../api/client'
import type { ThingDocument } from '../api/contracts'
import { documentIcon } from '../lib/files'

// A document looked at without leaving the page: a picture as it is, a text
// file as its text. Download is at hand for either.
const props = defineProps<{ document: ThingDocument | null }>()
const show = defineModel<boolean>('show', { required: true })

/** More text than this is cut, with a word that it was: Download has the rest. */
const TEXT_SHOWN = 200_000

const blob = ref<Blob | null>(null)
const imageUrl = ref('')
const text = ref('')
const cut = ref(false)
const loading = ref(false)
const failure = ref('')
let ask = 0

function clear() {
  if (imageUrl.value) URL.revokeObjectURL(imageUrl.value)
  imageUrl.value = ''
  blob.value = null
  text.value = ''
  cut.value = false
  failure.value = ''
}

watch(
  [show, () => props.document],
  async ([open, document]) => {
    const mine = ++ask
    clear()
    if (!open || !document) return
    loading.value = true
    try {
      const loaded = await api.fileBlob(document.download_url)
      if (mine !== ask) return
      blob.value = loaded
      if (documentIcon(document.content_type) === 'image')
        imageUrl.value = URL.createObjectURL(loaded)
      else {
        const whole = await loaded.text()
        if (mine !== ask) return
        cut.value = whole.length > TEXT_SHOWN
        text.value = cut.value ? whole.slice(0, TEXT_SHOWN) : whole
      }
    } catch (error) {
      if (mine === ask)
        failure.value = requestFailureMessage(error, 'The document could not be opened')
    } finally {
      if (mine === ask) loading.value = false
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  ask += 1
  clear()
})

function download() {
  if (blob.value && props.document) downloadBlob(blob.value, props.document.name)
}
</script>

<template>
  <Modal v-model:show="show" :title="document?.name ?? 'Document'" size="wide">
    <Loading v-if="loading" compact />
    <InlineNotice v-else-if="failure" tone="error">{{ failure }}</InlineNotice>
    <img v-else-if="imageUrl" :src="imageUrl" :alt="document?.name ?? ''" class="d-preview__image">
    <template v-else-if="blob">
      <pre class="d-preview__text">{{ text }}</pre>
      <p v-if="cut" class="d-preview__cut">The rest is in the file: download it to read it all.</p>
    </template>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button @click="requestClose">Close</Button>
        <Button variant="primary" :disabled="!blob" @click="download">Download</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
/* The picture whole, as large as the dialog lets it be. */
.d-preview__image {
  display: block;
  max-width: 100%;
  max-height: 70vh;
  margin: 0 auto;
  border-radius: 8px;
  object-fit: contain;
}
.d-preview__text {
  max-height: 60vh;
  margin: 0;
  padding: 12px;
  overflow: auto;
  border-radius: 8px;
  background: var(--color-surface-2);
  color: var(--color-text);
  font-family: var(--inator-font-mono, ui-monospace, monospace);
  font-size: 12.5px;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.d-preview__cut {
  margin: 8px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
</style>
