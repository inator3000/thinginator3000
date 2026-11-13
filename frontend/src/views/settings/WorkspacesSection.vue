<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  EntityAvatar,
  SettingsGroup,
  SettingsRow,
  ToneChip,
  settingsPath,
} from '@inator/ui-kit/v2'
import { useAuthStore } from '../../stores/auth'
import { newWorkspaceOpen, ROLE_LABELS, switchWorkspace } from '../../lib/workspaces'

// Settings → Workspaces: the user's workspaces, the current one marked, a
// switch to each other one and the way to its own screen.
const auth = useAuthStore()
const router = useRouter()

const workspaces = computed(() =>
  (auth.user?.workspaces ?? []).map((one) => ({
    id: String(one.id),
    name: one.name,
    meta: `${ROLE_LABELS[one.role].toLowerCase()} · ${one.kind === 'personal' ? 'personal' : 'shared'}`,
    current: String(one.id) === String(auth.activeWorkspaceId ?? ''),
  })),
)

function select(id: string) {
  void switchWorkspace(router, auth.setActiveWorkspace, id)
}
</script>

<template>
  <SettingsGroup
    title="Your workspaces"
    :count="workspaces.length"
    description="Each workspace has its own things, places and classes. Switch between them from the account menu."
  >
    <template #actions>
      <Button size="small" variant="soft" @click="newWorkspaceOpen = true">New workspace</Button>
    </template>
    <SettingsRow v-for="one in workspaces" :key="one.id" :label="one.name">
      <template #icon>
        <EntityAvatar :name="one.name" :size="34" shape="rounded" tone="brand" />
      </template>
      <template #meta>{{ one.meta }}</template>
      <div class="t-workspace-actions">
        <ToneChip v-if="one.current" tone="brand" compact>current</ToneChip>
        <Button v-else size="small" @click="select(one.id)">Switch</Button>
        <Button
          size="small"
          variant="quiet"
          :to="settingsPath('/settings', 'workspaces', one.id)"
          :aria-label="`Manage ${one.name}`"
        >
          Manage
        </Button>
      </div>
    </SettingsRow>
  </SettingsGroup>
</template>

<style scoped>
.t-workspace-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
