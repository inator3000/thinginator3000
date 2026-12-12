<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  SettingsGroupAction,
  SettingsHeadParts,
  SettingsMembersPage,
  type SettingsMember,
  type SettingsMemberRoutes,
} from '@inator3000/ui-kit/v2'
import { api } from '../../api/client'
import type { WorkspaceMember, WorkspaceRole } from '../../api/contracts'
import WorkspaceInviteModal from '../../components/WorkspaceInviteModal.vue'

// Settings → Workspace → Members of the workspace in use: the kit's page over
// this workspace's routes. What a row may do is the server's (`can_remove`,
// `can_change_role`, their reasons). Thinginator brings someone in by a link
// they open signed in, not by their username: an owner's "+ Invite member"
// makes one (its pending ones are Member invites).
const props = defineProps<{ id: string; name: string; owner: boolean }>()

function member(one: WorkspaceMember): SettingsMember {
  return {
    id: one.user_id,
    username: one.username,
    role: one.role,
    joined: one.joined_at,
    last_seen: one.last_seen,
    avatar: one.avatar,
    you: one.you,
    can_remove: one.can_remove,
    can_change_role: one.can_change_role,
    reasons: {
      ...(one.reasons.remove ? { remove: one.reasons.remove } : {}),
      ...(one.reasons.change_role ? { change_role: one.reasons.change_role } : {}),
    },
  }
}

// A new object for another workspace: the page loads it again.
const routes = computed<SettingsMemberRoutes>(() => {
  const id = props.id
  return {
    members: async () => (await api.workspace(id)).members.map(member),
    setRole: async (one, role) =>
      member(await api.setMemberRole(id, one.id, role as WorkspaceRole)),
    remove: (one) => api.removeMember(id, one.id),
  }
})

const inviting = ref(false)
</script>

<template>
  <SettingsMembersPage :routes="routes" :workspace-name="name" avatars />
  <SettingsHeadParts v-if="owner">
    <template #actions>
      <SettingsGroupAction @click="inviting = true">+ Invite member</SettingsGroupAction>
    </template>
  </SettingsHeadParts>
  <WorkspaceInviteModal
    v-if="owner"
    v-model:show="inviting"
    :workspace-id="id"
    :workspace-name="name"
  />
</template>
