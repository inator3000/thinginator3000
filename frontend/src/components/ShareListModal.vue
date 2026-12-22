<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  Radio,
  RadioGroup,
  TextInput,
  requestFailureMessage,
  useConfirmAction,
  useToast,
} from '@inator3000/ui-kit/v2'
import { isApiError } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { ListReservations, ListShare, ReservationMode, ThingList } from '../api/contracts'
import { DEMO_LINKS_OFF, isDemo } from '../lib/demo'
import { publicListLink } from '../lib/lists'

// A list's public link, for its owners and editors: off, or a link anyone
// holding it opens without an account. The link can be copied again any
// time; a new one ends the old one, and turning it off ends it.
//
// A static list's link can also take reservations: visitors mark a wanted
// Thing as theirs to buy, and the list's members see who (Show me) or only
// how many (Keep it a surprise).
const props = defineProps<{ list: Pick<ThingList, 'id' | 'kind' | 'name' | 'reservations'> }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{
  shared: [shared: boolean]
  reservations: [mode: ReservationMode, held: ListReservations | null]
}>()
const toast = useToast()
const confirmAction = useConfirmAction()

const share = ref<ListShare | null>(null)
const loading = ref(false)
const busy = ref(false)
const failure = ref('')
const loadFailure = ref('')

const mode = ref<ReservationMode>('off')
const held = ref<ListReservations | null>(null)
const takes = computed(() => props.list.kind === 'static')

async function readHeld() {
  held.value = takes.value ? await api.listReservations(props.list.id) : null
}

watch(
  show,
  (open) => {
    if (!open) return
    share.value = null
    held.value = null
    failure.value = ''
    mode.value = props.list.reservations
    void load()
  },
  { immediate: true },
)
async function load() {
  loadFailure.value = ''
  loading.value = true
  try {
    if (takes.value) void readHeld().catch(() => undefined)
    share.value = await api.listShare(props.list.id)
  } catch (error) {
    // No link yet is a 404 of its own: the dialog offers to make one.
    if (!(isApiError(error) && error.status === 404)) {
      loadFailure.value = requestFailureMessage(error, 'The link could not be read')
    }
  } finally {
    loading.value = false
  }
}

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

async function setMode(next: ReservationMode) {
  if (busy.value || next === mode.value) return
  const before = mode.value
  mode.value = next
  busy.value = true
  failure.value = ''
  try {
    await api.updateList(props.list.id, { reservations: next })
    await readHeld().catch(() => undefined)
    emit('reservations', next, held.value)
  } catch (error) {
    mode.value = before
    failure.value = requestFailureMessage(error, 'The setting could not be saved')
  } finally {
    busy.value = false
  }
}

async function clearAll() {
  const yes = await confirmAction({
    title: 'Clear every reservation?',
    content: 'Every thing on the list can be reserved again. Visitors are not told.',
    confirmLabel: 'Clear all',
    tone: 'danger',
  })
  if (!yes) return
  busy.value = true
  failure.value = ''
  try {
    await api.clearReservations(props.list.id)
    await readHeld().catch(() => undefined)
    emit('reservations', mode.value, held.value)
    toast.success('Reservations cleared')
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The reservations could not be cleared')
  } finally {
    busy.value = false
  }
}

const heldText = computed(() => {
  const total = held.value?.total ?? 0
  return total === 1 ? '1 thing reserved' : `${total} things reserved`
})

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
          Anyone with this link sees the list's name and description and its things' names, photos,
          status, notes, prices and where-to-buy links, without an account. Not where they are, or
          anything else in this workspace.
        </template>
        <template v-else>
          A link anyone can open without an account: they see the list's name and description and
          its things' names, photos, status, notes, prices and where-to-buy links. Not where they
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
      <Field v-if="share && takes" label="Reservations">
        <RadioGroup
          :model-value="mode"
          :disabled="busy"
          aria-label="Reservations"
          @update:model-value="(value: ReservationMode) => setMode(value)"
        >
          <Radio value="off" description="Visitors only look.">Off</Radio>
          <Radio
            value="shown"
            description="Visitors reserve what they'll get; you see who reserved what."
            >Show me</Radio
          >
          <Radio
            value="surprise"
            description="Visitors reserve what they'll get; you see only how many."
            >Keep it a surprise</Radio
          >
        </RadioGroup>
      </Field>
      <p v-if="share && takes && mode === 'surprise'" class="t-share__text">
        Opening your own link still shows which things are reserved. If you switch to Show me later,
        you'll see that here too, but not who reserved them meanwhile.
      </p>
      <div v-if="share && takes && held && held.total > 0" class="t-share__held">
        <span>{{ heldText }}</span>
        <Button size="small" variant="quiet" tone="danger" :disabled="busy" @click="clearAll">
          Clear all
        </Button>
      </div>
      <p v-if="isDemo" class="t-share__text">{{ DEMO_LINKS_OFF }}</p>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="load" />
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <template v-if="share">
          <Button variant="quiet" tone="danger" :disabled="busy || isDemo" @click="turnOff">
            Turn off
          </Button>
          <Button :disabled="busy || isDemo" @click="regenerate">New link</Button>
          <Button variant="primary" :disabled="busy" @click="copy">Copy link</Button>
        </template>
        <template v-else>
          <Button :disabled="busy" @click="requestClose">Cancel</Button>
          <Button variant="primary" :loading="busy" :disabled="loading || isDemo" @click="create">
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
.t-share__held {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  color: var(--color-text);
}
</style>
