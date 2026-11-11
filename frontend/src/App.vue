<script setup lang="ts">
import { computed } from 'vue'
import { isNavigationFailure, NavigationFailureType, useRoute, useRouter } from 'vue-router'
import { AppScaffold, InlineNotice, menuItem, navIcons } from '@inator/ui-kit/v2'
import '@inator/ui-kit/style/core.css'
import { useAuthStore } from './stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const isPublic = computed(() => !!route.meta.public)
// Lists join the menu with their page.
const nav = [
  menuItem('Dashboard', '/', navIcons.dashboard),
  menuItem('Things', '/things', navIcons.inventory),
  menuItem('Places', '/places', navIcons.home),
  menuItem('Classes', '/classes', navIcons.categories),
]
const bottomNav = [
  menuItem('Settings', '/settings', navIcons.settings),
  menuItem('Sign out', '__logout', navIcons.logout),
]
// The account block at the sidebar's foot: the user, and the workspaces to switch between.
const account = computed(() => (auth.user ? { name: auth.user.username } : undefined))
const workspaces = computed(() =>
  (auth.user?.workspaces ?? []).map((one) => ({ id: String(one.id), name: one.name })),
)
// The pages and stores hold the old workspace's data, so a switch starts over on the Dashboard.
// The open page's leave question comes first: kept edits stay in the workspace they belong to.
async function selectWorkspace(id: string | number) {
  const failure = await router.push('/')
  if (failure && !isNavigationFailure(failure, NavigationFailureType.duplicated)) return
  auth.setActiveWorkspace(String(id))
  window.location.assign('/')
}
const brandColors = { primary: '#ff7a1a', primaryHover: '#ff9a4d', primaryPressed: '#e85d04' }
</script>

<template>
  <AppScaffold
    :authenticated="auth.isAuthenticated"
    :public-page="isPublic"
    :nav="nav"
    :bottom-nav="bottomNav"
    :sign-out="auth.logout"
    :account="account"
    :workspaces="workspaces"
    :active-workspace="auth.activeWorkspaceId ?? undefined"
    @select-workspace="selectWorkspace"
    brand-name="Thing"
    :brand-colors="brandColors"
  >
    <template #public><router-view /></template>
    <InlineNotice v-if="auth.sessionError" class="app-session-notice" tone="warning">
      {{ auth.sessionError }}
    </InlineNotice>
    <router-view />
  </AppScaffold>
</template>

<style scoped>
.app-session-notice {
  margin: 16px;
}
</style>
