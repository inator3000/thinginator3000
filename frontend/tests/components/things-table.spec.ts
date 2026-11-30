// The Things page's Table view, the head over its results, and saved views. The table asks the server
// for the class fields it shows and sorts by a header there (a class
// field's as sort=field); the address keeps view, columns and sort, so a
// link opens the same table. Rows, Cards and Table share one head: the list
// switcher, the count, and Columns with the table. A dynamic list chosen in
// the switcher applies its search, filters, view, columns and sort, is
// checked while the page shows exactly that, and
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
  updateThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import { formatMoney } from '../../src/lib/currency'
import ThingsView from '../../src/views/things/ThingsView.vue'
import { pressSaveKey } from './save-key'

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

// The page's last search: a tree's request for what a Thing holds left out.
const lastQuery = () => api.listThings.mock.calls.filter(([query]) => !query?.parent_id).at(-1)?.[0]
const headers = () =>
  [...document.querySelectorAll('.ik-data-table thead th')].map((th) => th.textContent?.trim())
const cells = () =>
  [...document.querySelectorAll('.ik-data-table tbody tr[data-key]')].map((row) =>
    [...row.querySelectorAll('td')].map((td) =>
      (td.querySelector('.t-table__name-text') ?? td).textContent?.trim(),
    ),
  )
const header = (label: string) =>
  [...document.querySelectorAll<HTMLElement>('.ik-data-table thead th')].find(
    (th) => th.textContent?.trim() === label,
  )
/** The list switcher at the head of the results. */
const switcher = () =>
  document.querySelector<HTMLButtonElement>('.t-results__head [aria-haspopup="menu"]')
/** The switcher menu's rows: the lists (radios), then what an editor can do. */
const listRows = () => {
  const menu = document.getElementById(switcher()?.getAttribute('aria-controls') ?? '')
  return [
    ...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"], [role="menuitemradio"]') ?? []),
  ]
}
/** The lists the switcher offers, by name. */
const lists = () =>
  listRows()
    .filter((row) => row.getAttribute('role') === 'menuitemradio')
    .map((row) => row.textContent?.trim())
/** The list the page shows: the switcher's checked row; its button names it too. */
function shown() {
  const row = listRows().find((one) => one.getAttribute('aria-checked') === 'true')
  return row ? (row.textContent?.trim() ?? '') : null
}
/** Does the switcher's menu offer a row that starts with `label`? */
const offers = (label: string) =>
  listRows().some((row) => row.textContent?.trim().startsWith(label))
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
/** Opens the switcher and presses the row that starts with `label`. */
async function choose(label: string) {
  const trigger = switcher()
  expect(trigger).not.toBeNull()
  trigger?.click()
  await flushPromises()
  expect(trigger?.getAttribute('aria-expanded')).toBe('true')
  const row = listRows().find((one) => one.textContent?.trim().startsWith(label))
  expect(row, label).toBeDefined()
  row?.click()
  await settle()
}
/** Writes `text` into the search box, as typed, and waits for the page to search by it. */
async function typeSearch(text: string) {
  const input = document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')
  expect(input).not.toBeNull()
  if (input) {
    input.value = text
    input.dispatchEvent(new Event('input'))
  }
  await settle()
}
const button = (text: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find((one) =>
    one.textContent?.trim().startsWith(text),
  )

describe('a counted thing in the Things table', () => {
  const button = (label: string) =>
    document.querySelector<HTMLButtonElement>(`.ik-data-table [aria-label="${label}"]`)

  beforeEach(() => {
    api.listThings.mockResolvedValue({
      items: [
        { ...thing('fuse'), quantity: 1, counted: true },
        { ...thing('hulk'), counted: false },
      ],
      next_cursor: null,
      has_more: false,
      total: 2,
    })
  })

  it('steps its Qty in place: one PATCH a press, down to 0', async () => {
    api.updateThing.mockImplementation(async (id: string, patch: { quantity: number }) => ({
      ...thing('fuse'),
      id,
      quantity: patch.quantity,
      counted: true,
    }))
    await open('/things?view=table&cols=name,quantity')

    expect(button('One more hulk')).toBeNull()
    button('One fewer fuse')?.click()
    await flushPromises()

    expect(api.updateThing).toHaveBeenCalledTimes(1)
    expect(api.updateThing.mock.calls[0]?.[1]).toEqual({ quantity: 0 })
    expect(cells()[0]).toEqual(['fuse', '−0+'])
    expect(button('One fewer fuse')?.disabled).toBe(true)
    // The press opened nothing.
    expect(router.currentRoute.value.path).toBe('/things')
  })

  it('shows a viewer the count only', async () => {
    as('viewer')
    await open('/things?view=table&cols=name,quantity')
    expect(button('One fewer fuse')).toBeNull()
    expect(cells()[0]).toEqual(['fuse', '1'])
  })
})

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
    // The address's old ?view=table is a layout: term in the search now.
    expect(lastQuery()).toMatchObject({
      q: 'status:owned -is:place layout:table sort:server.ram',
    })
    expect(lastQuery()).not.toHaveProperty('sort_field')
    expect(router.currentRoute.value.query).toMatchObject({
      cols: 'name,server.ram',
      q: 'layout:table sort:server.ram',
    })
    expect(router.currentRoute.value.query.view).toBeUndefined()
    header('RAM')?.querySelector('button')?.click()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(lastQuery()).toMatchObject({
      q: 'status:owned -is:place layout:table sort:server.ram:desc',
    })
    expect(header('RAM')?.getAttribute('aria-sort')).toBe('descending')
    // The menu's Sort shows the field's sort as Custom; Name's header, the order with nothing typed, takes the term out.
    expect(
      document.querySelector('button[aria-label^="Sort by"]')?.getAttribute('aria-label'),
    ).toBe('Sort by (sort:server.ram:desc): Custom')
    header('Name')?.querySelector('button')?.click()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place layout:table', sort: 'name' })
  })

  it('Price (sum): asked of the server, shown as money, its header sorts by sort:sum(price) from the largest', async () => {
    api.listThings.mockResolvedValue({
      items: [thing('hulk', { 'sum(price)': '1760.00 EUR' }), thing('zed', { 'sum(price)': null })],
      next_cursor: null,
      has_more: false,
      total: 2,
    })
    // A link from before sum( ): its total(price) column is the same one.
    await open('/things?view=table&cols=name,total(price)')
    expect(headers()).toEqual(['Name', 'Price (sum)'])
    expect(lastQuery()).toMatchObject({ fields: ['sum(price)'] })
    expect(cells()).toEqual([
      ['hulk', formatMoney('1760', 'EUR')],
      ['zed', '—'],
    ])
    header('Price (sum)')?.querySelector('button')?.click()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
    expect(lastQuery()).toMatchObject({
      q: 'status:owned -is:place layout:table sort:sum(price):desc',
    })
    expect(header('Price (sum)')?.getAttribute('aria-sort')).toBe('descending')
  })

  it('a search sorted by total(price) shows the arrow on Price (sum), not a second column', async () => {
    await open('/things?view=table&cols=name,sum(price)&q=sort:total(price):desc')
    expect(headers()).toEqual(['Name', 'Price (sum)'])
    expect(header('Price (sum)')?.getAttribute('aria-sort')).toBe('descending')
  })

  it('opens a link as it was sent: query, view, columns and a field sort', async () => {
    await open(
      '/things?q=gpu&view=table&cols=name,status,server.motherboard&sort=server.motherboard&direction=desc',
    )
    expect(headers()).toEqual(['Name', 'Status', 'Motherboard'])
    // From before sort: and layout:, the field's sort and the view are terms in the search now.
    expect(lastQuery()).toMatchObject({
      q: 'gpu sort:server.motherboard:desc layout:table',
      fields: ['server.motherboard'],
    })
    expect(lastQuery()).not.toHaveProperty('sort_field')
    expect(router.currentRoute.value.query).toMatchObject({
      q: 'gpu sort:server.motherboard:desc layout:table',
      cols: 'name,status,server.motherboard',
    })
    expect(router.currentRoute.value.query.sort).toBeUndefined()
    expect(router.currentRoute.value.query.view).toBeUndefined()
  })

  it('the Columns picker offers the value fields grouped by class, not a slot, and a column added lands in the address', async () => {
    await open('/things?view=table')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty'])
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
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty', 'RAM'])
    expect(router.currentRoute.value.query.cols).toBe('name,class,place,status,quantity,server.ram')
    expect(lastQuery()).toMatchObject({ fields: ['server.ram'] })
  })

  it('the Columns picker offers the fields added to Details and Purchase under their block', async () => {
    api.builtinClasses.mockResolvedValue({
      items: [
        {
          key: 'purchase',
          name: 'Purchase & warranty',
          fields: [],
          custom_fields: [{ id: 'f9', name: 'Order no', type: 'number', unit: null }],
          things_count: 0,
        },
      ],
    })
    await open('/things?view=table')
    button('Columns')?.click()
    await flushPromises()
    document
      .querySelector<HTMLButtonElement>('[aria-label="Add Purchase & warranty Order no"]')
      ?.click()
    await flushPromises()
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty', 'Order no'])
    expect(lastQuery()).toMatchObject({ fields: ['purchase.order_no'] })
  })

  it('Added is a column to choose, off until chosen: it shows when each Thing was added and is remembered', async () => {
    await open('/things?view=table')
    expect(headers()).not.toContain('Added')
    button('Columns')?.click()
    await flushPromises()
    document.querySelector<HTMLButtonElement>('[aria-label="Add Added"]')?.click()
    await flushPromises()
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty', 'Added'])
    expect(cells().map((row) => row.at(-1))).toEqual(['1 Jan 2026', '1 Jan 2026'])
    expect(router.currentRoute.value.query.cols).toBe('name,class,place,status,quantity,added')
    expect(lastQuery()?.fields).toBeUndefined()
    // Remembered: the page opened again at a bare address shows it.
    wrapper?.unmount()
    await open('/things?view=table')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Qty', 'Added'])
  })
})

describe('the results head', () => {
  for (const view of ['rows', 'cards', 'table'] as const) {
    it(`heads ${view} with the list switcher and the count; Columns with the table only`, async () => {
      api.lists.mockResolvedValue({ items: [VIEW] })
      await open(`/things?view=${view}&q=`)
      const head = document.querySelector<HTMLElement>('.t-results__head')
      expect(head).not.toBeNull()
      expect(head?.querySelector('[aria-haspopup="menu"]')).toBe(switcher())
      expect(switcher()?.textContent?.trim()).toBe('All things')
      expect(head?.textContent).toContain('2 things')
      const columns = [...(head?.querySelectorAll('button') ?? [])].some(
        (one) => one.textContent?.trim() === 'Columns',
      )
      expect(columns).toBe(view === 'table')
      // The count is said once, in the head.
      expect(document.body.textContent?.split('2 things').length).toBe(2)
      // One Columns on the page, not a second in the table's own bar.
      expect(
        [...document.querySelectorAll('button')].filter(
          (one) => one.textContent?.trim() === 'Columns',
        ).length,
      ).toBe(view === 'table' ? 1 : 0)
    })
  }

  it('the lists are picked in the results head, under the search: no row of them above it', async () => {
    api.lists.mockResolvedValue({ items: [VIEW, DISKS] })
    await open('/things')
    const search = document.querySelector('input[aria-label="Search things"]')
    expect(search).not.toBeNull()
    const named = (text: string) =>
      [...document.querySelectorAll<HTMLElement>('button, a')].filter(
        (one) => one.textContent?.trim() === text && !one.closest('[role="menu"]'),
      )
    // Nothing on the page outside the switcher's menu offers a list by name.
    expect(named('Big servers')).toEqual([])
    expect(named('Disks')).toEqual([])
    expect(named('All things')).toEqual([switcher()])
    expect(search && switcher() && search.compareDocumentPosition(switcher() as Node)).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )
  })

  it('a list that matches nothing keeps its head, so another list can be chosen', async () => {
    api.lists.mockResolvedValue({ items: [VIEW, DISKS] })
    await open('/things')
    api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
    await choose('Disks')
    expect(document.body.textContent).toContain('Nothing matches')
    expect(shown()).toBe('Disks')
    await choose('All things')
    expect(lastQuery()?.q).toBeUndefined()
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
    expect(
      asked.every((q) => q === 'class:server status:owned sort:server.ram:desc layout:table'),
    ).toBe(true)
  })

  it('a list picked over the default search searches by its own query; All things by none', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place' })
    await choose('Big servers')
    expect(lastQuery()).toMatchObject({
      q: 'class:server status:owned sort:server.ram:desc layout:table',
    })
    expect(document.querySelector('.t-default-search')).toBeNull()
    await choose('All things')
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
    expect(shown()).toBe('Big servers')
    // A static list is not offered: it has its own page.
    expect(lists()).toEqual(['All things', 'Big servers'])
    // A list saved with a status beside its search shows it in the search.
    expect(lastQuery()).toMatchObject({
      q: 'class:server status:owned sort:server.ram:desc layout:table',
      sort: 'name',
      direction: 'asc',
    })
    expect(router.currentRoute.value.query.list).toBeUndefined()
    // Its view is the search's layout: term, said with it.
    expect(router.currentRoute.value.query.view).toBeUndefined()
  })

  it('a list chosen applies its view and is checked while the page shows it; Save as list waits for a change', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things?q=')
    expect(shown()).toBe('All things')
    await choose('Big servers')
    expect(shown()).toBe('Big servers')
    expect(switcher()?.textContent?.trim()).toBe('Big servers')
    // Its class brings its other field on its own; its status:owned keeps Status out.
    expect(headers()).toEqual(['Name', 'RAM', 'Motherboard'])
    // A view saved with a status beside its search shows it in the search.
    expect(lastQuery()).toMatchObject({
      q: 'class:server status:owned sort:server.ram:desc layout:table',
      sort: 'name',
      fields: ['server.ram', 'server.motherboard'],
    })
    expect(offers('Save as list')).toBe(false)
    // A view applied by its link is lit the same.
    expect(router.currentRoute.value.query).toMatchObject({
      q: 'class:server status:owned sort:server.ram:desc layout:table',
    })
  })

  it('Save as list: Ctrl+S in the name saves the list as Save does, and nothing without a name', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    await choose('Big servers')
    header('Motherboard')?.querySelector('button')?.click()
    await flushPromises()
    api.createList.mockImplementation(async (body) => ({ ...VIEW, ...body, id: 'v2' }))
    await choose('Save as list')
    const name = document.querySelector<HTMLInputElement>('input[aria-label="Name"]')
    expect(await pressSaveKey(name)).toBe(true)
    expect(api.createList).not.toHaveBeenCalled()
    name!.value = 'By board'
    name!.dispatchEvent(new Event('input'))
    await flushPromises()
    await pressSaveKey(name)
    expect(api.createList).toHaveBeenCalledOnce()
    expect(api.createList.mock.calls[0]?.[0]).toMatchObject({ name: 'By board' })
  })

  it('an owner saves the page as a view with its columns, and saves a change into the picked one', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    await choose('Big servers')
    // Its class's Motherboard, shown on its own, sorts it as a chosen column does.
    header('Motherboard')?.querySelector('button')?.click()
    await flushPromises()
    expect(shown()).toBeNull()

    api.updateList.mockResolvedValue({
      ...VIEW,
      sort: 'field',
      sort_field: 'server.motherboard',
      direction: 'asc',
    })
    await choose('Update “Big servers”')
    expect(api.updateList).toHaveBeenCalledWith(
      'v1',
      expect.objectContaining({
        // The chosen columns: Status stays among them, kept out only while the search fixes it.
        columns: ['name', 'server.ram', 'status'],
        sort: 'field',
        sort_field: 'server.motherboard',
      }),
    )
    expect(shown()).toBe('Big servers')

    header('RAM')?.querySelector('button')?.click()
    await flushPromises()
    api.createList.mockImplementation(async (body) => ({ ...VIEW, ...body, id: 'v2' }))
    await choose('Save as list')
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
      // The status the view had beside its search is saved in it now, the field's sort and its view too.
      q: 'class:server status:owned sort:server.ram layout:table',
      status: null,
      place_id: null,
      tag: null,
      view: 'table',
      columns: ['name', 'server.ram', 'status'],
      pins: [],
      sort: 'field',
      sort_field: 'server.ram',
      direction: 'asc',
    })
    expect(shown()).toBe('By RAM')
  })

  it('a viewer applies views and is offered no Save, Update, Rename, Share or Delete', async () => {
    as('viewer')
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    await choose('Big servers')
    expect(shown()).toBe('Big servers')
    expect(['Rename', 'Share link', 'Delete'].filter(offers)).toEqual([])
    header('Motherboard')?.querySelector('button')?.click()
    await flushPromises()
    expect(offers('Save as list')).toBe(false)
    expect(offers('Update')).toBe(false)
  })

  it('All things un-picks the view: the plain page offers no Update of it', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    await choose('Big servers')
    expect(shown()).toBe('Big servers')
    await choose('All things')
    expect(shown()).toBe('All things')
    expect(offers('Update')).toBe(false)
    expect(offers('Save as list')).toBe(true)
  })

  it('Rename: Ctrl+S sends a new name as Rename does, and nothing for the name it has', async () => {
    api.lists.mockResolvedValue({ items: [VIEW, DISKS] })
    await open('/things')
    await choose('Big servers')
    api.updateList.mockResolvedValue({ ...VIEW, name: 'Zed servers' })
    await choose('Rename')
    const name = document.querySelector<HTMLInputElement>('input[aria-label="Name"]')
    expect(dialogButton('Rename')?.getAttribute('title')).toMatch(/^Rename \(/)
    expect(await pressSaveKey(name)).toBe(true)
    expect(api.updateList).not.toHaveBeenCalled()
    name!.value = 'Zed servers'
    name!.dispatchEvent(new Event('input'))
    await flushPromises()
    await pressSaveKey(name)
    await settle()
    expect(api.updateList).toHaveBeenCalledExactlyOnceWith('v1', { name: 'Zed servers' })
  })

  it('an owner renames the lit view: one PATCH of its name, the list relabelled in name order', async () => {
    api.lists.mockResolvedValue({ items: [VIEW, DISKS] })
    await open('/things')
    await choose('Big servers')
    api.updateList.mockResolvedValue({ ...VIEW, name: 'Zed servers' })
    await choose('Rename')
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
    expect(lists()).toEqual(['All things', 'Disks', 'Zed servers'])
  })

  it('deleting a view asks first: declined, nothing is sent; confirmed, it is deleted and leaves the switcher', async () => {
    api.lists.mockResolvedValue({ items: [VIEW, DISKS] })
    await open('/things')
    await choose('Big servers')
    api.deleteList.mockResolvedValue(undefined)

    await choose('Delete')
    expect(dialogButton('Delete')).toBeDefined()
    dialogButton('Cancel')?.click()
    await settle()
    expect(api.deleteList).not.toHaveBeenCalled()
    expect(lists()).toEqual(['All things', 'Big servers', 'Disks'])

    await choose('Delete')
    dialogButton('Delete')?.click()
    await settle()
    expect(api.deleteList).toHaveBeenCalledWith('v1')
    expect(lists()).toEqual(['All things', 'Disks'])
  })

  it('the switcher names All things for an empty search box, the default search applied', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things')
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place' })
    expect(switcher()?.textContent?.trim()).toBe('All things')
    expect(shown()).toBe('All things')
    // Chosen while checked, it changes nothing: the default search stays.
    const calls = api.listThings.mock.calls.length
    await choose('All things')
    expect(api.listThings.mock.calls.length).toBe(calls)
    expect(lastQuery()).toMatchObject({ q: 'status:owned -is:place' })
    expect(shown()).toBe('All things')
  })

  it('a search no list saved is a Custom search: named so, nothing checked', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things?q=class:disk')
    expect(switcher()?.textContent?.trim()).toBe('Custom search')
    expect(shown()).toBeNull()
    expect(offers('Save as list')).toBe(true)
    await typeSearch('')
    expect(switcher()?.textContent?.trim()).toBe('All things')
    expect(shown()).toBe('All things')
  })

  it('a list opened, its search changed: Custom search, its Update still offered', async () => {
    api.lists.mockResolvedValue({ items: [VIEW] })
    await open('/things?list=v1')
    expect(switcher()?.textContent?.trim()).toBe('Big servers')
    expect(shown()).toBe('Big servers')
    await typeSearch('class:server status:owned sort:server.ram:desc rack')
    expect(switcher()?.textContent?.trim()).toBe('Custom search')
    expect(shown()).toBeNull()
    expect(offers('Update “Big servers”')).toBe(true)
    expect(offers('Save as list')).toBe(true)
    // Typed back to the list's own search, the list is shown again.
    await typeSearch('class:server status:owned sort:server.ram:desc layout:table')
    expect(switcher()?.textContent?.trim()).toBe('Big servers')
    expect(shown()).toBe('Big servers')
  })

  it('a viewer of a workspace with no views sees All things alone, and nothing to save', async () => {
    as('viewer')
    await open('/things?view=table')
    expect(lists()).toEqual(['All things'])
    expect(offers('Save as list')).toBe(false)
  })
})
