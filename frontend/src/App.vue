<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { AppScaffold, InlineNotice, menuItem, navIcons } from '@inator/ui-kit/v2'
import '@inator/ui-kit/style/core.css'
import { useAuthStore } from './stores/auth'

const route = useRoute()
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
const brandColors = { primary: '#ff7a1a', primaryHover: '#ff9a4d', primaryPressed: '#e85d04' }
</script>

<template>
  <AppScaffold
    :authenticated="auth.isAuthenticated"
    :public-page="isPublic"
    :nav="nav"
    :bottom-nav="bottomNav"
    :sign-out="auth.logout"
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
