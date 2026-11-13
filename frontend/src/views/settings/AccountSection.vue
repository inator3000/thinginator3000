<script setup lang="ts">
import {
  EntityAvatar,
  PasswordChangeButton,
  SettingsGroup,
  SettingsRow,
  usePasswordChange,
  useToast,
} from '@inator/ui-kit/v2'
import { transport } from '../../api/client'
import { useAuthStore } from '../../stores/auth'

// Settings → Account: who is signed in, and the password.
const auth = useAuthStore()
const toast = useToast()

// The kit owns POST /auth/password: it signs out every other browser session.
// API tokens survive unless the user ticks the dialog's "Also revoke all API
// tokens" (backend kit >= 0.16 honours it).
const passwordChange = usePasswordChange({ api: transport })

function passwordChanged({ revokedApiTokens }: { revokedApiTokens: boolean }) {
  toast.success(
    revokedApiTokens
      ? 'Password changed. Other devices were signed out and API tokens revoked.'
      : 'Password changed. Other devices were signed out.',
  )
}
</script>

<template>
  <SettingsGroup title="Profile">
    <SettingsRow :label="auth.user?.username || 'Account'" :description="auth.user?.email || ''">
      <template #icon>
        <EntityAvatar
          :name="auth.user?.username || ''"
          :src="auth.user?.avatar_url || ''"
          :size="34"
          shape="rounded"
          tone="brand"
        />
      </template>
    </SettingsRow>
  </SettingsGroup>
  <SettingsGroup title="Sign-in">
    <SettingsRow label="Password" description="Changing it signs out your other devices.">
      <PasswordChangeButton
        :manager="passwordChange"
        :username="auth.user?.username"
        offer-token-revocation
        @changed="passwordChanged"
      />
    </SettingsRow>
  </SettingsGroup>
</template>
