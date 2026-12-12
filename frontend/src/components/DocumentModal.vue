<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from 'vue'
import {
  Button,
  Field,
  FileDropzone,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  SegmentedPicker,
  TextInput,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { DocumentKind, ThingDocument } from '../api/contracts'
import { DOCUMENT_ACCEPT } from '../lib/files'
import { DOCUMENT_KIND_LABELS } from '../lib/things'
import { useSaveShortcut } from '../lib/saveShortcut'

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

// A file picked or a name or kind changed and not saved: closing asks first
// (the kit's Modal `dirty`).
const dirty = computed(() =>
  props.document
    ? name.value.trim() !== props.document.name || kind.value !== (props.document.kind ?? 'none')
    : files.value.length > 0 || !!name.value.trim() || kind.value !== 'none',
)

const canSave = computed(() => (editing.value ? !!name.value.trim() : files.value.length === 1))

// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut({
  active: () => show.value && editing.value,
  ready: () => dirty.value,
  save: () => save(),
  within: () => saveButton.value,
})

async function save() {
  // Enter in the name field submits the form while the Add button is already
  // loading: a second save on its way would upload the file twice.
  if (busy.value || !canSave.value) return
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
  <Modal
    v-model:show="show"
    :title="editing ? 'Edit document' : 'Add document'"
    size="narrow"
    :busy="busy"
    :dirty="dirty"
  >
    <form @submit.prevent="save">
      <FormStack>
        <FileDropzone
          v-if="!editing"
          v-model="files"
          :accept="DOCUMENT_ACCEPT"
          title="Choose a file or drop it here"
          hint="PDF, photo or text · up to 25 MB"
        />
        <Field label="Name" :optional="!editing">
          <TextInput v-model="name" maxlength="200" placeholder="Owner's manual" />
        </Field>
        <Field label="Kind" group>
          <SegmentedPicker v-model="kind" :options="kindOptions" fit="content" aria-label="Kind" />
        </Field>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button
          ref="saveButton"
          v-bind="saveKeys"
          variant="primary"
          :loading="busy"
          :disabled="!canSave"
          @click="save"
          >{{
            editing ? 'Save' : 'Add'
          }}</Button
        >
      </ModalFooter>
    </template>
  </Modal>
</template>
