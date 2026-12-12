<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { isApiError } from '@inator3000/ui-kit/api'
import {
  JoinWorkspaceDialog,
  type JoinWorkspaceStatus,
  requestFailureMessage,
  useModalRoute,
  useToast,
} from '@inator3000/ui-kit/v2'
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
    joining.value = false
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
const known = (id: string) => (auth.user?.workspaces ?? []).some((one) => String(one.id) === id)

async function open() {
  joinError.value = ''
  let id = joined.value
  if (id && !known(id)) {
    // Joined, but the list of workspaces was not read again then.
    await auth.refreshMe().catch(() => undefined)
    if (!known(id)) {
      joinError.value = 'Your workspaces could not be loaded. Try again.'
      return
    }
  }
  if (!id) {
    const same = (auth.user?.workspaces ?? []).filter(
      (one) => one.name === invite.value?.workspace_name,
    )
    id = same.length === 1 && same[0] ? String(same[0].id) : null
  }
  if (id) await switchWorkspace(router, auth.setActiveWorkspace, id)
  else await modal.close()
}

async function accept() {
  // No code: the route has left /join, the dialog is going out.
  if (!invite.value || joining.value || !code.value) return
  joining.value = true
  // Busy until it closes: only a stop that keeps it open frees the buttons.
  let staysOpen = true
  joinError.value = ''
  try {
    let workspace: Awaited<ReturnType<typeof api.acceptWorkspaceInvite>>
    try {
      workspace = await api.acceptWorkspaceInvite(code.value)
    } catch (error) {
      joinError.value = requestFailureMessage(error, 'You could not join the workspace')
      return
    }
    // Joined: the invite is used up whatever happens next. From here on a
    // stop leaves the dialog as "Already in <workspace>" with Open.
    joined.value = workspace.id
    try {
      await auth.refreshMe()
    } catch {
      status.value = 'member'
      joinError.value = `You joined ${workspace.name}, but your workspaces could not be loaded. Open it to try again.`
      return
    }
    toast.success(`You joined ${workspace.name}`)
    // Edits kept on the page under it stop the switch.
    if (await switchWorkspace(router, auth.setActiveWorkspace, workspace.id)) staysOpen = false
    else status.value = 'member'
  } finally {
    if (staysOpen) joining.value = false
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
