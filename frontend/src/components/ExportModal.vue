<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ActionButton,
  FormStack,
  InlineNotice,
  ModalCard,
  ModalFooter,
  SoftButton,
  ToggleField,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../api/client'
import type { Thing } from '../api/contracts'
import { attachmentName } from '../lib/imports'

// ⋮ → Export…: one Thing, or with none given the whole workspace, as a ZIP
// another Thinginator can import. The browser collects the download while
// this stays open; a Thing inside others leaves them behind.
const props = defineProps<{ thing?: Thing | null }>()
const show = defineModel<boolean>('show', { required: true })

const withoutInside = ref(false)
const busy = ref(false)
const failure = ref('')

const title = computed(() => (props.thing ? `Export ${props.thing.name}` : 'Export all things'))
const inside = computed(() => props.thing?.descendants_count ?? 0)

watch(show, (open) => {
  if (!open) return
  withoutInside.value = false
  failure.value = ''
})

async function start() {
  busy.value = true
  failure.value = ''
  try {
    const response = props.thing
      ? await api.exportThing(props.thing.id, !withoutInside.value)
      : await api.exportWorkspace()
    const name = attachmentName(
      response.headers.get('content-disposition'),
      'thinginator-export.zip',
    )
    downloadBlob(await response.blob(), name)
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The export could not be made')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ModalCard v-model:show="show" :title="title" size="narrow" :busy="busy">
    <FormStack>
      <p class="t-export__text">
        A ZIP with the details, classes, tags, photos, documents and history, ready to import into
        another Thinginator.
        <template v-if="!thing">Photos and documents make it as large as they are.</template>
      </p>
      <ToggleField
        v-if="inside > 0"
        v-model="withoutInside"
        label="Without what's inside"
        :description="`It holds ${inside} ${inside === 1 ? 'thing' : 'things'}`"
      />
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer>
      <ModalFooter>
        <SoftButton :disabled="busy" @click="show = false">Cancel</SoftButton>
        <ActionButton :loading="busy" @click="start">Export</ActionButton>
      </ModalFooter>
    </template>
  </ModalCard>
</template>

<style scoped>
.t-export__text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
</style>
