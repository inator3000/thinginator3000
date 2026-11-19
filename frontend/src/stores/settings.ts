import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, workspaceStore } from '../api/client'
import { DEFAULT_SEARCH } from '../lib/thingQuery'
import { WARRANTY_SOON_DAYS } from '../lib/things'

/** Until the workspace's own answers: what every workspace starts with. */
const FALLBACK_CURRENCY = 'EUR'
const FALLBACK_WARRANTY_ENDED_DAYS = 7

// The active workspace's settings, read once per workspace.
export const useSettingsStore = defineStore('settings', () => {
  const defaultCurrency = ref(FALLBACK_CURRENCY)
  // A warranty "ends soon" this many days before its end; an ended one stays
  // on the dashboard this many days after it.
  const warrantySoonDays = ref(WARRANTY_SOON_DAYS)
  const warrantyEndedDays = ref(FALLBACK_WARRANTY_ENDED_DAYS)
  // What the Things page lays its search box over (Settings → General).
  const defaultSearch = ref(DEFAULT_SEARCH)
  const loadedFor = ref<string | null>(null)
  // One read in flight per workspace: a switch while one is out starts the
  // new workspace's own, and an answer for a workspace left meanwhile is dropped.
  const pending = new Map<string, Promise<void>>()

  function workspaceKey(): string {
    return String(workspaceStore.activeWorkspaceId ?? '')
  }

  /** Read the settings unless this workspace's are already here; failures keep the fallback. */
  function load(): Promise<void> {
    const key = workspaceKey()
    if (loadedFor.value === key) return Promise.resolve()
    let read = pending.get(key)
    if (!read) {
      // The header is pinned to the key: the kit's retry after a 401's
      // refresh would otherwise read the active workspace again, which may
      // be another one by then.
      read = api
        .settings(key ? { workspace: false, headers: { 'X-Workspace-ID': key } } : {})
        .then((settings) => {
          if (workspaceKey() !== key) return
          defaultCurrency.value = settings.default_currency
          warrantySoonDays.value = settings.warranty_soon_days
          warrantyEndedDays.value = settings.warranty_ended_days
          defaultSearch.value = settings.default_search
          loadedFor.value = key
        })
        .catch(() => undefined)
        .finally(() => {
          pending.delete(key)
        })
      pending.set(key, read)
    }
    return read
  }

  /** Whether the user owns the active workspace: only owners change its settings or import. */
  function isOwner(): boolean {
    const key = workspaceKey()
    return workspaceStore.workspaces.some(
      (workspace) => String(workspace.id) === key && workspace.role === 'owner',
    )
  }

  /** Whether the user may change the active workspace's Things: owners and editors. */
  function canEdit(): boolean {
    const key = workspaceKey()
    return workspaceStore.workspaces.some(
      (workspace) =>
        String(workspace.id) === key && (workspace.role === 'owner' || workspace.role === 'editor'),
    )
  }

  /** The active workspace's default as Settings → Workspaces just saved it.
   * Only the currency: its other settings are still read when not read yet. */
  function adoptDefaultCurrency(code: string): void {
    defaultCurrency.value = code
  }

  // Counts the windows Settings saved, so a page under the dialog (the
  // dashboard's Warranties ending) asks again for what they pick.
  const warrantyWindowsSaved = ref(0)

  /** The active workspace's warranty windows as Settings → Workspaces just saved them. */
  function adoptWarrantyWindows(soonDays: number, endedDays: number): void {
    warrantySoonDays.value = soonDays
    warrantyEndedDays.value = endedDays
    warrantyWindowsSaved.value += 1
  }

  // Counts the default searches Settings saved: the page under the dialog
  // searches again for each, not for the first read of the setting.
  const defaultSearchSaved = ref(0)

  /** A workspace's default search as Settings → General just saved it: the
   * Things page under the dialog searches by it at once when it is the active one's. */
  function adoptDefaultSearch(workspaceId: string, text: string): void {
    if (workspaceId !== workspaceKey()) return
    defaultSearch.value = text
    defaultSearchSaved.value += 1
  }

  return {
    defaultCurrency,
    defaultSearch,
    defaultSearchSaved,
    warrantySoonDays,
    warrantyEndedDays,
    warrantyWindowsSaved,
    load,
    isOwner,
    canEdit,
    adoptDefaultCurrency,
    adoptWarrantyWindows,
    adoptDefaultSearch,
  }
})
