<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  ComboBox,
  EntityAvatar,
  InlineNotice,
  Loading,
  NumberInput,
  Select,
  SettingsDangerZone,
  SettingsGroup,
  SettingsRow,
  TextInput,
  ToneChip,
  requestFailureMessage,
  useConfirmAction,
  useMediaQuery,
  useToast,
} from '@inator/ui-kit/v2'
import { api } from '../../api/client'
import type { WorkspaceDetail, WorkspaceMember, WorkspaceRole } from '../../api/contracts'
import DeleteWorkspaceModal from '../../components/DeleteWorkspaceModal.vue'
import ExportModal from '../../components/ExportModal.vue'
import WorkspaceInviteModal from '../../components/WorkspaceInviteModal.vue'
import { currencyChoices } from '../../lib/currency'
import { agoText, formatDate } from '../../lib/things'
import { contentsSummary, ROLE_LABELS, ROLE_OPTIONS, switchWorkspace } from '../../lib/workspaces'
import { useAuthStore } from '../../stores/auth'
import { useSettingsStore } from '../../stores/settings'

// Settings → Workspaces → one workspace: its name, default currency and
// warranty windows, what
// is in it, its members and pending invites, and leaving or deleting it.
// Owners change it; the others see it.
const props = defineProps<{ id: string }>()
const emit = defineEmits<{ named: [name: string] }>()

const auth = useAuthStore()
const settings = useSettingsStore()
const router = useRouter()
const toast = useToast()
const confirmAction = useConfirmAction()
// A phone has no room beside a field: the wide controls go under their words.
const phone = useMediaQuery('(max-width: 767px)')
const wideLayout = computed(() => (phone.value ? 'stacked' : 'inline'))

const detail = ref<WorkspaceDetail | null>(null)
const loadError = ref('')
const loading = ref(false)

const owner = computed(() => detail.value?.role === 'owner')
const canExport = computed(() => detail.value?.role === 'owner' || detail.value?.role === 'editor')
const current = computed(() => props.id === String(auth.activeWorkspaceId ?? ''))
const summary = computed(() => (detail.value ? contentsSummary(detail.value.contents) : ''))

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const answer = await api.workspace(props.id)
    detail.value = answer
    name.value = answer.name
    soonDays.value = answer.warranty_soon_days
    endedDays.value = answer.warranty_ended_days
    emit('named', answer.name)
  } catch (error) {
    loadError.value = requestFailureMessage(error, 'The workspace could not be loaded')
  } finally {
    loading.value = false
  }
}
watch(
  () => props.id,
  () => {
    detail.value = null
    void load()
  },
  { immediate: true },
)

// ── General ────────────────────────────────────────────────────────────
const name = ref('')
const savingName = ref(false)
const nameError = ref('')
const nameChanged = computed(
  () => !!detail.value && !!name.value.trim() && name.value.trim() !== detail.value.name,
)

async function saveName() {
  if (!detail.value || !nameChanged.value || savingName.value) return
  savingName.value = true
  nameError.value = ''
  try {
    const saved = await api.updateWorkspace(props.id, { name: name.value.trim() })
    detail.value = { ...detail.value, name: saved.name }
    name.value = saved.name
    emit('named', saved.name)
    await auth.refreshMe()
    toast.success('Workspace renamed')
  } catch (error) {
    nameError.value = requestFailureMessage(error, 'The name could not be saved')
  } finally {
    savingName.value = false
  }
}

const currencies = computed(() => currencyChoices(detail.value?.default_currency))
const savingCurrency = ref(false)

async function pickCurrency(value: string | string[] | null) {
  if (!detail.value || !owner.value || typeof value !== 'string') return
  if (value === detail.value.default_currency) return
  savingCurrency.value = true
  try {
    await api.updateWorkspace(props.id, { default_currency: value })
    detail.value = { ...detail.value, default_currency: value }
    if (current.value) settings.adoptDefaultCurrency(value)
    toast.success(`New prices are in ${value} unless you pick another`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The default currency could not be saved'))
  } finally {
    savingCurrency.value = false
  }
}

// How many days before its end a warranty "ends soon" (amber, and on the
// dashboard), and how many days after it an ended one stays on the dashboard.
type WarrantyWindow = 'warranty_soon_days' | 'warranty_ended_days'
const WARRANTY_WINDOW_MAX = 365
const soonDays = ref<number | null>(null)
const endedDays = ref<number | null>(null)
const savingWindow = ref<WarrantyWindow | null>(null)

function windowDraft(field: WarrantyWindow): number | null {
  return field === 'warranty_soon_days' ? soonDays.value : endedDays.value
}

function windowChanged(field: WarrantyWindow): boolean {
  const days = windowDraft(field)
  return !!detail.value && days !== null && days !== detail.value[field]
}

/** The draft within 0..365 whole days, as the field itself makes it on blur. */
function clampWindow(field: WarrantyWindow): number | null {
  const draft = windowDraft(field)
  if (draft === null) return null
  const days = Math.min(WARRANTY_WINDOW_MAX, Math.max(0, Math.round(draft)))
  if (field === 'warranty_soon_days') soonDays.value = days
  else endedDays.value = days
  return days
}

async function saveWindow(field: WarrantyWindow) {
  // Enter submits without a blur: the field has not clamped what was typed yet.
  const days = clampWindow(field)
  if (!detail.value || !owner.value || !windowChanged(field) || days === null) return
  if (savingWindow.value) return
  savingWindow.value = field
  try {
    await api.updateWorkspace(props.id, { [field]: days })
    detail.value = { ...detail.value, [field]: days }
    if (current.value) {
      settings.adoptWarrantyWindows(
        detail.value.warranty_soon_days,
        detail.value.warranty_ended_days,
      )
    }
    toast.success(
      field === 'warranty_soon_days'
        ? `Warranties now end soon ${days} ${days === 1 ? 'day' : 'days'} before`
        : days
          ? `Ended warranties now stay on the dashboard ${days} ${days === 1 ? 'day' : 'days'}`
          : 'Ended warranties now leave the dashboard at once',
    )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The warranty setting could not be saved'))
  } finally {
    savingWindow.value = null
  }
}

function daysText(days: number, after = ''): string {
  return `${days} ${days === 1 ? 'day' : 'days'}${after}`
}

const exporting = ref(false)

// ── Members ────────────────────────────────────────────────────────────
const inviting = ref(false)
const busyMember = ref<string | null>(null)

function memberMeta(member: WorkspaceMember): string {
  return member.joined_at ? `joined ${formatDate(member.joined_at)}` : 'member'
}

/** An owner changes another member's role; their own and the personal owner's stay. */
function editable(member: WorkspaceMember): boolean {
  return owner.value && !member.you && !member.personal_owner
}

async function changeRole(member: WorkspaceMember, role: WorkspaceRole | null) {
  if (!role || role === member.role || !detail.value) return
  busyMember.value = member.user_id
  try {
    const saved = await api.setMemberRole(props.id, member.user_id, role)
    detail.value = {
      ...detail.value,
      members: detail.value.members.map((one) => (one.user_id === saved.user_id ? saved : one)),
    }
    toast.success(`${member.username} is now ${ROLE_LABELS[role].toLowerCase()}`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The role could not be changed'))
  } finally {
    busyMember.value = null
  }
}

async function removeMember(member: WorkspaceMember) {
  const yes = await confirmAction({
    title: `Remove ${member.username}?`,
    content: `${member.username} loses access to ${detail.value?.name}. Their API tokens for it stop working.`,
    confirmLabel: 'Remove',
    tone: 'danger',
  })
  if (!yes) return
  busyMember.value = member.user_id
  try {
    await api.removeMember(props.id, member.user_id)
    toast.success(`${member.username} removed`)
    await load()
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The member could not be removed'))
  } finally {
    busyMember.value = null
  }
}

const busyInvite = ref<string | null>(null)

async function revokeInvite(inviteId: string) {
  busyInvite.value = inviteId
  try {
    await api.revokeWorkspaceInvite(props.id, inviteId)
    toast.success('Invite revoked')
    await load()
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The invite could not be revoked'))
  } finally {
    busyInvite.value = null
  }
}

// ── Danger zone ────────────────────────────────────────────────────────
const leaveReason = computed(() => {
  switch (detail.value?.leave_blocked) {
    case 'personal':
      return 'Your personal workspace is always yours.'
    case 'last_owner':
      return 'You are the only owner. Make another member an owner first.'
    default:
      return 'You lose access to it; its owners can invite you again.'
  }
})
const deleteReason = computed(() => {
  switch (detail.value?.delete_blocked) {
    case 'personal':
      return 'Your personal workspace cannot be deleted.'
    case 'not_owner':
      return 'Only its owners can delete it.'
    default:
      return `Deletes ${summary.value} for every member. This can’t be undone.`
  }
})

/** Out of the workspace: the app starts over in another one, or the list again. */
async function gone() {
  // Asked before the refresh: it moves the active workspace off the gone one.
  const wasCurrent = current.value
  await auth.refreshMe()
  if (wasCurrent) {
    const next = auth.user?.default_workspace_id ?? auth.user?.workspaces[0]?.id
    if (next) {
      await switchWorkspace(router, auth.setActiveWorkspace, String(next))
      return
    }
  }
  await router.replace('/settings/workspaces')
}

const leaving = ref(false)

async function leave() {
  const me = detail.value?.members.find((one) => one.you)
  if (!detail.value || !me) return
  const yes = await confirmAction({
    title: `Leave ${detail.value.name}?`,
    content:
      'You lose access to its things, places and classes, and your API tokens for it stop working.',
    confirmLabel: 'Leave',
    tone: 'danger',
  })
  if (!yes) return
  leaving.value = true
  try {
    await api.removeMember(props.id, me.user_id)
    toast.success(`You left ${detail.value.name}`)
    await gone()
  } catch (error) {
    toast.error(requestFailureMessage(error, 'You could not leave the workspace'))
  } finally {
    leaving.value = false
  }
}

const deleting = ref(false)
const deleteBusy = ref(false)
const deleteError = ref('')

async function remove(typed: string) {
  if (!detail.value) return
  deleteBusy.value = true
  deleteError.value = ''
  try {
    const deletedName = detail.value.name
    await api.deleteWorkspace(props.id, typed)
    deleting.value = false
    toast.success(`${deletedName} deleted`)
    await gone()
  } catch (error) {
    deleteError.value = requestFailureMessage(error, 'The workspace could not be deleted')
  } finally {
    deleteBusy.value = false
  }
}

function openDelete() {
  deleteError.value = ''
  deleting.value = true
}
</script>

<template>
  <Loading v-if="loading && !detail" label="Loading the workspace" />
  <InlineNotice v-else-if="loadError && !detail" tone="error">
    {{ loadError }}
    <template #actions>
      <Button size="small" @click="load">Try again</Button>
    </template>
  </InlineNotice>
  <template v-else-if="detail">
    <SettingsGroup title="General">
      <SettingsRow
        label="Name"
        description="Shown in the account menu and to every member."
        control-id="t-workspace-name"
        :layout="owner ? wideLayout : 'inline'"
      >
        <form v-if="owner" class="t-workspace-name" @submit.prevent="saveName">
          <TextInput id="t-workspace-name" v-model="name" :maxlength="80" :disabled="savingName" />
          <Button
            v-if="nameChanged"
            type="submit"
            size="small"
            variant="primary"
            :loading="savingName"
          >
            Save
          </Button>
        </form>
        <span v-else class="t-workspace-value">{{ detail.name }}</span>
      </SettingsRow>
      <InlineNotice v-if="nameError" tone="error">{{ nameError }}</InlineNotice>
      <SettingsRow
        label="Default currency"
        :layout="wideLayout"
        :description="
          owner
            ? 'New things, imports and maintenance costs use it when no currency is given. Prices are never converted.'
            : 'The workspace’s owners change it.'
        "
      >
        <ComboBox
          :model-value="detail.default_currency"
          :options="currencies"
          :disabled="savingCurrency || !owner"
          aria-label="Default currency"
          @update:model-value="pickCurrency"
        />
      </SettingsRow>
      <SettingsRow
        label="Warranty ends soon"
        :layout="owner ? wideLayout : 'inline'"
        :description="
          owner
            ? 'A warranty turns amber and shows on the dashboard this many days before it ends.'
            : 'The workspace’s owners change it.'
        "
      >
        <form
          v-if="owner"
          class="t-workspace-days"
          @submit.prevent="saveWindow('warranty_soon_days')"
        >
          <NumberInput
            v-model="soonDays"
            :min="0"
            :max="WARRANTY_WINDOW_MAX"
            :precision="0"
            suffix="days before"
            :disabled="savingWindow === 'warranty_soon_days'"
            aria-label="Warranty ends soon, days before"
          />
          <Button
            v-if="windowChanged('warranty_soon_days')"
            type="submit"
            size="small"
            variant="primary"
            :loading="savingWindow === 'warranty_soon_days'"
          >
            Save
          </Button>
        </form>
        <span v-else class="t-workspace-value">{{
          daysText(detail.warranty_soon_days, ' before')
        }}</span>
      </SettingsRow>
      <SettingsRow
        label="Keep ended warranties on the dashboard"
        :layout="owner ? wideLayout : 'inline'"
        :description="
          owner
            ? 'How many days an ended warranty stays in Warranties ending; 0 shows none.'
            : 'The workspace’s owners change it.'
        "
      >
        <form
          v-if="owner"
          class="t-workspace-days"
          @submit.prevent="saveWindow('warranty_ended_days')"
        >
          <NumberInput
            v-model="endedDays"
            :min="0"
            :max="WARRANTY_WINDOW_MAX"
            :precision="0"
            suffix="days"
            :disabled="savingWindow === 'warranty_ended_days'"
            aria-label="Keep ended warranties on the dashboard, days"
          />
          <Button
            v-if="windowChanged('warranty_ended_days')"
            type="submit"
            size="small"
            variant="primary"
            :loading="savingWindow === 'warranty_ended_days'"
          >
            Save
          </Button>
        </form>
        <span v-else class="t-workspace-value">{{ daysText(detail.warranty_ended_days) }}</span>
      </SettingsRow>
      <SettingsRow label="Contents">
        <template #meta>{{ summary }}</template>
        <Button v-if="canExport" size="small" @click="exporting = true">Export</Button>
      </SettingsRow>
    </SettingsGroup>

    <SettingsGroup title="Members" :count="detail.members.length">
      <template v-if="owner" #actions>
        <Button size="small" variant="soft" @click="inviting = true">Invite member</Button>
      </template>
      <SettingsRow v-for="member in detail.members" :key="member.user_id" :label="member.username">
        <template #icon>
          <EntityAvatar :name="member.username" :size="34" shape="rounded" />
        </template>
        <template #label>
          {{ member.username }}<span v-if="member.you" class="t-member-you"> (you)</span>
        </template>
        <template #meta>{{ memberMeta(member) }}</template>
        <div v-if="editable(member)" class="t-member-actions">
          <Select
            :model-value="member.role"
            :options="ROLE_OPTIONS"
            :disabled="busyMember === member.user_id"
            :aria-label="`${member.username}’s role`"
            @update:model-value="changeRole(member, $event)"
          />
          <Button
            size="small"
            variant="quiet"
            icon-only
            :aria-label="`Remove ${member.username}`"
            :disabled="busyMember === member.user_id"
            @click="removeMember(member)"
          >
            <template #icon>
              <svg viewBox="0 0 16 16">
                <path
                  d="M4 4l8 8M12 4l-8 8"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                />
              </svg>
            </template>
          </Button>
        </div>
        <ToneChip v-else :tone="member.role === 'owner' ? 'brand' : 'neutral'" compact>
          {{ ROLE_LABELS[member.role].toLowerCase() }}
        </ToneChip>
      </SettingsRow>
    </SettingsGroup>

    <SettingsGroup
      v-if="owner && detail.invites.length"
      title="Pending invites"
      :count="detail.invites.length"
    >
      <SettingsRow
        v-for="invite in detail.invites"
        :key="invite.id"
        :label="invite.note || `${ROLE_LABELS[invite.role]} invite`"
      >
        <template #meta>
          {{ ROLE_LABELS[invite.role].toLowerCase() }}
          · made {{ agoText(invite.created_at) }}
          · expires {{ formatDate(invite.expires_at) }}
        </template>
        <Button
          size="small"
          variant="quiet"
          :loading="busyInvite === invite.id"
          @click="revokeInvite(invite.id)"
        >
          Revoke
        </Button>
      </SettingsRow>
    </SettingsGroup>

    <SettingsDangerZone>
      <SettingsRow label="Leave workspace" :description="leaveReason">
        <Button tone="danger" :disabled="!!detail.leave_blocked" :loading="leaving" @click="leave">
          Leave
        </Button>
      </SettingsRow>
      <SettingsRow label="Delete workspace" :description="deleteReason">
        <Button tone="danger" :disabled="!!detail.delete_blocked" @click="openDelete">
          Delete
        </Button>
      </SettingsRow>
    </SettingsDangerZone>

    <ExportModal v-if="canExport" v-model:show="exporting" :workspace="id" />
    <WorkspaceInviteModal
      v-if="owner"
      v-model:show="inviting"
      :workspace-id="id"
      :workspace-name="detail.name"
      @created="load"
    />
    <DeleteWorkspaceModal
      v-if="!detail.delete_blocked"
      v-model:show="deleting"
      :name="detail.name"
      :summary="summary"
      :busy="deleteBusy"
      :failure="deleteError"
      @confirm="remove"
    />
  </template>
</template>

<style scoped>
.t-workspace-name {
  display: flex;
  align-items: center;
  gap: 8px;
  width: min(280px, 100%);
}
.t-workspace-days {
  display: flex;
  align-items: center;
  gap: 8px;
  width: min(200px, 100%);
}
@media (max-width: 767px) {
  .t-workspace-name {
    width: 100%;
  }
}
.t-workspace-value {
  color: var(--color-text-strong);
}
.t-member-you {
  color: var(--color-text-muted);
  font-weight: 400;
}
.t-member-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
</style>
