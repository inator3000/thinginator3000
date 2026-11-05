<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AppScaffold, createInatorTheme, InlineNotice, menuItem, navIcons } from '@inator/ui-kit'
import { Toaster } from '@inator/ui-kit/v2'
import '@inator/ui-kit/style/core.css'
import { useAuthStore } from './stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const isPublic = computed(() => !!route.meta.public)
// Lists join the menu with their page.
const menuOptions = [
  menuItem('Dashboard', '/', navIcons.dashboard),
  menuItem('Things', '/things', navIcons.inventory),
  menuItem('Places', '/places', navIcons.home),
  menuItem('Classes', '/classes', navIcons.categories),
]
const bottomMenuOptions = [
  menuItem('Settings', '/settings', navIcons.settings),
  menuItem('Sign out', '__logout', navIcons.logout),
]

const themeOverrides = createInatorTheme({
  primary: '#ff7a1a',
  primaryHover: '#ff9a4d',
  primaryPressed: '#e85d04',
})

async function onMenuSelect(key: string) {
  await router.push(key)
}
</script>

<template>
  <AppScaffold
    :authenticated="auth.isAuthenticated"
    :public-page="isPublic"
    :menu-options="menuOptions"
    :bottom-menu-options="bottomMenuOptions"
    :sign-out="auth.logout"
    brand-name="Thing"
    :theme-overrides="themeOverrides"
    @menu-select="onMenuSelect"
  >
    <template #public><router-view /></template>
    <InlineNotice v-if="auth.sessionError" class="app-session-notice" tone="warning">
      {{ auth.sessionError }}
    </InlineNotice>
    <router-view />
    <Toaster />
  </AppScaffold>
</template>

<style scoped>
.app-session-notice {
  margin: 16px;
}
</style>
