<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  SettingsDialog,
  ToneChip,
  settingsLocation,
  type SettingsDialogSection,
} from '@inator/ui-kit/v2'
import { useAuthStore } from '../../stores/auth'
import AccountSection from './AccountSection.vue'
import AdminSection from './AdminSection.vue'
import InvitesSection from './InvitesSection.vue'
import TokensSection from './TokensSection.vue'
import WorkspaceScreen from './WorkspaceScreen.vue'
import WorkspacesSection from './WorkspacesSection.vue'

// Settings as a dialog over the page: /settings/<section>[/<workspace id>].
const auth = useAuthStore()
const route = useRoute()

// Admin is listed for admins only; the server refuses its routes to anyone else.
const sections = computed<SettingsDialogSection[]>(() => [
  { key: 'account', label: 'Account', keywords: ['profile', 'password', 'email'] },
  {
    key: 'workspaces',
    label: 'Workspaces',
    keywords: ['members', 'invite', 'currency', 'export', 'delete', 'leave'],
  },
  { key: 'tokens', label: 'API tokens', keywords: ['token', 'api', 'integration'] },
  { key: 'invites', label: 'Invites', keywords: ['invite', 'code', 'register', 'sign up'] },
  ...(auth.user?.is_admin
    ? [
        {
          key: 'admin',
          label: 'Admin',
          keywords: ['users', 'accounts', 'registration', 'password reset', 'disable'],
        },
      ]
    : []),
])

// A workspace's screen is headed by its name: the one in the account menu
// until its own answer comes (a renamed one), the id's otherwise.
const loadedName = ref('')
const sub = computed(() => settingsLocation(route.path, '/settings').sub)
watch(sub, () => {
  loadedName.value = ''
})
const workspaceName = computed(() => {
  if (!sub.value) return undefined
  if (loadedName.value) return loadedName.value
  return auth.user?.workspaces.find((one) => String(one.id) === sub.value)?.name ?? 'Workspace'
})
const subIsCurrent = computed(
  () => !!sub.value && sub.value === String(auth.activeWorkspaceId ?? ''),
)
</script>

<template>
  <SettingsDialog :sections="sections" searchable :sub-label="workspaceName">
    <template #heading="{ section }">
      <ToneChip v-if="section === 'workspaces' && subIsCurrent" tone="brand" compact
        >current</ToneChip
      >
    </template>
    <template #default="{ section, sub: screen }">
      <AccountSection v-if="section === 'account'" />
      <WorkspaceScreen
        v-else-if="section === 'workspaces' && screen"
        :id="screen"
        @named="loadedName = $event"
      />
      <WorkspacesSection v-else-if="section === 'workspaces'" />
      <TokensSection v-else-if="section === 'tokens'" />
      <InvitesSection v-else-if="section === 'invites'" />
      <AdminSection v-else-if="section === 'admin' && auth.user?.is_admin" />
    </template>
  </SettingsDialog>
</template>
