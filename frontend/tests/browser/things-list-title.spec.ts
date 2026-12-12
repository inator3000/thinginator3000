// The Things page names the dynamic list it shows in the tab, as
// "<list> - Thinginator3000", the way a list's own page does: once the list
// opened by `?list=<id>` has come, and anew when the switcher picks another.
// Plain Things, All things, and the page while the lists are still on their
// way say "Things - Thinginator3000", never a list shown before. The app's
// title hook runs under the kit's router lifecycle; only the API is replaced.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { installInatorRouterLifecycle } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
  })),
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

import { workspaceStore } from '../../src/api/client'
import { APP_TITLE, pageTitle } from '../../src/lib/pageTitle'
import ThingsView from '../../src/views/things/ThingsView.vue'

const list = (id: string, name: string, q: string) => ({
  id,
  kind: 'dynamic',
  item_count: null,
  name,
  q,
  status: null,
  place_id: null,
  tag: null,
  view: 'rows',
  columns: [],
  sort: 'name',
  sort_field: null,
  direction: 'asc',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
})
const LISTS = { items: [list('v1', 'Server', 'class:server'), list('v2', 'Desk', 'class:desk')] }

let wrapper: ReturnType<typeof mount> | undefined
let lifecycle: { dispose(): void } | undefined

beforeEach(() => {
  localStorage.clear()
  document.title = ''
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue(LISTS)
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  lifecycle?.dispose()
  lifecycle = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}

/** The Things page at `address` under the app's titles (router.ts). */
async function open(address: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView, meta: { title: 'Things' } },
      { path: '/things/:id', component: { render: () => h('p') }, meta: { title: 'Thing' } },
    ],
  })
  lifecycle = installInatorRouterLifecycle({
    router,
    bootstrap: () => {},
    isAuthenticated: () => true,
    appTitle: APP_TITLE,
    pageTitle,
    window: null,
    scrollRestoration: false,
  })
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: host, global: { plugins: [createPinia(), router] } },
  )
  await router.push(address)
  await settle()
  return router
}

/** Picks `label` in the list switcher's menu. */
async function pick(label: string) {
  document.querySelector<HTMLElement>('.t-results__head [aria-haspopup="menu"]')!.click()
  await settle()
  const row = [...document.querySelectorAll<HTMLElement>('.ik-action-menu__item')].find(
    (one) => one.textContent?.trim() === label,
  )
  expect(row, label).toBeTruthy()
  row!.click()
  await settle()
}

/** The lists' request held until the returned function is called. */
function holdLists() {
  let release = () => {}
  api.lists.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        release = () => resolve(LISTS)
      }),
  )
  return () => release()
}

it('keeps "Things" on the plain page', async () => {
  await open('/things')
  expect(document.title).toBe('Things - Thinginator3000')
})

it('names the list opened by ?list= once it has come, and follows the switcher', async () => {
  const release = holdLists()
  const router = await open('/things?list=v1')
  expect(document.title).toBe('Things - Thinginator3000')

  release()
  await settle()
  // The address now says the list's search, not `list=`; the name stays.
  expect(router.currentRoute.value.query.list).toBeUndefined()
  expect(document.title).toBe('Server - Thinginator3000')

  await pick('Desk')
  expect(document.title).toBe('Desk - Thinginator3000')

  await pick('All things')
  expect(document.title).toBe('Things - Thinginator3000')
})

it('shows no list shown before while the next one opened is on its way', async () => {
  const router = await open('/things?list=v2')
  expect(document.title).toBe('Desk - Thinginator3000')

  await router.push('/things/t1')
  await settle()
  expect(document.title).toBe('Thing - Thinginator3000')

  const release = holdLists()
  await router.push('/things?list=v1')
  await settle()
  expect(document.title).toBe('Things - Thinginator3000')

  release()
  await settle()
  expect(document.title).toBe('Server - Thinginator3000')
})
