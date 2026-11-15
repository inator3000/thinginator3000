<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  CreateTokenModal,
  InlineNotice,
  PasswordChangeButton,
  SettingsAccountPage,
  SettingsDialog,
  SettingsGroup,
  SettingsInvitesPage,
  SettingsRegistrationPage,
  SettingsRow,
  SettingsTokensPage,
  SettingsUsersPage,
  navIcons,
  requestFailureMessage,
  settingsSections,
  useInviteManager,
  usePasswordChange,
  useToast,
  useTokenManager,
  type KitInviteSettings,
  type SettingsDialogSection,
  type TokenCreatePayload,
} from '@inator/ui-kit/v2'
import { kit, transport } from '../../api/client'
import { newWorkspaceOpen, switchWorkspace } from '../../lib/workspaces'
import { useAuthStore } from '../../stores/auth'
import MemberInvites from './MemberInvites.vue'
import WorkspaceGeneral from './WorkspaceGeneral.vue'
import WorkspaceMembers from './WorkspaceMembers.vue'

// Settings as a dialog over the page, each page one flat URL (/settings/<key>)
// in the kit's groups: Account (Account, API tokens, Invites), Workspace for
// the workspace in use with its switcher (General, Members and, for its
// owners, Member invites), Instance for an admin (Users, Registration).
const auth = useAuthStore()
const router = useRouter()
const toast = useToast()
const origin = window.location.origin

const workspaces = computed(() =>
  (auth.user?.workspaces ?? []).map((one) => ({ id: String(one.id), name: one.name })),
)
const activeId = computed(() => String(auth.activeWorkspaceId ?? ''))
const active = computed(() =>
  auth.user?.workspaces.find((one) => String(one.id) === activeId.value),
)
const owner = computed(() => active.value?.role === 'owner')

// The Instance pages for an admin only; the server refuses their routes to anyone else.
const sections = computed<SettingsDialogSection[]>(() => [
  settingsSections.account,
  settingsSections.tokens,
  settingsSections.invites,
  {
    ...settingsSections.general,
    keywords: [...(settingsSections.general.keywords ?? []), 'currency', 'warranty', 'export'],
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

// The pages and stores hold the old workspace's data: the app starts over on
// the same Settings page in the other one.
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

function passwordChanged({ revokedApiTokens }: { revokedApiTokens: boolean }) {
  toast.success(
    revokedApiTokens
      ? 'Password changed. Other devices were signed out and API tokens revoked.'
      : 'Password changed. Other devices were signed out.',
  )
}

// ── API tokens: each acts in the workspace it was made in ──────────────
const tokens = useTokenManager({
  ...kit.tokens,
  // The backend refuses a token without the current password.
  create: (payload, context) => {
    if (payload.currentPassword === undefined) throw new Error('Enter your current password')
    return kit.tokens.create(payload, context)
  },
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
const workspaceNames = computed(
  () => new Map(workspaces.value.map((one) => [one.id, one.name] as const)),
)
function actsIn(workspaceId: unknown): string {
  return workspaceNames.value.get(String(workspaceId ?? '')) ?? 'a workspace you left'
}

// The kit's page has no current-password field: "+ Create token" opens the
// kit's dialog with one.
const creatingToken = ref(false)
async function createToken(payload: TokenCreatePayload) {
  const result = await tokens.create(payload)
  if (result.status === 'failed') {
    toast.error(tokens.createError.value || 'Token creation failed')
  } else if (result.status === 'applied') {
    creatingToken.value = false
    if (result.refresh.status === 'failed') {
      toast.warning('Token created, but the token list could not be refreshed.')
    }
  }
}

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
// What the admin set: whether this account may make invites and their default
// lifetime. Until it answers, the page's own; the server refuses the rest.
const inviteSettings = ref<KitInviteSettings | null>(null)
let inviteSettingsAsked = false
function askInviteSettings() {
  if (inviteSettingsAsked) return
  inviteSettingsAsked = true
  void kit.inviteSettings().then(
    (settings) => {
      inviteSettings.value = settings
    },
    () => {},
  )
}
// The kit's pages leave a failed create's message to the application.
watch(
  () => invites.createError.value,
  (message) => {
    if (message) toast.error(message)
  },
)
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
      <div v-if="section === 'account'" class="t-settings-stack">
        <SettingsAccountPage
          :user="{ name: auth.user?.username ?? '', email: auth.user?.email ?? undefined }"
        />
        <SettingsGroup title="Sign-in">
          <SettingsRow label="Password" description="Changing it signs out your other devices.">
            <PasswordChangeButton
              :manager="passwordChange"
              :username="auth.user?.username"
              offer-token-revocation
              @changed="passwordChanged"
            />
          </SettingsRow>
        </SettingsGroup>
      </div>
      <template v-else-if="section === 'tokens'">
        <!-- The kit's page draws an empty list when it could not load one. -->
        <InlineNotice v-if="tokens.loadError.value" tone="error">
          {{ tokens.loadError.value }}
          <template #actions>
            <Button size="small" :loading="tokens.loading.value" @click="tokens.load()">
              Try again
            </Button>
          </template>
        </InlineNotice>
        <SettingsTokensPage
          :manager="tokens"
          :base-url="origin"
          column-label="Workspace"
          :on-create="() => (creatingToken = true)"
        >
          <template #column="{ token }">{{ actsIn(token.workspace_id) }}</template>
        </SettingsTokensPage>
        <CreateTokenModal
          v-if="creatingToken"
          require-current-password
          :loading="tokens.creating.value"
          @close="creatingToken = false"
          @submit="createToken"
        />
      </template>
      <template v-else-if="section === 'invites'">
        <InlineNotice v-if="invites.loadError.value" tone="error">
          {{ invites.loadError.value }}
          <template #actions>
            <Button size="small" :loading="invites.loading.value" @click="invites.load()">
              Try again
            </Button>
          </template>
        </InlineNotice>
        <SettingsInvitesPage
          :manager="invites"
          :base-url="origin"
          code-prefix="THING"
          :can-create="inviteSettings?.can_create ?? true"
          :default-expiry="inviteSettings?.default_expires_in || '30d'"
          @vue:mounted="askInviteSettings"
        />
      </template>
      <WorkspaceGeneral v-else-if="section === 'general' && activeId" :id="activeId" />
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
      />
    </template>
  </SettingsDialog>
</template>

<style scoped>
.t-settings-stack {
  display: grid;
  gap: 22px;
  min-width: 0;
}
</style>
