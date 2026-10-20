import { defineStore } from 'pinia'
import { ref } from 'vue'
import { api, workspaceStore } from '../api/client'

/** Until the workspace's own answers: what every workspace starts with. */
const FALLBACK_CURRENCY = 'EUR'

// The active workspace's settings, read once per workspace.
export const useSettingsStore = defineStore('settings', () => {
  const defaultCurrency = ref(FALLBACK_CURRENCY)
  const loadedFor = ref<string | null>(null)
  let pending: Promise<void> | null = null

  function workspaceKey(): string {
    return String(workspaceStore.activeWorkspaceId ?? '')
  }

  /** Read the settings unless this workspace's are already here; failures keep the fallback. */
  function load(): Promise<void> {
    const key = workspaceKey()
    if (loadedFor.value === key) return Promise.resolve()
    pending ??= api
      .settings()
      .then((settings) => {
        defaultCurrency.value = settings.default_currency
        loadedFor.value = key
      })
      .catch(() => undefined)
      .finally(() => {
        pending = null
      })
    return pending
  }

  /** Only the workspace's owners change its settings; every member reads them. */
  function canChange(): boolean {
    const key = workspaceKey()
    return workspaceStore.workspaces.some(
      (workspace) => String(workspace.id) === key && workspace.role === 'owner',
    )
  }

  async function saveDefaultCurrency(code: string): Promise<void> {
    const settings = await api.updateSettings({ default_currency: code })
    defaultCurrency.value = settings.default_currency
    loadedFor.value = workspaceKey()
  }

  return { defaultCurrency, load, canChange, saveDefaultCurrency }
})
