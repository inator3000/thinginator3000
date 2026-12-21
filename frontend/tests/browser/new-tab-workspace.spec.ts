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

async function newTab() {
  sessionStorage.clear()
  vi.resetModules()
  const { useAuthStore } = await import('../../src/stores/auth')
  setActivePinia(createPinia())
  return useAuthStore()
}

it('opens a new tab in the workspace picked last, and leaves the open tab in its own', async () => {
  const first = await newTab()
  first.applyUser(account('ann'))
  expect(first.activeWorkspaceId).toBe(home.id)

  const second = await newTab()
  second.applyUser(account('ann'))
  second.setActiveWorkspace(office.id)

  const third = await newTab()
  third.applyUser(account('ann'))
  expect(third.activeWorkspaceId).toBe(office.id)
  expect(first.activeWorkspaceId).toBe(home.id)
})

it('opens a new tab in the default workspace after leaving the one picked last, and for another account', async () => {
  const first = await newTab()
  first.applyUser(account('ann'))
  first.setActiveWorkspace(office.id)

  const left = await newTab()
  left.applyUser(account('ann', [home]))
  expect(left.activeWorkspaceId).toBe(home.id)

  const other = await newTab()
  other.applyUser(account('bob'))
  expect(other.activeWorkspaceId).toBe(home.id)
})
