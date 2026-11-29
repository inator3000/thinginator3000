// What the query does to the Things table (Misaka 2026-11-20). A search for
// one class (`class:server`) brings that class's first four value fields in
// as columns, after the chosen ones, marked "auto" in Columns; each can be
// turned off or moved, which that class remembers, and leaving the class
// takes them out again. A column the query fixes to one value (Status under
// the default search's `status:owned`) is left out, Columns saying why
// ("Hidden: all Owned"); turned on there it shows, remembered. Class is not
// fixed by `class:server` (a Thing may have others): it stays, the searched
// class dimmed in each cell.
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

const field = (id: string, name: string, type = 'text', unit: string | null = null) => ({
  id,
  name,
  type,
  unit,
  required: false,
})
// Its slot first: a slot has no value to show, so it is no column.
const SERVER = {
  id: 'c1',
  name: 'Server',
  fields: [
    field('f0', 'Bays', 'item'),
    field('f1', 'CPU'),
    field('f2', 'RAM', 'number', 'GB'),
    field('f3', 'PSU'),
    field('f4', 'Disk'),
    field('f5', 'GPU'),
  ],
}
const LAPTOP = { id: 'c2', name: 'Laptop', fields: [field('f6', 'Screen')] }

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
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [{ id: 'p', name: 'Rack', is_place: true }],
  children_count: 0,
  slot_field_id: null,
  classes: [{ id: 'c1', name: 'Server' }],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields: {
    'server.cpu': 'EPYC',
    'server.ram': '128',
    'server.psu': '2x800W',
    'server.disk': '4TB',
  },
}

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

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

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
async function open(path: string) {
  wrapper?.unmount()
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
async function search(text: string) {
  const input = document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')
  expect(input).not.toBeNull()
  if (input) {
    input.value = text
    input.dispatchEvent(new Event('input'))
  }
  await settle()
}
const headers = () =>
  [...document.querySelectorAll('.ik-data-table thead th')].map((th) => th.textContent?.trim())
const lastQuery = () => api.listThings.mock.calls.at(-1)?.[0]
async function openColumns() {
  const trigger = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === 'Columns',
  )
  expect(trigger).toBeDefined()
  if (trigger?.getAttribute('aria-expanded') !== 'true') trigger?.click()
  await flushPromises()
}
const row = (key: string) =>
  document.querySelector<HTMLElement>(`.ik-column-picker__row[data-key="${key}"]`)
const tool = (key: string, name: string) =>
  row(key)?.querySelector<HTMLButtonElement>(`[data-tool="${name}"]`)
const badges = () =>
  [...document.querySelectorAll('.ik-column-picker__row')]
    .filter((one) => one.querySelector('.ik-column-picker__badge')?.textContent?.trim() === 'auto')
    .map((one) => (one as HTMLElement).dataset.key)
const add = (name: string) => document.querySelector<HTMLButtonElement>(`[aria-label="${name}"]`)

describe('a search for one class', () => {
  it("shows the class's first four fields after the chosen columns, asks for them, and marks them auto", async () => {
    await open('/things?q=class:server')
    expect(headers()).toEqual([
      'Name',
      'Class',
      'Place',
      'Status',
      'Qty',
      'CPU',
      'RAM',
      'PSU',
      'Disk',
    ])
    expect(lastQuery()).toMatchObject({
      q: 'class:server',
      fields: ['server.cpu', 'server.ram', 'server.psu', 'server.disk'],
    })
    const cells = [...document.querySelectorAll('.ik-data-table tbody tr[data-key] td')].map((td) =>
      td.textContent?.trim(),
    )
    expect(cells.slice(-4)).toEqual(['EPYC', '128 GB', '2x800W', '4TB'])
    await openColumns()
    expect(badges()).toEqual(['server.cpu', 'server.ram', 'server.psu', 'server.disk'])
    // The fifth field is offered, not shown.
    expect(add('Add Server GPU')).not.toBeNull()
  })

  it('takes them out again when the class leaves the search', async () => {
    await open('/things?q=class:server')
    expect(headers()).toContain('CPU')
    const before = api.listThings.mock.calls.length
    await search('class:laptop')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty', 'Screen'])
    // Its columns come with the search's own request: no second one for them.
    expect(api.listThings.mock.calls.length - before).toBe(1)
    expect(lastQuery()).toMatchObject({ q: 'class:laptop', fields: ['laptop.screen'] })
    await search('')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
    expect(lastQuery()?.fields).toBeUndefined()
  })

  it('keeps an auto column turned off or moved for that class alone, after a reload, the chosen ones untouched', async () => {
    await open('/things?q=class:server')
    await openColumns()
    tool('server.ram', 'remove')?.click()
    await settle()
    tool('server.disk', 'up')?.click()
    await settle()
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty', 'CPU', 'Disk', 'PSU'])

    await search('class:laptop')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty', 'Screen'])
    await search('')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
    expect(localStorage.getItem('thinginator.columns:w1')).toBeNull()

    await open('/things?q=class:server')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty', 'CPU', 'Disk', 'PSU'])
    await openColumns()
    // Turned back on, it comes back as auto, at the end of the class's.
    add('Add Server RAM')?.click()
    await settle()
    expect(headers()).toEqual([
      'Name',
      'Class',
      'Place',
      'Status',
      'Qty',
      'CPU',
      'Disk',
      'PSU',
      'RAM',
    ])
    expect(badges()).toContain('server.ram')
  })

  it('opened at its address (a link, a reload) asks once, the fields in it, though the classes come late', async () => {
    api.classes.mockImplementation(
      () => new Promise((resolve) => setTimeout(() => resolve({ items: [SERVER, LAPTOP] }), 50)),
    )
    await open('/things?q=class:server')
    expect(headers()).toEqual([
      'Name',
      'Class',
      'Place',
      'Status',
      'Qty',
      'CPU',
      'RAM',
      'PSU',
      'Disk',
    ])
    expect(api.listThings).toHaveBeenCalledTimes(1)
    expect(lastQuery()).toMatchObject({
      fields: ['server.cpu', 'server.ram', 'server.psu', 'server.disk'],
    })
  })

  it("asks for the class's own choice in the search's one request", async () => {
    localStorage.setItem(
      'thinginator.columns:w1:class:server',
      JSON.stringify({ off: ['server.ram'], order: [] }),
    )
    await open('/things?q=class:laptop')
    const before = api.listThings.mock.calls.length
    await search('class:server')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty', 'CPU', 'PSU', 'Disk'])
    expect(api.listThings.mock.calls.length - before).toBe(1)
    expect(lastQuery()).toMatchObject({ fields: ['server.cpu', 'server.psu', 'server.disk'] })
  })

  it('moves a chosen column in its search without making the auto ones chosen', async () => {
    await open('/things?q=class:server')
    await openColumns()
    tool('quantity', 'down')?.click()
    await settle()
    expect(headers()).toEqual([
      'Name',
      'Class',
      'Place',
      'Status',
      'CPU',
      'Qty',
      'RAM',
      'PSU',
      'Disk',
    ])
    await search('')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
    await search('class:server')
    expect(headers()).toEqual([
      'Name',
      'Class',
      'Place',
      'Status',
      'CPU',
      'Qty',
      'RAM',
      'PSU',
      'Disk',
    ])
  })
})

describe('a column the search fixes to one value', () => {
  it('leaves Status out under the default search, noted in Columns; turned on, it shows where it was, remembered', async () => {
    await open('/things')
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place' })
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty'])
    await openColumns()
    const status = add('Add Status, Hidden: all Owned')
    expect(status?.querySelector('.ik-column-picker__note')?.textContent?.trim()).toBe(
      'Hidden: all Owned',
    )
    status?.click()
    await settle()
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])

    await open('/things')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
    // Taken out again under it, it is hidden again, and back where nothing fixes it.
    await openColumns()
    tool('status', 'remove')?.click()
    await settle()
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty'])
    await search('status:any')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
  })

  it('shows Status for a search of two statuses, and none where nothing fixes it', async () => {
    await open('/things?q=status:owned|wanted')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
    await open('/things?q=status:wanted')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty'])
    await openColumns()
    expect(add('Add Status, Hidden: all Wanted')).not.toBeNull()
  })

  it('keeps Class under one class, the searched one dimmed in each cell, the same before and after a later page', async () => {
    const zed = { ...hulk, id: '019f0000-0000-7000-8000-000000000002', name: 'zed' }
    zed.classes = [...hulk.classes, { id: 'c2', name: 'Laptop' }]
    // Page one has Server alone; page two brings a Thing that is a Laptop too.
    api.listThings.mockImplementation(async (query: { cursor?: string }) =>
      query.cursor
        ? { items: [zed], next_cursor: null, has_more: false, total: 2 }
        : { items: [hulk], next_cursor: 'n2', has_more: true, total: 2 },
    )
    await open('/things?q=class:server')
    const all = ['Name', 'Class', 'Place', 'Status', 'Qty', 'CPU', 'RAM', 'PSU', 'Disk']
    expect(headers()).toEqual(all)
    const classCells = () =>
      [...document.querySelectorAll('.ik-data-table tbody tr[data-key]')].map((tr) =>
        tr.querySelectorAll('td')[1]?.textContent?.trim(),
      )
    const dimmed = () =>
      [...document.querySelectorAll('.ik-data-table tbody .t-table__class--all')].map((el) =>
        el.textContent?.trim(),
      )
    // The searched class is every Thing's: dimmed in each cell, the others as they are.
    expect(classCells()).toEqual(['Server'])
    expect(dimmed()).toEqual(['Server'])
    await openColumns()
    expect(row('class')?.querySelector('.ik-column-picker__note')?.textContent?.trim()).toBe(
      'All Server (dimmed)',
    )
    document.querySelector<HTMLButtonElement>('.ik-auto-load__button')?.click()
    await settle()
    expect(api.listThings).toHaveBeenCalledTimes(2)
    expect(headers()).toEqual(all)
    expect(classCells()).toEqual(['Server', 'Server, Laptop'])
    expect(dimmed()).toEqual(['Server', 'Server'])
    expect(row('class')?.querySelector('.ik-column-picker__note')?.textContent?.trim()).toBe(
      'All Server (dimmed)',
    )
  })

  it('names every class where the search has no one class; a class no workspace has leaves Class whole', async () => {
    await open('/things?q=class:nothing')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
    const cells = [...document.querySelectorAll('.ik-data-table tbody tr[data-key] td')].map((td) =>
      td.textContent?.trim(),
    )
    expect(cells[1]).toBe('Server')
  })

  it('sorted by Class under one class, reads in the order the sort applies: each Thing its classes as applied', async () => {
    const thing = (n: number, name: string, classes: { id: string; name: string }[]) => ({
      ...hulk,
      id: `019f0000-0000-7000-8000-00000000000${n}`,
      name,
      classes,
    })
    const server = { id: 'c1', name: 'Server' }
    const laptop = { id: 'c2', name: 'Laptop' }
    // The server's order for sort:class: by each Thing's first applied class.
    api.listThings.mockResolvedValue({
      items: [
        thing(3, 'apex', [laptop, server]),
        thing(4, 'hulk', [server]),
        thing(5, 'zed', [server, laptop]),
      ],
      next_cursor: null,
      has_more: false,
      total: 3,
    })
    await open(`/things?q=${encodeURIComponent('class:server sort:class')}`)
    const head = [...document.querySelectorAll('.ik-data-table thead th')]
    expect(head[1]?.getAttribute('aria-sort')).toBe('ascending')
    const cells = [...document.querySelectorAll('.ik-data-table tbody tr[data-key]')].map((tr) =>
      tr.querySelectorAll('td')[1]?.textContent?.trim(),
    )
    expect(cells).toEqual(['Laptop, Server', 'Server', 'Server, Laptop'])
  })
})
