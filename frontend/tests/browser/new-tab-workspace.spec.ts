// A new tab opens in the workspace picked last (ui-kit 3.6.0), and the tabs
// already open stay where they are. A tab is the app's own store loaded afresh
// with its own session storage; local storage is the browser's, shared by all.
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import type { User } from '../../src/api/client'

const home = { id: 'home', name: 'Home', kind: 'personal', role: 'owner' }
const office = { id: 'office', name: 'Office', kind: 'shared', role: 'editor' }
const account = (id: string, workspaces = [home, office]) =>
  ({ id, username: id, workspaces, default_workspace_id: home.id }) as unknown as User

const forget = () => {
  sessionStorage.clear()
  localStorage.clear()
}
beforeEach(forget)
afterEach(forget)

/** The app loaded in a tab: a new one, or one reloaded with its session storage. */
async function openTab(session: Record<string, string> = {}) {
  sessionStorage.clear()
  for (const [key, value] of Object.entries(session)) sessionStorage.setItem(key, value)
  vi.resetModules()
  const { useAuthStore } = await import('../../src/stores/auth')
  setActivePinia(createPinia())
  return useAuthStore()
}

it('opens a new tab in the workspace picked last, and keeps an open tab in its own on reload', async () => {
  const first = await openTab()
  first.applyUser(account('ann'))
  expect(first.activeWorkspaceId).toBe(home.id)
  const firstSession = { ...sessionStorage }

  const second = await openTab()
  second.applyUser(account('ann'))
  second.setActiveWorkspace(office.id)

  const third = await openTab()
  third.applyUser(account('ann'))
  expect(third.activeWorkspaceId).toBe(office.id)

  const firstReloaded = await openTab(firstSession)
  firstReloaded.applyUser(account('ann'))
  expect(firstReloaded.activeWorkspaceId).toBe(home.id)
})

it('opens a new tab in the default workspace after leaving the one picked last, and for another account', async () => {
  const first = await openTab()
  first.applyUser(account('ann'))
  first.setActiveWorkspace(office.id)

  const left = await openTab()
  left.applyUser(account('ann', [home]))
  expect(left.activeWorkspaceId).toBe(home.id)

  const other = await openTab()
  other.applyUser(account('bob'))
  expect(other.activeWorkspaceId).toBe(home.id)
})
