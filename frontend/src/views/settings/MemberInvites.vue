<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  AccountIdentity,
  Button,
  InlineNotice,
  Loading,
  SettingsGroup,
  SettingsGroupAction,
  SettingsHeadParts,
  SettingsRow,
  requestFailureMessage,
  useConfirmAction,
  useToast,
} from '@inator3000/ui-kit/v2'
import { api } from '../../api/client'
import type { WorkspaceInvite } from '../../api/contracts'
import WorkspaceInviteModal from '../../components/WorkspaceInviteModal.vue'
import { agoText, formatDate } from '../../lib/things'
import { ROLE_LABELS } from '../../lib/workspaces'

// Settings → Workspace → Member invites, for the workspace's owners: the
// links that let an account here join it, each used once, and a new one.
// Each is a pending person (`AccountIdentity` state pending): an envelope
// where the avatar would be and the note muted. The group's title says
// Pending once, so the rows have no Pending chip of their own.
// (Settings → Account → Invites are the codes that make an account.)
const props = defineProps<{ id: string; name: string }>()
const toast = useToast()

const invites = ref<WorkspaceInvite[] | null>(null)
const loadError = ref('')
// Who a pending invite is: its note, else the role it gives. The row's label and the person shown read it.
const inviteName = (invite: WorkspaceInvite) => invite.note || `${ROLE_LABELS[invite.role]} invite`

async function load() {
  loadError.value = ''
  try {
    invites.value = (await api.workspace(props.id)).invites
  } catch (error) {
    loadError.value = requestFailureMessage(error, 'The invites could not be loaded')
  }
}
watch(
  () => props.id,
  () => {
    invites.value = null
    void load()
  },
  { immediate: true },
)

const busy = ref<string | null>(null)
const confirmAction = useConfirmAction()

async function revoke(invite: WorkspaceInvite) {
  // A revoked link cannot be brought back: a new invite is a new link.
  const yes = await confirmAction({
    title: 'Revoke this invite?',
    content: 'Its link stops working. You can invite them again with a new one.',
    confirmLabel: 'Revoke invite',
    tone: 'danger',
  })
  if (!yes) return
  busy.value = invite.id
  try {
    await api.revokeWorkspaceInvite(props.id, invite.id)
    toast.success('Invite revoked')
    await load()
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The invite could not be revoked'))
  } finally {
    busy.value = null
  }
}

const inviting = ref(false)
</script>

<template>
  <SettingsHeadParts title="Member invites">
    <template #actions>
      <SettingsGroupAction @click="inviting = true">+ Invite member</SettingsGroupAction>
    </template>
    <template #description>Links that let an account here join {{ name }}, once each.</template>
  </SettingsHeadParts>
  <InlineNotice v-if="loadError && !invites" tone="error">
    {{ loadError }}
    <template #actions>
      <Button size="small" @click="load">Try again</Button>
    </template>
  </InlineNotice>
  <Loading v-else-if="!invites" label="Loading the invites" />
  <SettingsGroup v-else-if="!invites.length" title="Pending" :count="0">
    <template #empty>No pending invites. A new one is a link you send.</template>
  </SettingsGroup>
  <SettingsGroup v-else title="Pending" :count="invites.length">
    <SettingsRow v-for="invite in invites" :key="invite.id" :label="inviteName(invite)">
      <template #label>
        <AccountIdentity :name="inviteName(invite)" state="pending" :state-chip="false" />
      </template>
      <template #meta>
        {{ ROLE_LABELS[invite.role].toLowerCase() }}
        · made {{ agoText(invite.created_at) }}
        · expires {{ formatDate(invite.expires_at) }}
      </template>
      <Button
        size="small"
        variant="quiet"
        tone="danger"
        :loading="busy === invite.id"
        @click="revoke(invite)"
      >
        Revoke
      </Button>
    </SettingsRow>
  </SettingsGroup>
  <WorkspaceInviteModal
    v-model:show="inviting"
    :workspace-id="id"
    :workspace-name="name"
    @created="load"
  />
</template>
