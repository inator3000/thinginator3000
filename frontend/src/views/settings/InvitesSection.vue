<script setup lang="ts">
import { onMounted } from 'vue'
import {
  InviteSettingsPanel,
  requestFailureMessage,
  useInviteManager,
  useToast,
  type InviteSettingsCreateResult,
  type InviteSettingsRevokeResult,
} from '@inator/ui-kit/v2'
import { kit } from '../../api/client'

// Settings → Invites: codes that let someone make an account on this
// Thinginator. Bringing an account into a workspace is the workspace's invite.
const toast = useToast()
const baseUrl = window.location.origin

const inviteManager = useInviteManager({
  ...kit.invites,
  errorMessage: (error, operation) =>
    requestFailureMessage(
      error,
      operation === 'load'
        ? 'Failed to load invite codes'
        : operation === 'create'
          ? 'Invite generation failed'
          : 'Invite revocation failed',
    ),
})

function inviteCreated(result: InviteSettingsCreateResult) {
  if (result.status === 'failed') {
    toast.error(inviteManager.createError.value || 'Invite generation failed')
  } else if (result.status === 'applied' && result.refresh.status === 'failed') {
    toast.warning('Invite generated, but the invite list could not be refreshed.')
  }
}

function inviteRevoked(result: InviteSettingsRevokeResult) {
  if (result.status === 'failed') {
    toast.error(inviteManager.revokeError.value || 'Invite revocation failed')
  } else if (result.status === 'applied') {
    toast.success('Invite revoked')
    if (result.refresh.status === 'failed') {
      toast.warning('Invite revoked, but the invite list could not be refreshed.')
    }
  }
}

onMounted(() => {
  void inviteManager.load()
})
</script>

<template>
  <p class="t-settings-lede">
    An invite code lets someone create an account here. To bring an account into a workspace, invite
    it from the workspace’s screen.
  </p>
  <!-- The list toasts "Invite code copied" / "Invite link copied" itself. -->
  <InviteSettingsPanel
    :manager="inviteManager"
    title="Invite codes"
    subtitle="A code lets someone create an account here. To bring an account into a workspace, invite it from the workspace’s screen."
    :base-url="baseUrl"
    default-expiry="30d"
    notice-tone="error"
    @created="inviteCreated"
    @revoked="inviteRevoked"
  />
</template>
