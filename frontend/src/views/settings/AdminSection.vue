<script setup lang="ts">
import { AdminInviteSettings, AdminUsersPanel, type KitAdminUser } from '@inator/ui-kit/v2'
import { useRouter } from 'vue-router'
import { kit } from '../../api/client'
import { useAuthStore } from '../../stores/auth'

// Settings → Admin, for admins only: the accounts on this Thinginator and how
// new ones are made. Deleting an account is not offered: its workspaces and
// things have no other owner to go to.
const auth = useAuthStore()
const router = useRouter()
const baseUrl = window.location.origin

// Without the role the section is gone: the caller's own row went back to
// a plain account.
async function changed(user: KitAdminUser) {
  if (String(user.id) !== String(auth.user?.id) || user.is_admin) return
  await auth.refreshMe()
  await router.replace('/settings/account')
}
</script>

<template>
  <p class="t-settings-lede">
    Everyone with an account here, and who may make one. Only admins see this section.
  </p>
  <AdminUsersPanel
    :routes="kit.admin"
    :current-user-id="auth.user?.id"
    :base-url="baseUrl"
    reset-path="/reset-password"
    @changed="changed"
  />
  <AdminInviteSettings :routes="kit.admin" />
</template>
