<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { isApiError } from '@inator/ui-kit/api'
import {
  JoinWorkspaceDialog,
  type JoinWorkspaceStatus,
  requestFailureMessage,
  useModalRoute,
  useToast,
} from '@inator/ui-kit/v2'
import { api } from '../api/client'
import type { WorkspaceInvitePreview } from '../api/contracts'
import { ROLE_LABELS, switchWorkspace } from '../lib/workspaces'
import { useAuthStore } from '../stores/auth'

// /join/<code>: a workspace invite's link, opened signed in, is a dialog over
// the page the user is on: "Join <workspace> as <role>?". Accept joins and
// moves the app to it in place, with a toast; Decline goes back to the page.
// An invite that expired, was revoked or used says so with a single Close.
const route = useRoute()
const router = useRouter()
const modal = useModalRoute()
const auth = useAuthStore()
const toast = useToast()

const code = computed(() => (route.name === 'join' ? String(route.params.code ?? '') : ''))
const invite = ref<WorkspaceInvitePreview | null>(null)
const status = ref<JoinWorkspaceStatus>('loading')
const message = ref('')
const joining = ref(false)
// The workspace joined: Open goes there once the invite is used up.
const joined = ref<string | null>(null)
const joinError = ref('')

// The words stay as they were while the dialog goes out.
watch(
  code,
  async (next) => {
    if (!next) return
    invite.value = null
    joined.value = null
    status.value = 'loading'
    message.value = ''
    joinError.value = ''
    try {
      const preview = await api.workspaceInvite(next)
      if (code.value !== next) return
      invite.value = preview
      status.value = preview.already_member ? 'member' : 'open'
    } catch (error) {
      if (code.value !== next) return
      status.value = 'unavailable'
      // The server tells none of expired, revoked and used apart: the
      // dialog's own words name all three.
      message.value =
        isApiError(error) && error.status === 404
          ? ''
          : requestFailureMessage(error, 'This invite could not be read. Try again later.')
    }
  },
  { immediate: true },
)

// Already in it: open it, when its name tells which one it is.
async function open() {
  const name = invite.value?.workspace_name
  const same = (auth.user?.workspaces ?? []).filter((one) => one.name === name)
  const id = joined.value ?? (same.length === 1 ? same[0]?.id : null)
  if (id) await switchWorkspace(router, auth.setActiveWorkspace, String(id))
  else await modal.close()
}

async function accept() {
  if (!invite.value || joining.value) return
  joining.value = true
  joinError.value = ''
  try {
    const workspace = await api.acceptWorkspaceInvite(code.value)
    // Joined: the invite is used up whatever the switch does next.
    joined.value = workspace.id
    status.value = 'member'
    await auth.refreshMe()
    toast.success(`You joined ${workspace.name}`)
    // Edits kept on the page under it stop the switch: the dialog stays,
    // "Already in <workspace>" with Open.
    await switchWorkspace(router, auth.setActiveWorkspace, workspace.id)
  } catch (error) {
    joinError.value = requestFailureMessage(error, 'You could not join the workspace')
  } finally {
    joining.value = false
  }
}
</script>

<template>
  <JoinWorkspaceDialog
    :show="!!code"
    :status="status"
    :workspace="invite?.workspace_name"
    :role="invite ? ROLE_LABELS[invite.role].toLowerCase() : ''"
    :invited-by="invite?.invited_by ?? ''"
    :message="message"
    :busy="joining"
    :error="joinError"
    @accept="accept"
    @open="open"
    @decline="modal.close()"
  />
</template>
