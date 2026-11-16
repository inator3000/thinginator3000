// The Things page's Table view and saved views. The table asks the server
// for the class fields it shows and sorts by a header there (a class
// field's as sort=field); the address keeps view, columns and sort, so a
// link opens the same table. A dynamic list's chip applies its search, filters,
// view, columns and sort, is lit while the page shows exactly that, and
// owners and editors save the page as a view (columns kept) or into the one
// picked; a viewer only uses them.
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  // The workspace's default search, as a workspace starts with it.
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
  createList: vi.fn(),
  updateList: vi.fn(),
  deleteList: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ThingsView from '../../src/views/things/ThingsView.vue'

const thing = (name: string, fields: Record<string, string | null> = {}) => ({
  id: `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`,
  parent_id: null,
  name,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 2,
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
  fields,
})

const SERVER = {
  id: 'c1',
  name: 'Server',
  fields: [
    { id: 'f1', name: 'RAM', type: 'number', unit: 'GB', required: false },
    { id: 'f2', name: 'Motherboard', type: 'text', unit: null, required: false },
    { id: 'f3', name: 'Bays', type: 'item', unit: null, required: false },
  ],
}

const VIEW = {
  id: 'v1',
  kind: 'dynamic',
  item_count: null,
  name: 'Big servers',
  q: 'class:server',
  status: 'owned',
  place_id: null,
  tag: null,
  view: 'table',
  columns: ['name', 'server.ram', 'status'],
  sort: 'field',
  sort_field: 'server.ram',
  direction: 'desc',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}

const DISKS = {
  ...VIEW,
  id: 'v2',
  name: 'Disks',
  q: 'class:disk',
  status: null,
  columns: ['name', 'status'],
  sort: 'name',
  sort_field: null,
  direction: 'asc',
}

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

function as(role: 'owner' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
}

beforeEach(() => {
  localStorage.clear()
  as('owner')
  api.listThings.mockResolvedValue({
    items: [thing('hulk', { 'server.ram': '128' }), thing('zed', { 'server.ram': null })],
    next_cursor: null,
    has_more: false,
    total: 2,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [SERVER] })
  api.lists.mockResolvedValue({ items: [] })
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function open(path: string) {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: ThingsView }],
  })
  await router.push(path)
  // As the app's frame mounts a page: AppScaffold's ConfirmHost beside it.
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}

const lastQuery = () => api.listThings.mock.calls.at(-1)?.[0]
const headers = () =>
  [...document.querySelectorAll('.ik-data-table thead th')].map((th) => th.textContent?.trim())
const cells = () =>
  [...document.querySelectorAll('.ik-data-table tbody tr')].map((row) =>
    [...row.querySelectorAll('td')].map((td) =>
      (td.querySelector('.t-table__name-text') ?? td).textContent?.trim(),
    ),
  )
const header = (label: string) =>
  [...document.querySelectorAll<HTMLElement>('.ik-data-table thead th')].find(
    (th) => th.textContent?.trim() === label,
  )
const chip = (name: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('.t-views__chip')].find(
    (button) => button.textContent?.trim() === name,
  )
const chips = () =>
  [...document.querySelectorAll('.t-views__chip')].map((one) => one.textContent?.trim())
/** A button of the open dialog (the name dialog or a confirmation) that reads `label`. */
const dialogButton = (label: string) =>
  [...(document.querySelector('dialog[open]')?.querySelectorAll('button') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )
async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
/** Opens a view's ⋮ menu and presses the row that starts with `label`. */
async function pick(view: string, label: string) {
  const trigger = document.querySelector<HTMLElement>(`[aria-label="${view}: list actions"]`)
  expect(trigger).not.toBeNull()
  trigger?.click()
  await flushPromises()
  const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
  const row = [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find((one) =>
    one.textContent?.trim().startsWith(label),
  )
  expect(row).toBeDefined()
  row?.click()
  await settle()
}
const button = (text: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find((one) =>
    one.textContent?.trim().startsWith(text),
  )

describe('the Things table', () => {
  it('shows the class fields the address names, asks the server for them, and a dash where one is empty', async () => {
    await open('/things?view=table&cols=name,server.ram,maker')
    expect(headers()).toEqual(['Name', 'RAM', 'Maker'])
    expect(cells()).toEqual([
      ['hulk', '128 GB', 'Supermicro'],
      ['zed', '—', 'Supermicro'],
    ])
    expect(lastQuery()).toMatchObject({ fields: ['server.ram'] })
  })

  it('without the table, asks for no field values', async () => {
    await open('/things?cols=name,server.ram')
    expect(document.querySelector('.ik-data-table')).toBeNull()
    expect(lastQuery()?.fields).toBeUndefined()
  })

  it('a class field header sorts by a sort: term in the search, which the address keeps', async () => {
    await open('/things?view=table&cols=name,server.ram')
    header('RAM')?.querySelector('button')?.click()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place sort:server.ram' })
    expect(lastQuery()).not.toHaveProperty('sort_field')
    expect(router.currentRoute.value.query).toMatchObject({
      view: 'table',
      cols: 'name,server.ram',
      q: 'sort:server.ram',
    })
    header('RAM')?.querySelector('button')?.click()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place sort:server.ram:desc' })
    expect(header('RAM')?.getAttribute('aria-sort')).toBe('descending')
    // The menu's Sort shows the field's sort as Custom; Name's header, the order with nothing typed, takes the term out.
    expect(
      document.querySelector('button[aria-label^="Sort by"]')?.getAttribute('aria-label'),
    ).toBe('Sort by: Custom')
    header('Name')?.querySelector('button')?.click()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place', sort: 'name' })
  })

  it('opens a link as it was sent: query, view, columns and a field sort', async () => {
    await open(
      '/things?q=gpu&view=table&cols=name,status,server.motherboard&sort=server.motherboard&direction=desc',
    )
    expect(headers()).toEqual(['Name', 'Status', 'Motherboard'])
    // From before sort:, the field's sort is a term in the search now.
    expect(lastQuery()).toMatchObject({
      q: 'gpu sort:server.motherboard:desc',
      fields: ['server.motherboard'],
    })
    expect(lastQuery()).not.toHaveProperty('sort_field')
    expect(router.currentRoute.value.query).toMatchObject({
      q: 'gpu sort:server.motherboard:desc',
      view: 'table',
      cols: 'name,status,server.motherboard',
    })
    expect(router.currentRoute.value.query.sort).toBeUndefined()
  })

  it('the Columns picker offers the value fields grouped by class, not a slot, and a column added lands in the address', async () => {
    await open('/things?view=table')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
    button('Columns')?.click()
    await flushPromises()
    const adds = [...document.querySelectorAll('.ik-column-picker__add')].map((one) =>
      one.getAttribute('aria-label'),
    )
    expect(adds).toContain('Add Server RAM')
    expect(adds).toContain('Add Server Motherboard')
    expect(adds).not.toContain('Add Server Bays')
    document.querySelector<HTMLButtonElement>('[aria-label="Add Server RAM"]')?.click()
    await flushPromises()
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty', 'RAM'])
    expect(router.currentRoute.value.query.cols).toBe('name,class,place,status,quantity,server.ram')
    expect(lastQuery()).toMatchObject({ fields: ['server.ram'] })
  })
})

describe('saved views', () => {
  it('a list opened from the Lists page is asked for from the first request, never all things first', async () => {
    let answer: (value: { items: (typeof VIEW)[] }) => void = () => {}
    api.lists.mockReturnValue(new Promise((resolve) => (answer = resolve)))
    await open('/things?list=v1')
    // The lists are still coming: nothing is asked, and no Thing is shown.
    expect(api.listThings).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('Loading things')
    answer({ items: [VIEW] })
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    const asked = api.listThings.mock.calls.map((call) => call[0]?.q)
    expect(asked.length).toBeGreaterThan(0)
    // Saved sorted by a class field before sort:, it sorts by a term in its search.
    expect(asked.every((q) => q === 'class:server status:owned sort:server.ram:desc')).toBe(true)
  })

  it('a list picked over the default search searches by its own query; All things by none', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place' })
    chip('Big servers')?.click()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(lastQuery()).toMatchObject({ q: 'class:server status:owned sort:server.ram:desc' })
    expect(document.querySelector('.t-default-search')).toBeNull()
    chip('All things')?.click()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(lastQuery()?.q).toBeUndefined()
  })

  it('a list that is not there lets the page load what its address says', async () => {
    api.lists.mockResolvedValue({ items: [] })
    await open('/things?list=gone')
    expect(api.listThings).toHaveBeenCalled()
  })

  it('applies a list opened from the Lists page; the address then says its state', async () => {
    api.lists.mockResolvedValue({
      items: [VIEW, { ...VIEW, id: 'l-static', kind: 'static', name: 'Wishlist' }],
    })
    await open('/things?list=v1')
    expect(chip('Big servers')?.getAttribute('aria-pressed')).toBe('true')
    // A static list is no chip: it has its own page.
    expect(chip('Wishlist')).toBeUndefined()
    // A list saved with a status beside its search shows it in the search.
    expect(lastQuery()).toMatchObject({
      q: 'class:server status:owned sort:server.ram:desc',
      sort: 'name',
      direction: 'asc',
    })
    expect(router.currentRoute.value.query.list).toBeUndefined()
    expect(router.currentRoute.value.query.view).toBe('table')
  })

  it('a chip applies its view and is lit while the page shows it; Save as list waits for a change', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things?q=')
    expect(chip('All things')?.getAttribute('aria-pressed')).toBe('true')
    chip('Big servers')?.click()
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(chip('Big servers')?.getAttribute('aria-pressed')).toBe('true')
    expect(headers()).toEqual(['Name', 'RAM', 'Status'])
    // A view saved with a status beside its search shows it in the search.
    expect(lastQuery()).toMatchObject({
      q: 'class:server status:owned sort:server.ram:desc',
      sort: 'name',
      fields: ['server.ram'],
    })
    expect(button('Save as list')).toBeUndefined()
    // A view applied by its link is lit the same.
    expect(router.currentRoute.value.query).toMatchObject({
      view: 'table',
      q: 'class:server status:owned sort:server.ram:desc',
    })
  })

  it('an owner saves the page as a view with its columns, and saves a change into the picked one', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    chip('Big servers')?.click()
    await flushPromises()
    header('Status')?.querySelector('button')?.click()
    await flushPromises()
    expect(chip('Big servers')?.getAttribute('aria-pressed')).toBe('false')

    api.updateList.mockResolvedValue({
      ...VIEW,
      sort: 'status',
      sort_field: null,
      direction: 'asc',
    })
    button('Update “Big servers”')?.click()
    await flushPromises()
    expect(api.updateList).toHaveBeenCalledWith(
      'v1',
      expect.objectContaining({
        columns: ['name', 'server.ram', 'status'],
        sort: 'status',
        sort_field: null,
      }),
    )
    expect(chip('Big servers')?.getAttribute('aria-pressed')).toBe('true')

    header('RAM')?.querySelector('button')?.click()
    await flushPromises()
    api.createList.mockImplementation(async (body) => ({ ...VIEW, ...body, id: 'v2' }))
    button('Save as list')?.click()
    await flushPromises()
    const name = document.querySelector<HTMLInputElement>('input[aria-label="Name"]')
    expect(name).not.toBeNull()
    if (name) {
      name.value = 'By RAM'
      name.dispatchEvent(new Event('input'))
    }
    await flushPromises()
    ;[...document.querySelectorAll<HTMLButtonElement>('button')]
      .find((one) => one.textContent?.trim() === 'Save')
      ?.click()
    await flushPromises()
    expect(api.createList).toHaveBeenCalledWith({
      kind: 'dynamic',
      name: 'By RAM',
      // The status the view had beside its search is saved in it now, the field's sort too.
      q: 'class:server status:owned sort:server.ram',
      status: null,
      place_id: null,
      tag: null,
      view: 'table',
      columns: ['name', 'server.ram', 'status'],
      sort: 'field',
      sort_field: 'server.ram',
      direction: 'asc',
    })
    expect(chip('By RAM')?.getAttribute('aria-pressed')).toBe('true')
  })

  it('a viewer applies views and is offered no Save, Update or view menu', async () => {
    as('viewer')
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    chip('Big servers')?.click()
    await flushPromises()
    expect(chip('Big servers')?.getAttribute('aria-pressed')).toBe('true')
    expect(document.querySelector('[aria-label="Big servers: list actions"]')).toBeNull()
    header('Status')?.querySelector('button')?.click()
    await flushPromises()
    expect(button('Save as list')).toBeUndefined()
    expect(button('Update')).toBeUndefined()
  })

  it('All things un-picks the view: the plain page offers no Update of it', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    chip('Big servers')?.click()
    await settle()
    expect(chip('Big servers')?.getAttribute('aria-pressed')).toBe('true')
    chip('All things')?.click()
    await settle()
    expect(chip('All things')?.getAttribute('aria-pressed')).toBe('true')
    expect(button('Update')).toBeUndefined()
    expect(button('Save as list')).toBeDefined()
  })

  it('an owner renames the lit view: one PATCH of its name, the chip relabelled in name order', async () => {
    api.lists.mockResolvedValue({ items: [VIEW, DISKS] })
    await open('/things')
    chip('Big servers')?.click()
    await settle()
    api.updateList.mockResolvedValue({ ...VIEW, name: 'Zed servers' })
    await pick('Big servers', 'Rename')
    const name = document.querySelector<HTMLInputElement>('input[aria-label="Name"]')
    expect(name?.value).toBe('Big servers')
    if (name) {
      name.value = 'Zed servers'
      name.dispatchEvent(new Event('input'))
    }
    await flushPromises()
    dialogButton('Rename')?.click()
    await settle()
    expect(api.updateList).toHaveBeenCalledTimes(1)
    expect(api.updateList).toHaveBeenCalledWith('v1', { name: 'Zed servers' })
    expect(api.createList).not.toHaveBeenCalled()
    expect(chips()).toEqual(['All things', 'Disks', 'Zed servers'])
  })

  it('deleting a view asks first: declined, nothing is sent; confirmed, it is deleted and its chip goes', async () => {
    api.lists.mockResolvedValue({ items: [VIEW, DISKS] })
    await open('/things')
    chip('Big servers')?.click()
    await settle()
    api.deleteList.mockResolvedValue(undefined)

    await pick('Big servers', 'Delete')
    expect(dialogButton('Delete')).toBeDefined()
    dialogButton('Cancel')?.click()
    await settle()
    expect(api.deleteList).not.toHaveBeenCalled()
    expect(chips()).toEqual(['All things', 'Big servers', 'Disks'])

    await pick('Big servers', 'Delete')
    dialogButton('Delete')?.click()
    await settle()
    expect(api.deleteList).toHaveBeenCalledWith('v1')
    expect(chips()).toEqual(['All things', 'Disks'])
  })

  it('a viewer of a workspace with no views sees All things alone, and nothing to save', async () => {
    as('viewer')
    await open('/things?view=table')
    expect(
      [...document.querySelectorAll('.t-views__chip')].map((one) => one.textContent?.trim()),
    ).toEqual(['All things'])
    expect(button('Save as list')).toBeUndefined()
  })
})
