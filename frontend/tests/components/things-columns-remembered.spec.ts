// The Things table's columns: `?cols=` in the address, else the last ones
// chosen here, else the defaults. Following a link (the menu's Things, Back,
// a shared address) shows that address's columns and never overwrites the
// remembered choice; only a choice made on the page is remembered.
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'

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

const thing = {
  id: '019f0000-0000-7000-8000-000000000001',
  parent_id: null,
  name: 'hulk',
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 2,
  manufacturer: 'Supermicro',
  model: 'X11',
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [],
  children_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields: {},
}

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({ items: [thing], next_cursor: null, has_more: false, total: 1 })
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
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
async function open(path: string) {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: ThingsView }],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await settle()
}
const headers = () =>
  [...document.querySelectorAll('.ik-data-table thead th')].map((th) => th.textContent?.trim())

it('keeps the columns chosen here when the menu\'s "Things" link is followed', async () => {
  // The page as it is right after Columns → Maker, Model were picked: in the address and remembered.
  localStorage.setItem('thinginator.columns:w1', 'name,maker,model')
  localStorage.setItem('thinginator.view', 'table')
  await open('/things?view=table&cols=name,maker,model')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])

  // The sidebar's "Things": the same page at a bare address.
  await router.push('/things')
  await settle()

  expect({
    headers: headers(),
    remembered: localStorage.getItem('thinginator.columns:w1'),
  }).toEqual({ headers: ['Name', 'Maker', 'Model'], remembered: 'name,maker,model' })
})

it("shows a followed address's columns without remembering them, and the chosen ones after it", async () => {
  localStorage.setItem('thinginator.columns:w1', 'name,maker,model')
  localStorage.setItem('thinginator.view', 'table')
  await open('/things')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])

  await router.push('/things?cols=name,maker')
  await settle()
  expect(headers()).toEqual(['Name', 'Maker'])
  expect(localStorage.getItem('thinginator.columns:w1')).toBe('name,maker,model')

  router.back()
  await settle()
  expect(router.currentRoute.value.fullPath).toBe('/things')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])
  expect(localStorage.getItem('thinginator.columns:w1')).toBe('name,maker,model')
})

describe('in another workspace', () => {
  beforeEach(() => {
    workspaceStore.sync({
      workspaces: [
        { id: 'w1', name: 'Home', kind: 'personal', role: 'owner' },
        { id: 'w2', name: 'Lab', kind: 'shared', role: 'owner' },
      ],
      default_workspace_id: 'w1',
    })
    localStorage.setItem('thinginator.view', 'table')
  })
  const button = (label: string) =>
    [...document.querySelectorAll('button')].find((one) => one.textContent?.trim() === label)
  async function reopen(workspace: string) {
    wrapper?.unmount()
    workspaceStore.setActiveWorkspace(workspace)
    await open('/things')
  }

  it('opens with its own columns: one chosen in the first stays there', async () => {
    // The default search's status:owned keeps Status out of the table.
    await open('/things')
    button('Columns')?.click()
    await flushPromises()
    document.querySelector<HTMLButtonElement>('[aria-label="Add Maker"]')?.click()
    await settle()
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty', 'Maker'])

    await reopen('w2')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty'])

    await reopen('w1')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty', 'Maker'])
  })

  it('keeps the built-in columns chosen before columns were kept per workspace, and no class field', async () => {
    localStorage.setItem('thinginator.columns', 'name,maker,server.ram')
    await open('/things')
    expect(headers()).toEqual(['Name', 'Maker'])
  })
})
