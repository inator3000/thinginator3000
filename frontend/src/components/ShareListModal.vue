<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
  TextInput,
  requestFailureMessage,
  useConfirmAction,
  useToast,
} from '@inator/ui-kit/v2'
import { isApiError } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { ListShare, ThingList } from '../api/contracts'
import { publicListLink } from '../lib/lists'

// A list's public link, for its owners and editors: off, or a link anyone
// holding it opens without an account. The link can be copied again any
// time; a new one ends the old one, and turning it off ends it.
const props = defineProps<{ list: Pick<ThingList, 'id' | 'kind' | 'name'> }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ shared: [shared: boolean] }>()
const toast = useToast()
const confirmAction = useConfirmAction()

const share = ref<ListShare | null>(null)
const loading = ref(false)
const busy = ref(false)
const failure = ref('')

watch(
  show,
  async (open) => {
    if (!open) return
    share.value = null
    failure.value = ''
    loading.value = true
    try {
      share.value = await api.listShare(props.list.id)
    } catch (error) {
      // No link yet is a 404 of its own: the dialog offers to make one.
      if (!(isApiError(error) && error.status === 404)) {
        failure.value = requestFailureMessage(error, 'The link could not be read')
      }
    } finally {
      loading.value = false
    }
  },
  { immediate: true },
)

async function run(action: () => Promise<ListShare | null>, fallback: string) {
  if (busy.value) return false
  busy.value = true
  failure.value = ''
  try {
    share.value = await action()
    emit('shared', share.value !== null)
    return true
  } catch (error) {
    failure.value = requestFailureMessage(error, fallback)
    return false
  } finally {
    busy.value = false
  }
}

const create = () => run(() => api.shareList(props.list.id), 'The link could not be made')

async function regenerate() {
  const yes = await confirmAction({
    title: 'Make a new link?',
    content:
      'The old link stops working at once. Send the new one to whoever should still see the list.',
    confirmLabel: 'New link',
  })
  if (!yes) return
  if (await run(() => api.regenerateListShare(props.list.id), 'A new link could not be made')) {
    toast.success('New link made; the old one no longer opens the list')
  }
}

async function turnOff() {
  const yes = await confirmAction({
    title: 'Turn the link off?',
    content: 'Anyone who has it can no longer open the list.',
    confirmLabel: 'Turn off',
    tone: 'danger',
  })
  if (!yes) return
  const done = await run(async () => {
    await api.unshareList(props.list.id)
    return null
  }, 'The link could not be turned off')
  if (done) toast.success('The link is off')
}

async function copy() {
  if (!share.value) return
  try {
    await navigator.clipboard.writeText(publicListLink(share.value.path))
    toast.success('Link copied')
  } catch {
    toast.error('Copy the link by hand: the browser did not allow it')
  }
}
</script>

<template>
  <Modal v-model:show="show" :title="`Share “${list.name}”`" size="compact" :busy="busy">
    <Loading v-if="loading" label="Reading the link…" />
    <FormStack v-else>
      <p class="t-share__text">
        <template v-if="share">
          Anyone with this link sees the list's name and description and its Things' names, photos,
          status, notes, prices and where-to-buy links, without an account. Not where they are, or
          anything else in this workspace.
        </template>
        <template v-else>
          A link anyone can open without an account: they see the list's name and description and
          its Things' names, photos, status, notes, prices and where-to-buy links. Not where they
          are, or anything else in this workspace.
        </template>
      </p>
      <p v-if="list.kind === 'dynamic'" class="t-share__text">
        Anyone with the link sees what this search finds now: the list updates by itself.
      </p>
      <Field v-if="share" label="Link">
        <TextInput
          :model-value="publicListLink(share.path)"
          readonly
          mono
          aria-label="Public link"
        />
      </Field>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <template v-if="share">
          <Button variant="quiet" tone="danger" :disabled="busy" @click="turnOff">
            Turn off
          </Button>
          <Button :disabled="busy" @click="regenerate">New link</Button>
          <Button variant="primary" :disabled="busy" @click="copy">Copy link</Button>
        </template>
        <template v-else>
          <Button :disabled="busy" @click="requestClose">Cancel</Button>
          <Button variant="primary" :loading="busy" :disabled="loading" @click="create">
            Create link
          </Button>
        </template>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-share__text {
  margin: 0;
  color: var(--color-text-muted);
  line-height: 1.5;
}
</style>
