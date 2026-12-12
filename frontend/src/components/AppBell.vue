<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { NotificationBell, useNotificationInbox } from '@inator3000/ui-kit/v2'
import { transport } from '../api/client'
import { useAuthStore } from '../stores/auth'

// The shell's bell (AppScaffold's actions beside Search, signed in only):
// the account's notifications across its workspaces. A row of another
// workspace than the one open names it after its body; its link opens in
// that workspace (`?workspace=`). The panel's gear opens Settings →
// Notifications.
const router = useRouter()
const auth = useAuthStore()
const inbox = useNotificationInbox({
  api: transport,
  navigate: (path) => void router.push(path),
})
const workspaces = computed(() =>
  Object.fromEntries((auth.user?.workspaces ?? []).map((one) => [String(one.id), one.name])),
)
// Every event the server sends is maintenance's: due and overdue on a
// calendar, the digest with the Maintenance page's own glyph.
const eventIcons = {
  'maintenance.due': 'date',
  'maintenance.overdue': 'date',
  maintenance: 'tasks',
} as const
const labels = { emptyHint: 'Maintenance coming due and overdue shows up here.' }
</script>

<template>
  <NotificationBell
    :inbox="inbox"
    :workspaces="workspaces"
    :current-workspace="auth.activeWorkspaceId ? String(auth.activeWorkspaceId) : null"
    :event-icons="eventIcons"
    :labels="labels"
    @settings="router.push('/settings/notifications')"
  />
</template>
