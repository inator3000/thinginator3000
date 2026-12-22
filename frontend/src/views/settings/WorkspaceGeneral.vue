<script setup lang="ts">
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  ComboBox,
  InlineNotice,
  Loading,
  NumberInput,
  SettingsGeneralPage,
  SettingsGroup,
  SettingsRow,
  requestFailureMessage,
  useAvatarUpload,
  useMediaQuery,
  useToast,
  workspaceAvatarPath,
} from '@inator3000/ui-kit/v2'
import { isApiError } from '@inator3000/ui-kit/api'
import { api, transport, workspaceStore } from '../../api/client'
import type { WorkspaceDetail } from '../../api/contracts'
import DeleteWorkspaceModal from '../../components/DeleteWorkspaceModal.vue'
import ExportModal from '../../components/ExportModal.vue'
import ThingQueryInput from '../../components/ThingQueryInput.vue'
import { currencyChoices } from '../../lib/currency'
import {
  builtinSections,
  type QueryProblem,
  type QueryVocabulary,
  queryProblem,
} from '../../lib/thingQuery'
import { contentsSummary, switchWorkspace } from '../../lib/workspaces'
import { useAuthStore } from '../../stores/auth'
import { useSettingsStore } from '../../stores/settings'
import { DEMO_UPLOADS_OFF, isDemo } from '../../lib/demo'

// Import opens from Settings, which the first page holds: the dialog, its
// flow and what it reads load with its first use, not with the app.
const ImportModal = defineAsyncComponent(() => import('../../components/ImportModal.vue'))

// Settings → Workspace → General for the workspace in use: the kit's page
// (its picture, its name, leaving it) with Thinginator's default currency after the name,
// then a frame each for the warranty windows, the default search, and what is
// in it with its import (owners) and export (owners and editors), and a delete
// that asks for the name typed. Owners change it; the others see it.
const props = defineProps<{ id: string }>()

const auth = useAuthStore()
const settings = useSettingsStore()
const router = useRouter()
const toast = useToast()
// A phone has no room beside a field: the wide controls go under their words.
const phone = useMediaQuery('(max-width: 767px)')
const wideLayout = computed(() => (phone.value ? 'stacked' : 'inline'))

// Label templates (Print on Niimbot's): the open workspace's, on the Labels page's Templates.
function openTemplates() {
  void router.push({ path: '/labels', query: { tab: 'templates' } })
}
const isOpenWorkspace = computed(() => String(workspaceStore.activeWorkspaceId ?? '') === props.id)

const detail = ref<WorkspaceDetail | null>(null)
const loadError = ref('')
const loading = ref(false)

const owner = computed(() => detail.value?.role === 'owner')
const canExport = computed(() => detail.value?.role === 'owner' || detail.value?.role === 'editor')
const summary = computed(() => (detail.value ? contentsSummary(detail.value.contents) : ''))
const workspace = computed(() => ({ id: props.id, name: detail.value?.name ?? '' }))

// Its picture (backend-kit workspace avatars): owners and editors set and
// remove it, the server crops and re-encodes it; the switcher, the account
// block and this row read it from /auth/me again. A viewer sees it.
// A public demo takes no pictures (the server refuses the upload too).
const canChangePicture = computed(
  () => !isDemo.value && (detail.value?.role === 'owner' || detail.value?.role === 'editor'),
)
const pictureUrl = computed(
  () => auth.user?.workspaces.find((one) => String(one.id) === props.id)?.avatar ?? null,
)
// The route is read at each request: the page stays mounted when the
// workspace on show changes.
const picture = useAvatarUpload({
  api: transport,
  path: () => workspaceAvatarPath(props.id),
  onChange: () => void auth.refreshMe(),
})

function pictureChanged(url: string | null) {
  toast.success(url ? 'Picture saved' : 'Picture removed')
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const answer = await api.workspace(props.id)
    detail.value = answer
    soonDays.value = answer.warranty_soon_days
    endedDays.value = answer.warranty_ended_days
    searchDraft.value = answer.default_search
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

// The kit's page says "Workspace renamed", or why not.
async function rename(name: string) {
  const saved = await api.updateWorkspace(props.id, { name })
  if (detail.value) detail.value = { ...detail.value, name: saved.name }
  await auth.refreshMe()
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
    settings.adoptDefaultCurrency(value)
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
    settings.adoptWarrantyWindows(detail.value.warranty_soon_days, detail.value.warranty_ended_days)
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

// The default search of the Things page: its owners and editors set it, in
// the search's own field (its colours, suggestions and syntax help); the
// server reads it as a search and says where it is wrong.
const canSearchEdit = computed(
  () => detail.value?.role === 'owner' || detail.value?.role === 'editor',
)
const searchDraft = ref('')
const savingSearch = ref(false)
const searchSent = ref<(QueryProblem & { text: string }) | null>(null)
const searchProblem = computed(() =>
  searchSent.value && searchSent.value.text === searchDraft.value.trim() ? searchSent.value : null,
)
const searchChanged = computed(
  () => !!detail.value && searchDraft.value.trim() !== detail.value.default_search,
)
const vocabulary = ref<QueryVocabulary>({ classes: [], tags: [], places: [] })
async function loadVocabulary() {
  try {
    const [classes, tags, tree, builtins] = await Promise.all([
      api.classes(),
      api.tags(),
      api.placeTree(),
      api.builtinClasses().catch(() => null),
    ])
    vocabulary.value = {
      classes: classes.items.map((item) => ({ name: item.name, fields: item.fields })),
      tags: tags.map((item) => item.name),
      places: [...new Set(tree.items.map((item) => item.name))],
      sections: builtins ? builtinSections(builtins.items) : {},
    }
  } catch {
    // Keys are still suggested; names wait for another visit.
  }
}
watch(canSearchEdit, (now) => {
  if (now) void loadVocabulary()
})
async function saveSearch() {
  if (!detail.value || !canSearchEdit.value || !searchChanged.value || savingSearch.value) return
  const text = searchDraft.value.trim()
  savingSearch.value = true
  try {
    const saved = await api.setDefaultSearch(props.id, text)
    detail.value = { ...detail.value, default_search: saved.default_search }
    searchDraft.value = saved.default_search
    searchSent.value = null
    settings.adoptDefaultSearch(props.id, saved.default_search)
    toast.success(saved.default_search ? 'Default search saved' : 'Things now opens on everything')
  } catch (error) {
    const found = isApiError(error) && error.status === 422 ? queryProblem(text, error.body) : null
    if (found) searchSent.value = { ...found, text }
    else toast.error(requestFailureMessage(error, 'The default search could not be saved'))
  } finally {
    savingSearch.value = false
  }
}

// Default classes for new things: the Add form starts with them picked, and
// a Thing made without naming its classes (the API, an import) gets them.
// Its owners and editors pick them, among this workspace's
// own classes; each pick saves.
const classChoices = ref<{ value: string; label: string }[]>([])
const savingClasses = ref(false)
const defaultClassIds = computed(() => detail.value?.default_classes.map((cls) => cls.id) ?? [])
const defaultClassNames = computed(
  () => detail.value?.default_classes.map((cls) => cls.name).join(', ') || 'None',
)
async function loadClassChoices() {
  try {
    const found = await api.classes({ workspace: false, headers: { 'X-Workspace-ID': props.id } })
    classChoices.value = found.items.map((cls) => ({ value: cls.id, label: cls.name }))
  } catch {
    classChoices.value = []
  }
}
watch(
  [canSearchEdit, () => props.id],
  ([now]) => {
    if (now) void loadClassChoices()
  },
  { immediate: true },
)
async function pickDefaultClasses(value: string | number | (string | number)[] | null) {
  if (!detail.value || !canSearchEdit.value || savingClasses.value) return
  const ids = Array.isArray(value) ? value.map(String) : []
  if (ids.join() === defaultClassIds.value.join()) return
  savingClasses.value = true
  try {
    const saved = await api.setDefaultClasses(props.id, ids)
    detail.value = { ...detail.value, default_classes: saved.default_classes }
    settings.adoptDefaultClasses(
      props.id,
      saved.default_classes.map((cls) => cls.id),
    )
    toast.success(
      saved.default_classes.length
        ? 'New things start with these classes'
        : 'New things start without a class',
    )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The default classes could not be saved'))
  } finally {
    savingClasses.value = false
  }
}

const exporting = ref(false)
// An import adds to the workspace in use, which is this one: what it brought shows in the count.
const importing = ref(false)

// ── Leaving and deleting ───────────────────────────────────────────────
const leaveReason = computed(() =>
  detail.value?.leave_blocked === 'personal'
    ? 'Your personal workspace is always yours.'
    : 'You are the only owner. Make another member an owner first.',
)
const deleteReason = computed(() => {
  if (isDemo.value) return "Workspaces can't be deleted in the demo."
  switch (detail.value?.delete_blocked) {
    case 'personal':
      return 'Your personal workspace cannot be deleted.'
    case 'not_owner':
      return 'Only its owners can delete it.'
    default:
      return `Deletes ${summary.value} for every member. This can’t be undone.`
  }
})

/** Out of the workspace in use: the app starts over in the default one. */
async function gone() {
  // Left or deleted already: with no answer here the workspaces known do, less this one.
  await auth.refreshMe().catch(() => undefined)
  const others = (auth.user?.workspaces ?? []).filter((one) => String(one.id) !== String(props.id))
  const next = (others.find((one) => one.id === auth.user?.default_workspace_id) ?? others[0])?.id
  if (next) await switchWorkspace(router, auth.setActiveWorkspace, String(next))
  else await router.replace('/settings/account')
}

// An API token acts in the workspace it was made in: leaving ends it there.
const leaveConsequences = computed(() => [
  `API tokens that act in ${detail.value?.name ?? 'it'} stop working.`,
])

// The kit's page asks first and says "You left …", or why not.
async function leave() {
  const me = detail.value?.members.find((one) => one.you)
  if (!me) return
  await api.removeMember(props.id, me.user_id)
  await gone()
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
    <SettingsGeneralPage
      :workspace="workspace"
      :rename="rename"
      :leave="leave"
      :can-rename="owner"
      :can-leave="!detail.leave_blocked"
      :reasons="{
        rename: 'The workspace’s owners rename it.',
        leave: leaveReason,
        avatar: isDemo ? DEMO_UPLOADS_OFF : 'The workspace’s owners and editors change it.',
      }"
      :leave-consequences="leaveConsequences"
      :avatar="picture"
      :avatar-url="pictureUrl"
      :can-change-avatar="canChangePicture"
      @avatar-changed="pictureChanged"
    >
      <template #rows>
        <SettingsRow
          anchor="default-currency"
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
      </template>
      <template #groups>
        <SettingsGroup title="Warranties">
          <SettingsRow
            anchor="warranty-soon"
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
            anchor="warranty-ended"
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
        </SettingsGroup>
        <SettingsGroup title="Search">
          <SettingsRow
            anchor="default-search"
            label="Default search"
            :layout="canSearchEdit ? 'stacked' : 'inline'"
            :description="
              canSearchEdit
                ? 'Things opens with it, the search box empty. What is typed replaces its term on the same key; key:any drops it. Empty: everything.'
                : 'Things opens with it. The workspace’s owners and editors change it.'
            "
          >
            <form v-if="canSearchEdit" class="t-workspace-search" @submit.prevent="saveSearch">
              <ThingQueryInput
                v-model="searchDraft"
                :vocabulary="vocabulary"
                :problem="searchProblem"
                placeholder="Everything"
                aria-label="Default search"
              />
              <Button
                v-if="searchChanged"
                type="submit"
                size="small"
                variant="primary"
                :loading="savingSearch"
              >
                Save
              </Button>
            </form>
            <code v-else class="t-workspace-value">{{
              detail.default_search || 'Everything'
            }}</code>
          </SettingsRow>
        </SettingsGroup>
        <SettingsGroup title="New things">
          <SettingsRow
            anchor="default-classes"
            label="Default classes"
            :layout="wideLayout"
            :description="
              canSearchEdit
                ? 'Add starts with them picked, their fields with their defaults.'
                : 'Add starts with them picked. The workspace’s owners and editors change them.'
            "
          >
            <ComboBox
              v-if="canSearchEdit"
              :model-value="defaultClassIds"
              :options="classChoices"
              multiple
              placeholder="None"
              :disabled="savingClasses"
              aria-label="Default classes for new things"
              @update:model-value="pickDefaultClasses"
            />
            <span v-else class="t-workspace-value">{{ defaultClassNames }}</span>
          </SettingsRow>
        </SettingsGroup>
        <SettingsGroup title="Labels">
          <SettingsRow
            anchor="label-templates"
            label="Label templates"
            :description="
              isOpenWorkspace
                ? canSearchEdit
                  ? 'What Print on Niimbot puts on a label, and what each label size starts with.'
                  : 'What Print on Niimbot puts on a label. The workspace’s owners and editors change them.'
                : 'Open this workspace to see its label templates.'
            "
          >
            <Button size="small" variant="soft" :disabled="!isOpenWorkspace" @click="openTemplates"
              >Open in Labels</Button
            >
          </SettingsRow>
        </SettingsGroup>
        <SettingsGroup title="Contents">
          <SettingsRow anchor="contents" label="In this workspace">
            <template #meta>{{ summary }}</template>
            <Button
              v-if="owner"
              size="small"
              :disabled="isDemo"
              :title="isDemo ? DEMO_UPLOADS_OFF : undefined"
              @click="importing = true"
              >Import</Button
            >
            <!-- One soft action in the row: Import when it is offered, else Export (quiet beside it). -->
            <Button
              v-if="canExport"
              size="small"
              :variant="owner ? 'quiet' : 'soft'"
              @click="exporting = true"
              >Export</Button
            >
          </SettingsRow>
        </SettingsGroup>
      </template>
      <template #danger>
        <SettingsRow anchor="delete-workspace" label="Delete workspace" :description="deleteReason">
          <Button
            size="small"
            variant="quiet"
            tone="danger"
            :disabled="!!detail.delete_blocked || isDemo"
            @click="openDelete"
          >
            Delete workspace
          </Button>
        </SettingsRow>
      </template>
    </SettingsGeneralPage>

    <ImportModal v-if="owner" v-model:show="importing" @imported="load" />
    <ExportModal v-if="canExport" v-model:show="exporting" :workspace="id" />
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
.t-workspace-days {
  display: flex;
  align-items: center;
  gap: 8px;
  width: min(200px, 100%);
}
.t-workspace-search {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  width: 100%;
}
.t-workspace-search > :first-child {
  flex: 1;
  min-width: 0;
}
.t-workspace-value {
  color: var(--color-text-strong);
}
</style>
