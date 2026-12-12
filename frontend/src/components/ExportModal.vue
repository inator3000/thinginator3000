<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  ToggleField,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { downloadBlob } from '@inator3000/ui-kit/runtime'
import { api } from '../api/client'
import type { Thing, ThingListItem } from '../api/contracts'
import { BULK_MAX } from '../lib/bulk'
import { attachmentName } from '../lib/imports'

// ⋮ → Export…: one Thing, the Things picked on the Things page (`picked`),
// or with neither given the whole workspace (the active one, or
// `workspace`'s from Settings → Workspaces), as a ZIP.
// The browser collects the download while this stays open.
const props = defineProps<{
  thing?: Thing | null
  picked?: readonly ThingListItem[]
  workspace?: string
}>()
const show = defineModel<boolean>('show', { required: true })

const withoutInside = ref(false)
const hideOutsideNames = ref(false)
const busy = ref(false)
const failure = ref('')

const some = computed(() => !!props.picked?.length)
const title = computed(() => {
  if (props.thing) return `Export ${props.thing.name}`
  const count = props.picked?.length ?? 0
  if (count) return `Export ${count} ${count === 1 ? 'thing' : 'things'}`
  return 'Export all things'
})
const inside = computed(() => props.thing?.descendants_count ?? 0)
// One ZIP of the picked holds at most as many as a bulk request names.
const tooMany = computed(() => (props.picked?.length ?? 0) > BULK_MAX)
// Of the Things picked, how many hold others.
const holding = computed(
  () => props.picked?.filter((thing) => thing.children_count > 0).length ?? 0,
)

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
      : some.value
        ? await api.exportThings(
            (props.picked ?? []).map((thing) => thing.id),
            !withoutInside.value,
            hideOutsideNames.value,
          )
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
        <template v-if="!thing && !some"
          >Photos and documents make it as large as they are.</template
        >
      </p>
      <ToggleField
        v-if="inside > 0"
        v-model="withoutInside"
        label="Without what's inside"
        :description="`It holds ${inside} ${inside === 1 ? 'thing' : 'things'}`"
      />
      <ToggleField
        v-if="holding > 0"
        v-model="withoutInside"
        label="Without what's inside"
        :description="
          holding === 1 ? 'One of them holds other things' : `${holding} of them hold other things`
        "
      />
      <ToggleField
        v-if="thing || some"
        v-model="hideOutsideNames"
        label="Hide names outside this export"
        description="Its history says “another thing” or “another place” for what the ZIP leaves out"
      />
      <InlineNotice v-if="tooMany" tone="warning"
        >An export takes up to {{ BULK_MAX }} picked things at a time: pick fewer, or export the
        whole workspace from Settings → General.</InlineNotice
      >
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :loading="busy" :disabled="tooMany" @click="start">Export</Button>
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
