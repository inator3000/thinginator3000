<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NInput } from 'naive-ui'
import {
  FileDropzone,
  FormField,
  FormStack,
  InlineNotice,
  ModalFooter,
  ResponsiveDrawer,
  SegmentedPicker,
  SoftButton,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { DocumentKind, ThingDocument } from '../api/contracts'
import { isOutsideFileDrag, trackInPageDrags } from '../lib/drag'
import { DOCUMENT_ACCEPT } from '../lib/files'
import { DOCUMENT_KIND_LABELS } from '../lib/things'

// Adds a document to a Thing, or renames / re-kinds one (``document``).
const props = defineProps<{ thingId: string; document?: ThingDocument | null }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [] }>()

type KindChoice = DocumentKind | 'none'
const kindOptions: { label: string; value: KindChoice }[] = [
  { label: 'None', value: 'none' },
  ...(['manual', 'receipt', 'warranty', 'other'] as DocumentKind[]).map((value) => ({
    label: DOCUMENT_KIND_LABELS[value],
    value,
  })),
]

const files = ref<File[]>([])
const name = ref('')
const kind = ref<KindChoice>('none')
const busy = ref(false)
const failure = ref('')
const editing = computed(() => !!props.document)

// The kit's drop zone takes any drag with files in it; one of the page's own
// photos dragged in is not a document to add.
trackInPageDrags()
function outsideOnly(event: DragEvent) {
  if (!isOutsideFileDrag(event)) event.stopPropagation()
}

watch(show, (open) => {
  if (!open) return
  files.value = []
  name.value = props.document?.name ?? ''
  kind.value = props.document?.kind ?? 'none'
  failure.value = ''
})
watch(files, (picked) => {
  // The file's own name, until the user types another one.
  if (picked[0] && !name.value) name.value = picked[0].name
})

const canSave = computed(() => (editing.value ? !!name.value.trim() : files.value.length === 1))

async function save() {
  if (!canSave.value) return
  busy.value = true
  failure.value = ''
  const chosenKind = kind.value === 'none' ? null : kind.value
  try {
    if (props.document) {
      await api.updateDocument(props.thingId, props.document.id, {
        name: name.value.trim(),
        kind: chosenKind,
      })
    } else {
      await api.uploadDocument(props.thingId, files.value[0], {
        name: name.value.trim() || undefined,
        kind: chosenKind,
      })
    }
    show.value = false
    emit('saved')
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The document could not be saved')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ResponsiveDrawer v-model="show" :title="editing ? 'Edit document' : 'Add document'" :width="480">
    <FormStack>
      <div
        v-if="!editing"
        @dragenter.capture="outsideOnly"
        @dragover.capture="outsideOnly"
        @drop.capture="outsideOnly"
      >
        <FileDropzone
          v-model="files"
          :accept="DOCUMENT_ACCEPT"
          title="Choose a file or drop it here"
          hint="PDF, photo or text · up to 25 MB"
        />
      </div>
      <FormField label="Name" :optional="!editing" surface>
        <n-input v-model:value="name" maxlength="200" placeholder="Owner's manual" />
      </FormField>
      <FormField label="Kind" group>
        <SegmentedPicker v-model="kind" :options="kindOptions" fit="content" aria-label="Kind" />
      </FormField>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer>
      <ModalFooter>
        <SoftButton @click="show = false">Cancel</SoftButton>
        <SoftButton :loading="busy" :disabled="!canSave" @click="save">{{
          editing ? 'Save' : 'Add'
        }}</SoftButton>
      </ModalFooter>
    </template>
  </ResponsiveDrawer>
</template>
