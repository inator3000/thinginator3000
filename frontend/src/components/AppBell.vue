<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NotificationBell, useNotificationInbox } from '@inator/ui-kit/v2'
import { transport } from '../api/client'
import { useAuthStore } from '../stores/auth'

// The shell's bell (AppScaffold's actions, signed in only): the account's
// notifications across its workspaces. A row of another workspace than the
// one open names it; its link opens in that workspace (`?workspace=`).
const router = useRouter()
const auth = useAuthStore()
const inbox = useNotificationInbox({
  api: transport,
  navigate: (path) => void router.push(path),
})
const workspaces = computed(() =>
  Object.fromEntries((auth.user?.workspaces ?? []).map((one) => [String(one.id), one.name])),
)
</script>

<template>
  <NotificationBell
    :inbox="inbox"
    :workspaces="workspaces"
    :current-workspace="auth.activeWorkspaceId ? String(auth.activeWorkspaceId) : null"
  />
</template>
