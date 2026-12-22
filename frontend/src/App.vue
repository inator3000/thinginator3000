<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  AppScaffold,
  BrandFooter,
  icons,
  InlineNotice,
  menuItem,
  navIcons,
  PageRouterView,
  provideAccountAvatars,
} from '@inator3000/ui-kit/v2'
import '@inator3000/ui-kit/style/core.css'
import AppBell from './components/AppBell.vue'
import DemoNotice from './components/demo/DemoNotice.vue'
import { isDemo, loadDemo } from './lib/demo'
import JoinWorkspace from './components/JoinWorkspace.vue'
import { searchSources } from './lib/globalSearch'
import NewWorkspaceModal from './components/NewWorkspaceModal.vue'
import {
  maintenanceBadge,
  refreshMaintenanceSummary,
  resetMaintenanceSummary,
} from './lib/maintenanceSummary'
import { images } from './lib/files'
import { newWorkspaceOpen, switchWorkspace } from './lib/workspaces'
import { useAuthStore } from './stores/auth'
import AppSettings from './views/settings/AppSettings.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
// A public demo (THING_DEMO=1) says so above the account; GET /demo tells.
onMounted(() => void loadDemo())
// Every avatar loads its picture with the API's credentials, as photos do.
provideAccountAvatars(images)

const isPublic = computed(() => !!route.meta.public)
// Lists join the menu with their page. On a phone the four marked ones are
// the tab bar's tabs; Labels, Classes, Tags, the account, Settings and Sign
// out are in More.
// Preferences are a section of Settings (/settings/preferences).
const tab = { phoneTab: true }
const nav = [
  menuItem('Dashboard', '/', navIcons.dashboard, tab),
  menuItem('Things', '/things', navIcons.inventory, tab),
  menuItem('Lists', '/lists', navIcons.lists, tab),
  // Its badge: the overdue entries and what the unmuted rules find.
  menuItem('Maintenance', '/maintenance', navIcons.tasks, { badge: maintenanceBadge, ...tab }),
  // Printing labels: the Niimbot printer, the templates, a batch to print.
  menuItem('Labels', '/labels', icons.tag),
  menuItem('Classes', '/classes', navIcons.classes),
  // The workspace's tags as a tree, with each one's icon and color.
  menuItem('Tags', '/tags', navIcons.categories),
]
const bottomNav = [
  menuItem('Settings', '/settings', navIcons.settings),
  menuItem('Sign out', '__logout', navIcons.logout),
]
// "/" or Ctrl K on any page, the magnifier in the phone bar: the sidebar's
// pages, Preferences (a section of Settings, not of the sidebar) and Settings.
const search = searchSources([
  ...nav,
  menuItem('Preferences', '/settings/preferences', navIcons.preferences),
  bottomNav[0]!,
])
// The account block at the sidebar's foot: the user, and the workspaces to switch between.
const account = computed(() =>
  auth.user ? { name: auth.user.username, avatar: auth.user.avatar } : undefined,
)
// Each with its picture (backend-kit workspace avatars), the initial without one.
const workspaces = computed(() =>
  (auth.user?.workspaces ?? []).map((one) => ({
    id: String(one.id),
    name: one.name,
    avatar: one.avatar ?? null,
  })),
)
// Under the workspaces in the account menu. No "…": the menu's words name the place.
// Managed in Settings → Workspace, whose switcher also makes a new one.
const workspaceNav = [menuItem('Manage workspaces', '/settings/general', navIcons.workspaces)]
// The badge reads again on every page and workspace; signed out, it is empty.
watch(
  () => [auth.isAuthenticated, auth.activeWorkspaceId, route.fullPath] as const,
  ([signedIn]) => {
    if (signedIn && !isPublic.value) void refreshMaintenanceSummary()
    else resetMaintenanceSummary()
  },
  { immediate: true },
)
function selectWorkspace(id: string | number) {
  void switchWorkspace(router, auth.setActiveWorkspace, String(id))
}
// Under the version: where this app's source is, and the licences of what it bundles.
const SOURCE_URL = 'https://github.com/inator3000/thinginator3000'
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
    :workspace-nav="workspaceNav"
    :search="search"
    search-namespace="thinginator"
    search-placeholder="Search things, places, lists…"
    @select-workspace="selectWorkspace"
    brand-name="Thing"
    :brand-colors="brandColors"
    phone-tabs
    phone-tabs-more="always"
    phone-tabs-style="floating"
  >
    <template #public><router-view /></template>
    <template #actions><AppBell /></template>
    <!-- A public demo's line (THING_DEMO=1) above the account: in the sidebar,
         on a phone at the top of More; nothing otherwise. -->
    <template v-if="isDemo" #notice="{ collapsed }"><DemoNotice :collapsed="collapsed" /></template>
    <template #footer>
      <BrandFooter />
      <div class="app-source">
        <a :href="SOURCE_URL" target="_blank" rel="noopener">source</a>
        ·
        <a href="/third-party-licenses.txt" target="_blank">licences</a>
      </div>
    </template>
    <InlineNotice v-if="auth.sessionError" class="app-session-notice" tone="warning">
      {{ auth.sessionError }}
    </InlineNotice>
    <PageRouterView />
    <AppSettings />
    <!-- Settings → Workspaces' "New workspace" opens it over the dialog. -->
    <NewWorkspaceModal v-model:show="newWorkspaceOpen" />
    <!-- An invite's link, /join/<code>. -->
    <JoinWorkspace />
  </AppScaffold>
</template>

<style scoped>
.app-session-notice {
  margin: 16px;
}

/* One more line of the kit's credits, drawn as they are: BrandFooter takes no
   links of the app's. */
.app-source {
  font-size: 11px;
  line-height: 1.6;
}
.app-source a {
  color: inherit;
  text-decoration: none;
}
.app-source a:focus-visible {
  outline: 2px solid color-mix(in srgb, currentColor 45%, transparent);
  outline-offset: 2px;
  border-radius: 3px;
}
</style>
