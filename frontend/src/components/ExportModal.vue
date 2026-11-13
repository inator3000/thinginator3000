<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button, FormStack, InlineNotice, Modal, ModalFooter, ToggleField } from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { downloadBlob } from '@inator/ui-kit/runtime'
import { api } from '../api/client'
import type { Thing } from '../api/contracts'
import { attachmentName } from '../lib/imports'

// ⋮ → Export…: one Thing, or with none given the whole workspace (the active
// one, or `workspace`'s from Settings → Workspaces), as a ZIP.
// The browser collects the download while this stays open.
const props = defineProps<{ thing?: Thing | null; workspace?: string }>()
const show = defineModel<boolean>('show', { required: true })

const withoutInside = ref(false)
const hideOutsideNames = ref(false)
const busy = ref(false)
const failure = ref('')

const title = computed(() => (props.thing ? `Export ${props.thing.name}` : 'Export all things'))
const inside = computed(() => props.thing?.descendants_count ?? 0)

watch(show, (open) => {
  if (!open) return
  withoutInside.value = false
  hideOutsideNames.value = false
  failure.value = ''
})

async function start() {
  busy.value = true
  failure.value = ''
  try {
    const response = props.thing
      ? await api.exportThing(props.thing.id, !withoutInside.value, hideOutsideNames.value)
      : await api.exportWorkspace(props.workspace)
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
  <Modal v-model:show="show" :title="title" size="narrow" :busy="busy">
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
      <ToggleField
        v-if="thing"
        v-model="hideOutsideNames"
        label="Hide names outside this export"
        description="Its history says “another thing” or “another place” for what the ZIP leaves out"
      />
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :loading="busy" @click="start">Export</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-export__text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
</style>
