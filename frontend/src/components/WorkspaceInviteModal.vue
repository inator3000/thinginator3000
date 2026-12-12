<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  Select,
  TextInput,
  requestFailureMessage,
  useToast,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { WorkspaceRole } from '../api/contracts'
import {
  INVITE_DAYS_OPTIONS,
  INVITE_ROLE_OPTIONS,
  ROLE_HINTS,
  workspaceInviteLink,
} from '../lib/workspaces'

// Settings → a workspace → Invite member: a link for someone with an account
// here, with the role they join in. The link is shown once (only its hash is
// kept), so the dialog stays on it until it is closed.
const props = defineProps<{ workspaceId: string; workspaceName: string }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ created: [] }>()
const toast = useToast()

const role = ref<Exclude<WorkspaceRole, 'owner'>>('editor')
const days = ref(7)
const note = ref('')
const busy = ref(false)
const failure = ref('')
const link = ref('')

watch(show, (open) => {
  if (!open) return
  role.value = 'editor'
  days.value = 7
  note.value = ''
  failure.value = ''
  link.value = ''
})

async function create() {
  if (busy.value) return
  busy.value = true
  failure.value = ''
  try {
    const invite = await api.createWorkspaceInvite(props.workspaceId, {
      role: role.value,
      expires_in_days: days.value,
      note: note.value.trim() || null,
    })
    link.value = workspaceInviteLink(invite.code)
    emit('created')
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The invite could not be made')
  } finally {
    busy.value = false
  }
}

async function copy() {
  try {
    await navigator.clipboard.writeText(link.value)
    toast.success('Invite link copied')
  } catch {
    toast.error('Copy the link by hand: the browser did not allow it')
  }
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="link ? 'Invite link' : `Invite to ${workspaceName}`"
    size="compact"
    :busy="busy"
  >
    <FormStack v-if="link">
      <p class="t-invite__text">
        Send this link to the person you invite. Signed in to their account, they open it to join
        {{ workspaceName }}. It is shown only now.
      </p>
      <Field label="Link">
        <TextInput :model-value="link" readonly mono aria-label="Invite link" />
      </Field>
    </FormStack>
    <form v-else @submit.prevent="create">
      <FormStack>
        <Field label="Role" :hint="ROLE_HINTS[role]">
          <Select v-model="role" :options="INVITE_ROLE_OPTIONS" aria-label="Role" />
        </Field>
        <Field label="Expires after">
          <Select v-model="days" :options="INVITE_DAYS_OPTIONS" aria-label="Expires after" />
        </Field>
        <Field label="Note" optional hint="Who it is for: only owners see it.">
          <TextInput v-model="note" :maxlength="128" aria-label="Note" />
        </Field>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <template v-if="link">
          <Button @click="copy">Copy link</Button>
          <Button variant="primary" @click="requestClose">Done</Button>
        </template>
        <template v-else>
          <Button :disabled="busy" @click="requestClose">Cancel</Button>
          <Button variant="primary" :loading="busy" @click="create">Create link</Button>
        </template>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-invite__text {
  margin: 0;
  color: var(--color-text-muted);
  line-height: 1.5;
}
</style>
