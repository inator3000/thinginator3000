// The Things table under a search for one class, in Chromium with the kit's
// and the app's styles: Class stays, each cell its classes as applied, the
// searched one (every row's) drawn dimmer than the Thing's others.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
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
import ThingsView from '../../src/views/things/ThingsView.vue'

const hulk = {
  id: '019f0000-0000-7000-8000-000000000001',
  parent_id: null,
  name: 'hulk',
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Supermicro',
  model: 'X11',
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [{ id: 'p', name: 'Rack', is_place: true }],
  children_count: 0,
  slot_field_id: null,
  classes: [
    { id: 'c1', name: 'Server' },
    { id: 'c2', name: 'Laptop' },
  ],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields: {},
}

const SERVER = {
  id: 'c1',
  name: 'Server',
  description: null,
  things_count: 1,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields: [],
}
const LAPTOP = { ...SERVER, id: 'c2', name: 'Laptop' }

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem('thinginator.view', 'table')
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({ items: [hulk], next_cursor: null, has_more: false, total: 1 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [SERVER, LAPTOP] })
  api.lists.mockResolvedValue({ items: [] })
})
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

it("dims the searched class in a Class cell, the Thing's other class as any text", async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: ThingsView }],
  })
  await router.push('/things?q=class:server')
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
  await new Promise((done) => setTimeout(done, 300))
  await flushPromises()
  const cell = document.querySelectorAll('.ik-data-table tbody tr td')[1]
  expect(cell?.textContent?.trim()).toBe('Server, Laptop')
  const color = (name: string) => {
    const span = [...(cell?.querySelectorAll('span') ?? [])].find(
      (one) => one.textContent === name && !one.querySelector('span'),
    )
    if (!span) throw new Error(`no ${name} in the cell`)
    return getComputedStyle(span).color
  }
  expect(color('Server')).not.toBe(color('Laptop'))
  expect(color('Laptop')).toBe(getComputedStyle(cell as Element).color)
})
