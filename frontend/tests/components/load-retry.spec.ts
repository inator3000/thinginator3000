// A page whose content could not be read says so with Try again, as Settings
// → General does: the reader goes on without reloading the whole app.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { ApiError } from '@inator3000/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { type Component, h } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(),
  lists: vi.fn(),
  placeTree: vi.fn(),
  places: vi.fn(),
  tags: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(),
  // Settings → Notifications: the kit's preferences, read through the transport.
  notificationPreferences: vi.fn(),
  workspaceMaintenance: vi.fn(),
  maintenanceSummary: vi.fn(),
  listThings: vi.fn(),
}))
// Settings → Notifications loads the kit's preferences and the account's
// devices through the transport (backend-kit's /notifications and /push
// routes); they answer here.
const prefs = vi.hoisted(() => ({
  events: [],
  channels: [{ key: 'inbox', label: 'In app', available: true }],
  quiet_hours: { from: null, to: null, time_zone: 'Europe/Kyiv' },
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  const transport = Object.assign(
    Object.create(Object.getPrototypeOf(real.transport)),
    real.transport,
    {
      get: async (path: string, ...rest: unknown[]) =>
        path === '/notifications/preferences'
          ? api.notificationPreferences()
          : path === '/push/devices'
            ? []
            : (real.transport.get as (...args: unknown[]) => unknown)(path, ...rest),
    },
  )
  return { ...real, api: { ...real.api, ...api }, transport }
})

import { workspaceStore } from '../../src/api/client'
import ListsView from '../../src/views/lists/ListsView.vue'
import MaintenanceView from '../../src/views/maintenance/MaintenanceView.vue'
import ClassesView from '../../src/views/classes/ClassesView.vue'
import NotificationSettings from '../../src/views/settings/NotificationSettings.vue'
import ThingsView from '../../src/views/things/ThingsView.vue'

const unavailable = () =>
  new ApiError(new Response(null, { status: 503 }), 'Unavailable', { detail: 'Unavailable' }, 'GET')

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.settings.mockResolvedValue({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
  })
  api.lists.mockResolvedValue({ items: [] })
  api.placeTree.mockResolvedValue({ items: [] })
  api.places.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.classes.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.notificationPreferences.mockResolvedValue(prefs)
  api.workspaceMaintenance.mockResolvedValue({
    items: [],
    next_cursor: null,
    has_more: false,
    spent: null,
  })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-20' })
  api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

async function open(path: string, component: Component) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component }],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
const tryAgain = () =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === 'Try again',
  )

const PAGES: [string, string, Component, keyof typeof api][] = [
  ['Lists', '/lists', ListsView, 'lists'],
  ['Classes', '/classes', ClassesView, 'classes'],
  ['Maintenance', '/maintenance', MaintenanceView, 'workspaceMaintenance'],
  [
    'Settings → Notifications',
    '/settings/notifications',
    NotificationSettings,
    'notificationPreferences',
  ],
  ['Things', '/things', ThingsView, 'listThings'],
]

it.each(PAGES)(
  '%s offers Try again when it could not be loaded, and loads again',
  async (_, path, page, call) => {
    api[call].mockRejectedValueOnce(unavailable())
    await open(path, page)
    const asked = api[call].mock.calls.length
    expect(tryAgain(), 'the page offers Try again').toBeTruthy()

    tryAgain()?.click()
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()

    expect(tryAgain(), 'the notice is gone').toBeUndefined()
    expect(api[call].mock.calls.length).toBeGreaterThan(asked)
  },
)
