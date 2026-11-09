<script setup lang="ts">
import { onMounted } from 'vue'
import {
  AccountSettingsCard,
  InviteSettingsPanel,
  PageHeader,
  PageShell,
  PasswordChangeButton,
  TokenSettingsPanel,
  requestFailureMessage,
  useInviteManager,
  usePasswordChange,
  useToast,
  useTokenManager,
  type InviteSettingsCreateResult,
  type InviteSettingsRevokeResult,
  type TokenSettingsCreateResult,
  type TokenSettingsRevokeResult,
} from '@inator/ui-kit/v2'
import { kit, transport } from '../../api/client'
import DefaultCurrencyCard from '../../components/DefaultCurrencyCard.vue'
import { useAuthStore } from '../../stores/auth'

const auth = useAuthStore()
const toast = useToast()
const baseUrl = window.location.origin

const tokenManager = useTokenManager({
  ...kit.tokens,
  // The dialog asks for the current password (require-current-password);
  // the backend refuses a token without it.
  create: (payload, context) => {
    if (payload.currentPassword === undefined) throw new Error('Enter your current password')
    return kit.tokens.create(payload, context)
  },
  errorMessage: (error, operation) =>
    requestFailureMessage(
      error,
      operation === 'load'
        ? 'Failed to load API tokens'
        : operation === 'create'
          ? 'Token creation failed'
          : 'Token revocation failed',
    ),
})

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

// The kit owns POST /auth/password: it signs out every other browser session.
// API tokens survive unless the user ticks the dialog's "Also revoke all API
// tokens" (backend kit >= 0.16 honours it).
const passwordChange = usePasswordChange({ api: transport })

// The panels own the list → create → reveal → revoke wiring and the recovery
// surfaces (Try again, Retry); the toasts stay here with the product's words.
function tokenCreated(result: TokenSettingsCreateResult) {
  if (result.status === 'failed') {
    toast.error(tokenManager.createError.value || 'Token creation failed')
  } else if (result.status === 'applied' && result.refresh.status === 'failed') {
    toast.warning('Token created, but the token list could not be refreshed.')
  }
}

function tokenRevoked(result: TokenSettingsRevokeResult) {
  if (result.status === 'failed') {
    toast.error(tokenManager.revokeError.value || 'Token revocation failed')
  } else if (result.status === 'applied') {
    toast.success('Token revoked')
    if (result.refresh.status === 'failed') {
      toast.warning('Token revoked, but the token list could not be refreshed.')
    }
  }
}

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
  void tokenManager.load()
  void inviteManager.load()
})
</script>

<template>
  <PageShell>
    <PageHeader title="Settings" />
    <AccountSettingsCard
      :username="auth.user?.username || 'Account'"
      :secondary="auth.user?.email || ''"
      :avatar-src="auth.user?.avatar_url || ''"
    >
      <template #actions>
        <PasswordChangeButton
          :manager="passwordChange"
          :username="auth.user?.username"
          offer-token-revocation
          @changed="
            ({ revokedApiTokens }) =>
              toast.success(
                revokedApiTokens
                  ? 'Password changed. Other devices were signed out and API tokens revoked.'
                  : 'Password changed. Other devices were signed out.',
              )
          "
        />
      </template>
    </AccountSettingsCard>

    <!-- notice-tone: a reload failure stays red, as the app's own notice was. -->
    <TokenSettingsPanel
      :manager="tokenManager"
      require-current-password
      notice-tone="error"
      @created="tokenCreated"
      @revoked="tokenRevoked"
    />

    <!-- The list toasts "Invite code copied" / "Invite link copied" itself. -->
    <InviteSettingsPanel
      :manager="inviteManager"
      :base-url="baseUrl"
      default-expiry="30d"
      notice-tone="error"
      @created="inviteCreated"
      @revoked="inviteRevoked"
    />

    <!-- The app's own section after the shared ones (kit docs/settings.md). -->
    <DefaultCurrencyCard />
  </PageShell>
</template>
