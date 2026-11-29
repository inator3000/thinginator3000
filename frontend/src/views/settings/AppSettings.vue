<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import { useRouter } from 'vue-router'
import {
  SettingsAccountPage,
  SettingsDialog,
  SettingsInvitesPage,
  SettingsRegistrationPage,
  SettingsSessionsPage,
  SettingsTokensPage,
  SettingsUsersPage,
  icons,
  navIcons,
  requestFailureMessage,
  settingsSections,
  useInviteManager,
  useAvatarUpload,
  usePasswordChange,
  useToast,
  useTokenManager,
  type SettingsDialogSection,
} from '@inator/ui-kit/v2'
import { kit, sso, transport } from '../../api/client'
import { newWorkspaceOpen, switchWorkspace } from '../../lib/workspaces'
import { useAuthStore } from '../../stores/auth'
import MemberInvites from './MemberInvites.vue'
import NotificationSettings from './NotificationSettings.vue'
import WorkspaceGeneral from './WorkspaceGeneral.vue'
import { GENERAL_ANCHORS } from '../../lib/settingsLinks'
import WorkspaceMembers from './WorkspaceMembers.vue'

// Preferences loads as it opens (its own chunk, as the page it was), not with the app.
const PreferencesSettings = defineAsyncComponent(() => import('./PreferencesSettings.vue'))
// Tags too: its Edit dialog (the icon picker) stays out of the app's first load.
const WorkspaceTags = defineAsyncComponent(() => import('./WorkspaceTags.vue'))

// Settings as a dialog over the page, each page one flat URL (/settings/<key>)
// in the kit's groups: Account (Account, Preferences: how dates and times are
// written, and Scan's sound; Notifications, API tokens, Invites),
// Security (Sessions: where the account is signed in),
// Workspace for the workspace in use with its switcher (General, Tags, Members
// and, for its owners, Member invites), Instance for an admin (Users, Registration).
const auth = useAuthStore()
const router = useRouter()
const toast = useToast()
const origin = window.location.origin

// Each with its picture (backend-kit workspace avatars), the initial without one.
const workspaces = computed(() =>
  (auth.user?.workspaces ?? []).map((one) => ({
    id: String(one.id),
    name: one.name,
    avatar: one.avatar ?? null,
  })),
)
const activeId = computed(() => String(auth.activeWorkspaceId ?? ''))
const active = computed(() =>
  auth.user?.workspaces.find((one) => String(one.id) === activeId.value),
)
const owner = computed(() => active.value?.role === 'owner')
// Owners and editors change the workspace's tags; a viewer sees them.
const editor = computed(() => active.value?.role === 'owner' || active.value?.role === 'editor')

// The Instance pages for an admin only; the server refuses their routes to anyone else.
const sections = computed<SettingsDialogSection[]>(() => [
  settingsSections.account,
  {
    ...settingsSections.preferences,
    keywords: [...settingsSections.preferences.keywords, 'scan', 'sound', 'beep'],
  },
  {
    ...settingsSections.notifications,
    keywords: [
      ...(settingsSections.notifications.keywords ?? []),
      'digest',
      'maintenance',
      // Its line names the notices' zone and links to Preferences, where it changes.
      'time zone',
      'ntfy',
    ],
  },
  settingsSections.tokens,
  settingsSections.invites,
  settingsSections.sessions,
  {
    ...settingsSections.general,
    keywords: [
      ...(settingsSections.general.keywords ?? []),
      'currency',
      'warranty',
      'warranties',
      'default search',
      'contents',
      'import',
      'export',
    ],
    // Each a link to its row (`/settings/general#default-search`), found by name.
    anchors: GENERAL_ANCHORS,
  },
  {
    key: 'tags',
    label: 'Tags',
    group: 'workspace',
    icon: icons.tag,
    keywords: ['tag', 'tags', 'nested', 'group', 'icon', 'colour', 'color'],
  },
  settingsSections.members,
  ...(owner.value
    ? [
        {
          key: 'member-invites',
          label: 'Member invites',
          group: 'workspace',
          icon: navIcons.invites,
          keywords: ['invite', 'link', 'join'],
        },
      ]
    : []),
  ...(auth.user?.is_admin ? [settingsSections.users, settingsSections.registration] : []),
])

// In place: the page under it goes to the Dashboard (its leave question
// first), and Settings opens again on the same page in the other workspace.
function selectWorkspace(id: string | number) {
  void switchWorkspace(
    router,
    auth.setActiveWorkspace,
    String(id),
    router.currentRoute.value.fullPath,
  )
}
const workspaceActions = [
  {
    key: 'new',
    label: 'New workspace',
    icon: navIcons.add,
    onSelect: () => {
      newWorkspaceOpen.value = true
    },
  },
]

// ── Account ────────────────────────────────────────────────────────────
// The kit owns POST /auth/password: it signs out every other browser session.
// API tokens survive unless the user ticks "Also revoke all API tokens".
const passwordChange = usePasswordChange({ api: transport })

// The account's picture (backend-kit avatars): the server crops, re-encodes
// and strips it; the menu and the members lists read it from /auth/me again.
const avatar = useAvatarUpload({ api: transport, onChange: () => void auth.refreshMe() })

function avatarChanged(url: string | null) {
  toast.success(url ? 'Picture saved' : 'Picture removed')
}

function passwordChanged({ revokedApiTokens }: { revokedApiTokens: boolean }) {
  toast.success(
    revokedApiTokens
      ? 'Password changed. Other devices were signed out and API tokens revoked.'
      : 'Password changed. Other devices were signed out.',
  )
}

// ── Sessions (backend-kit /auth/sessions) ─────────────────────────────
// This device signed itself out: the server already ended the session and
// expired its cookie; the app forgets its tokens and opens sign-in.
async function signedOut() {
  await auth.logout()
  await router.push('/login')
}

// ── API tokens: each acts in the workspace it was made for ─────────────
// The kit's page asks which workspace a new token is for (the open one
// preselected) and names each token's in its Workspace column; the list has
// the account's tokens of every workspace (backend token_every_workspace).
// The kit's page says a failed load, create or revoke; its Create dialog asks
// for no password (an OIDC account has none). A new token's reveal is the
// token alone: no quick start (its `#docs` slot is where a link to API docs
// goes once there are some).
const tokens = useTokenManager({
  ...kit.tokens,
  errorMessage: (error, operation) =>
    requestFailureMessage(
      error,
      operation === 'load'
        ? 'Failed to load API tokens'
        : operation === 'create'
          ? 'Token creation failed'
          : 'Token revocation failed',
    ),
})

// ── Invites: codes that make an account here ───────────────────────────
const invites = useInviteManager({
  ...kit.invites,
  errorMessage: (error, operation) =>
    requestFailureMessage(
      error,
      operation === 'load'
        ? 'Failed to load invite codes'
        : operation === 'create'
          ? 'Invite generation failed'
          : 'Invite revocation failed',
    ),
})
// Whether this account may create invites (what the admin set), read by the
// page as it opens and each time "+ New invite" opens.
const inviteSettings = () => kit.inviteSettings()
</script>

<template>
  <SettingsDialog
    :sections="sections"
    searchable
    :workspaces="workspaces"
    :active-workspace="activeId"
    :workspace-actions="workspaceActions"
    @select-workspace="selectWorkspace"
  >
    <template #default="{ section }">
      <SettingsAccountPage
        v-if="section === 'account'"
        :user="{ name: auth.user?.username ?? '', email: auth.user?.email ?? undefined }"
        :password="passwordChange"
        :sso="sso"
        :avatar="avatar"
        :avatar-url="auth.user?.avatar ?? null"
        :preferences="false"
        @password-changed="passwordChanged"
        @avatar-changed="avatarChanged"
      />
      <PreferencesSettings v-else-if="section === 'preferences'" />
      <NotificationSettings v-else-if="section === 'notifications'" />
      <SettingsTokensPage
        v-else-if="section === 'tokens'"
        :manager="tokens"
        :base-url="origin"
        :quick-start="false"
        :workspaces="workspaces"
        :active-workspace="activeId"
      />
      <SettingsInvitesPage
        v-else-if="section === 'invites'"
        :manager="invites"
        :base-url="origin"
        code-prefix="THING"
        :settings="inviteSettings"
      />
      <SettingsSessionsPage
        v-else-if="section === 'sessions'"
        :routes="kit.sessions"
        @signed-out="signedOut"
      />
      <WorkspaceGeneral v-else-if="section === 'general' && activeId" :id="activeId" />
      <WorkspaceTags v-else-if="section === 'tags' && activeId" :id="activeId" :can-edit="editor" />
      <WorkspaceMembers
        v-else-if="section === 'members' && activeId"
        :id="activeId"
        :name="active?.name ?? ''"
        :owner="owner"
      />
      <MemberInvites
        v-else-if="section === 'member-invites' && owner"
        :id="activeId"
        :name="active?.name ?? ''"
      />
      <SettingsUsersPage
        v-else-if="section === 'users' && auth.user?.is_admin"
        :routes="kit.admin"
        :current-user-id="auth.user?.id"
        :base-url="origin"
        reset-path="/reset-password"
      />
      <SettingsRegistrationPage
        v-else-if="section === 'registration' && auth.user?.is_admin"
        :routes="kit.admin"
        :sso="sso"
      />
    </template>
  </SettingsDialog>
</template>
