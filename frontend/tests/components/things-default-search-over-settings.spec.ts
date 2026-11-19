// Settings is a dialog with an address of its own (/settings/general) over
// the page it was opened from. Saving the default search there applies at
// once to the Things page under it, which searches again, and leaves the
// dialog open where the user is working; closing it lands on the Things page
// at the address it had. The real App.vue (its Settings dialog and the page
// under it), the real ThingsView and the real settings store run.
import { installModalRoutes, modalRoute } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

vi.hoisted(() => {
  globalThis.fetch = async () => new Response(null, { status: 404 })
})

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })),
  maintenanceSummary: vi.fn(async () => ({ overdue: 0, due_soon: 0, today: '2026-11-19' })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  lists: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import App from '../../src/App.vue'
import type { User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'
import { useSettingsStore } from '../../src/stores/settings'
import ThingsView from '../../src/views/things/ThingsView.vue'

const home = {
  id: '019f71aa-0000-7000-8000-0000000000a1',
  name: 'Home',
  kind: 'personal',
  role: 'owner',
}
let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
})
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  sessionStorage.clear()
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
const settingsDialog = () =>
  [...document.body.querySelectorAll('dialog[open]')].find(
    (one) => one.textContent?.includes('Default search') || one.textContent?.includes('General'),
  )

it('keeps Settings open over the Things page when it saves the default search', async () => {
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore().applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'misaka',
    email: null,
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [home],
    default_workspace_id: home.id,
  } as unknown as User)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<p>home</p>' } },
      { path: '/things', component: ThingsView },
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push('/things?q=lamp&default=1')
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router, pinia] } })
  await settle()

  // The sidebar's Settings → General: the dialog's route over the Things page.
  await router.push('/settings/general')
  await settle()
  expect(router.currentRoute.value.path).toBe('/settings/general')
  expect(settingsDialog()).toBeTruthy()

  // Settings → General → Default search → Save ends in this call once the server took it.
  useSettingsStore().adoptDefaultSearch(home.id, 'status:gone')
  await settle()

  // The page under the dialog did search again by the new default …
  expect(api.listThings.mock.calls.map((call) => call[0]?.q)).toContain('status:gone lamp')
  // … and the dialog the user is working in is still there.
  expect({
    route: router.currentRoute.value.fullPath,
    dialogOpen: !!settingsDialog(),
  }).toEqual({ route: '/settings/general', dialogOpen: true })

  // Closing it goes back to the Things page as it was.
  router.back()
  await settle()
  expect({
    route: router.currentRoute.value.fullPath,
    dialogOpen: !!settingsDialog(),
  }).toEqual({ route: '/things?q=lamp&default=1', dialogOpen: false })
})
