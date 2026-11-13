<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardContent,
  InlineNotice,
  Loading,
  PageHeader,
  PageShell,
  requestFailureMessage,
} from '@inator/ui-kit/v2'
import { api } from '../../api/client'
import type { WorkspaceInvitePreview } from '../../api/contracts'
import { formatDate } from '../../lib/things'
import { ROLE_LABELS, switchWorkspace } from '../../lib/workspaces'
import { useAuthStore } from '../../stores/auth'

// /join/<code>: a workspace invite's link, opened signed in. It says which
// workspace and role, and joins on the user's word.
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const code = String(route.params.code ?? '')
const invite = ref<WorkspaceInvitePreview | null>(null)
const loadError = ref('')
const joining = ref(false)
const joinError = ref('')

onMounted(async () => {
  try {
    invite.value = await api.workspaceInvite(code)
  } catch (error) {
    loadError.value = requestFailureMessage(error, 'This invite could not be read')
  }
})

async function join() {
  joining.value = true
  joinError.value = ''
  try {
    const workspace = await api.acceptWorkspaceInvite(code)
    await auth.refreshMe()
    await switchWorkspace(router, auth.setActiveWorkspace, workspace.id)
  } catch (error) {
    joinError.value = requestFailureMessage(error, 'You could not join the workspace')
  } finally {
    joining.value = false
  }
}
</script>

<template>
  <PageShell>
    <PageHeader title="Join a workspace" />
    <InlineNotice v-if="loadError" tone="error">
      {{ loadError }}
      It may have been used, revoked or expired; ask for a new one.
    </InlineNotice>
    <Loading v-else-if="!invite" label="Reading the invite" />
    <Card v-else>
      <CardContent>
        <p v-if="invite.already_member" class="t-join__text">
          You are already a member of <strong>{{ invite.workspace_name }}</strong>.
        </p>
        <p v-else class="t-join__text">
          <template v-if="invite.invited_by">{{ invite.invited_by }} invites you</template>
          <template v-else>You are invited</template>
          to <strong>{{ invite.workspace_name }}</strong> as
          {{ ROLE_LABELS[invite.role].toLowerCase() }}. The invite expires
          {{ formatDate(invite.expires_at) }}.
        </p>
        <InlineNotice v-if="joinError" tone="error">{{ joinError }}</InlineNotice>
        <div class="t-join__actions">
          <Button to="/">Not now</Button>
          <Button v-if="!invite.already_member" variant="primary" :loading="joining" @click="join">
            Join {{ invite.workspace_name }}
          </Button>
        </div>
      </CardContent>
    </Card>
  </PageShell>
</template>

<style scoped>
.t-join__text {
  margin: 0 0 16px;
  line-height: 1.5;
}
.t-join__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 16px;
}
</style>
