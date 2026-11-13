<script setup lang="ts">
import { computed, onMounted } from 'vue'
import {
  TokenSettingsPanel,
  requestFailureMessage,
  useToast,
  useTokenManager,
  type TokenSettingsCreateResult,
  type TokenSettingsRevokeResult,
} from '@inator/ui-kit/v2'
import { kit } from '../../api/client'
import { useAuthStore } from '../../stores/auth'

// Settings → API tokens: the active workspace's (a token acts in the workspace
// it was made in; the list is that workspace's), each saying which it is.
const auth = useAuthStore()
const toast = useToast()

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

const workspaceNames = computed(
  () => new Map((auth.user?.workspaces ?? []).map((one) => [String(one.id), one.name] as const)),
)
const activeName = computed(
  () => workspaceNames.value.get(String(auth.activeWorkspaceId ?? '')) ?? 'this workspace',
)

function actsIn(workspaceId: unknown): string {
  return workspaceNames.value.get(String(workspaceId ?? '')) ?? 'a workspace you left'
}

// The panel owns the list → create → reveal → revoke wiring and the recovery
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

onMounted(() => {
  void tokenManager.load()
})
</script>

<template>
  <!-- notice-tone: a reload failure stays red, as the app's own notice was. -->
  <TokenSettingsPanel
    :manager="tokenManager"
    :title="`Tokens in ${activeName}`"
    subtitle="A token acts in the workspace it was made in, with your role there. Switch workspace for another’s tokens."
    require-current-password
    notice-tone="error"
    @created="tokenCreated"
    @revoked="tokenRevoked"
  >
    <template #extraColumn="{ token }">
      <span class="t-token-workspace">acts in {{ actsIn(token.workspace_id) }}</span>
    </template>
  </TokenSettingsPanel>
</template>
