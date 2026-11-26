// Columns' pin toggles (Misaka 2026-11-26): a column pinned stands right
// after Name and stays at the table's left edge with it; two at most. The
// Things page remembers its pins as it does its columns (and the address
// says them); a saved search keeps its own beside its columns, saved by its
// Update, and one saved before pins has none, whatever the page's own are.
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'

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
  updateList: vi.fn(),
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
  serial_number: 'S1',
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

// A saved search with its own table: Name, Serial, Added.
const SEARCH = {
  id: 'v1',
  kind: 'dynamic',
  item_count: null,
  name: 'Lab gear',
  q: 'tag:lab',
  status: null,
  place_id: null,
  tag: null,
  view: 'table',
  columns: ['name', 'serial', 'added'],
  sort: 'name',
  sort_field: null,
  direction: 'asc',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}
// The columns chosen for the Things page.
const OWN = 'name,maker,model'
const STORE = 'thinginator.columns:w1'
const PINS = 'thinginator.pins:w1'

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem(STORE, OWN)
  localStorage.setItem('thinginator.view', 'table')
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({ items: [thing], next_cursor: null, has_more: false, total: 1 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [SEARCH] })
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
    routes: [
      { path: '/things', component: ThingsView },
      // The Lists page, where a saved search is opened from.
      { path: '/lists', component: { render: () => h('p', 'Lists') } },
    ],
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
const switcher = () =>
  document.querySelector<HTMLButtonElement>('.t-results__head [aria-haspopup="menu"]')
const menuRows = () => {
  const menu = document.getElementById(switcher()?.getAttribute('aria-controls') ?? '')
  return [
    ...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"], [role="menuitemradio"]') ?? []),
  ]
}
async function choose(label: string) {
  switcher()?.click()
  await flushPromises()
  const row = menuRows().find((one) => one.textContent?.trim().startsWith(label))
  expect(row, label).toBeDefined()
  row?.click()
  await settle()
}
async function offered(label: string) {
  switcher()?.click()
  await flushPromises()
  const found = menuRows().some((row) => row.textContent?.trim().startsWith(label))
  switcher()?.click()
  await flushPromises()
  return found
}
async function addColumn(label: string) {
  ;[...document.querySelectorAll<HTMLButtonElement>('button')]
    .find((one) => one.textContent?.trim() === 'Columns')
    ?.click()
  await flushPromises()
  const add = document.querySelector<HTMLButtonElement>(`[aria-label="Add ${label}"]`)
  expect(add, `Add ${label}`).not.toBeNull()
  add?.click()
  await settle()
}

async function openColumns() {
  if (document.querySelector('[data-tool="pin"]')) return
  ;[...document.querySelectorAll<HTMLButtonElement>('button')]
    .find((one) => one.textContent?.trim() === 'Columns')
    ?.click()
  await flushPromises()
}
const pinToggle = (label: string) =>
  document.querySelector<HTMLButtonElement>(`[data-tool="pin"][aria-label="Pin ${label}"]`)
async function pin(label: string) {
  await openColumns()
  const toggle = pinToggle(label)
  expect(toggle, `Pin ${label}`).not.toBeNull()
  toggle?.click()
  await settle()
}
const listed = () =>
  [...document.querySelectorAll<HTMLElement>('.ik-column-picker__row')].map(
    (row) => row.dataset.key,
  )

it('a column pinned in Columns stands right after Name, listed first there, remembered and in the address; unpinned it goes back', async () => {
  await open('/things')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])
  await openColumns()
  expect(
    document.querySelector('.ik-column-picker__row[data-key="name"] [data-tool="pin"]'),
  ).toBeNull()

  await pin('Model')
  expect(headers()).toEqual(['Name', 'Model', 'Maker'])
  expect(listed()).toEqual(['name', 'model', 'maker'])
  expect(pinToggle('Model')?.getAttribute('aria-pressed')).toBe('true')
  expect(localStorage.getItem(PINS)).toBe('model')
  expect(router.currentRoute.value.query.pin).toBe('model')

  await pin('Model')
  expect(headers()).toEqual(['Name', 'Model', 'Maker'])
  expect(pinToggle('Model')?.getAttribute('aria-pressed')).toBe('false')
  expect(localStorage.getItem(PINS)).toBe('')
  expect(router.currentRoute.value.query.pin).toBeUndefined()
})

it('the pins remembered come back on the next visit, the pinned column held after Name', async () => {
  localStorage.setItem(PINS, 'model')
  await open('/things')
  expect(headers()).toEqual(['Name', 'Model', 'Maker'])
  const model = [...document.querySelectorAll('.ik-data-table thead th')][1]
  expect(model?.classList.contains('ik-data-table__held')).toBe(true)
})

it('at two pinned Columns pins no third, and says why', async () => {
  localStorage.setItem(STORE, 'name,maker,model,serial')
  await open('/things')
  await pin('Serial')
  await pin('Model')
  // Each pin goes last among the pinned.
  expect(headers()).toEqual(['Name', 'Serial', 'Model', 'Maker'])
  const third = pinToggle('Maker')
  expect(third?.getAttribute('aria-disabled')).toBe('true')
  expect(third?.getAttribute('aria-description')).toBe('At most 2 pinned')
  third?.click()
  await settle()
  expect(localStorage.getItem(PINS)).toBe('serial,model')
})

it("a saved search opens with its own pins and keeps the page's; a pin changed is a Custom search that Update saves", async () => {
  localStorage.setItem(PINS, 'model')
  api.lists.mockResolvedValue({ items: [{ ...SEARCH, pins: ['added'] }] })
  await open('/things')
  await choose('Lab gear')
  expect(headers()).toEqual(['Name', 'Added', 'Serial'])

  await pin('Serial')
  expect(headers()).toEqual(['Name', 'Added', 'Serial'])
  expect(switcher()?.textContent?.trim()).toBe('Custom search')
  expect(localStorage.getItem(PINS)).toBe('model')

  api.updateList.mockImplementation(async (id, body) => ({ ...SEARCH, ...body, id }))
  await choose('Update “Lab gear”')
  expect(api.updateList).toHaveBeenCalledExactlyOnceWith(
    'v1',
    expect.objectContaining({ pins: ['added', 'serial'] }),
  )
  expect(switcher()?.textContent?.trim()).toBe('Lab gear')

  await choose('All things')
  expect(headers()).toEqual(['Name', 'Model', 'Maker'])
  expect(localStorage.getItem(PINS)).toBe('model')
})

it("a saved search from before pins has none pinned, whatever the page's own are", async () => {
  localStorage.setItem(PINS, 'model')
  const { pins: _none, ...old } = { ...SEARCH, pins: undefined }
  api.lists.mockResolvedValue({ items: [{ ...old, columns: ['name', 'model', 'serial'] }] })
  await open('/things')
  expect(headers()).toEqual(['Name', 'Model', 'Maker'])
  await choose('Lab gear')
  expect(headers()).toEqual(['Name', 'Model', 'Serial'])
  await openColumns()
  expect(pinToggle('Model')?.getAttribute('aria-pressed')).toBe('false')
  expect(localStorage.getItem(PINS)).toBe('model')
})

it('a pin the columns do not show, from the address, is not held: added later, the column is not pinned', async () => {
  await open('/things?cols=name,maker&pin=model')
  expect(headers()).toEqual(['Name', 'Maker'])
  await addColumn('Model')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])
  await openColumns()
  expect(pinToggle('Model')?.getAttribute('aria-pressed')).toBe('false')
  expect(localStorage.getItem(PINS) ?? '').toBe('')
})

it('a remembered pin the columns do not show is not brought back when the column is added', async () => {
  localStorage.setItem(PINS, 'serial')
  await open('/things')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])
  await addColumn('Serial')
  expect(headers()).toEqual(['Name', 'Maker', 'Model', 'Serial'])
  expect(localStorage.getItem(PINS)).toBe('')
})

it("a link with fewer columns leaves the page's own pins alone: back on the page, the pinned column is held again", async () => {
  localStorage.setItem(PINS, 'model')
  await open('/things?cols=name,maker')
  expect(headers()).toEqual(['Name', 'Maker'])
  expect(localStorage.getItem(PINS)).toBe('model')
  await router.push('/things')
  await settle()
  expect(headers()).toEqual(['Name', 'Model', 'Maker'])
  const model = [...document.querySelectorAll('.ik-data-table thead th')][1]
  expect(model?.classList.contains('ik-data-table__held')).toBe(true)
  expect(localStorage.getItem(PINS)).toBe('model')
})
