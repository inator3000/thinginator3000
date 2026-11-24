// A Things list sorted by what a card or row does not show (`sort:cpu.cores:desc`)
// says it: the second line of each card and row is the sorted-by value, named
// ("Cores · 16"), in place of where the Thing lives, and the path again for a
// Thing without one. The table adds the sorted-by column after Name for as long
// as the list is sorted by it, without making it one of the chosen columns.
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

const thing = (name: string, fields: Record<string, string | null>, hidden: string[] = []) => ({
  id: `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`,
  parent_id: null,
  name,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'AMD',
  model: null,
  serial_number: 'SN-1',
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [
    { id: 'p1', name: 'Kitchen', is_place: true },
    { id: 'p2', name: 'Rack', is_place: true },
  ],
  children_count: 0,
  inside_count: 0,
  slot_field_id: null,
  classes: [{ id: 'c1', name: 'CPU' }],
  missing_required: [],
  hidden_fields: hidden,
  cover: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields,
})

const CPU = {
  id: 'c1',
  name: 'CPU',
  fields: [
    { id: 'f1', name: 'Cores', type: 'number', unit: null, required: false },
    { id: 'f2', name: 'Cache', type: 'number', unit: 'MB', required: false },
  ],
}

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  // The server gives a Thing's value of each field asked for, and nothing of the others.
  api.listThings.mockImplementation(async (params: { fields?: string[] }) => {
    const asked = (values: Record<string, string | null>) =>
      Object.fromEntries((params.fields ?? []).map((key) => [key, values[key] ?? null]))
    return {
      items: [
        thing('ryzen', asked({ 'cpu.cores': '16', 'cpu.cache': '128', 'details.firmware': '2.1' })),
        // Its workspace leaves the serial number out of its pages.
        thing('mystery', asked({}), ['serial_number']),
      ],
      next_cursor: null,
      has_more: false,
      total: 2,
    }
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [CPU] })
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
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await settle()
}

async function typeSearch(text: string) {
  const input = document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')
  expect(input).not.toBeNull()
  if (input) {
    input.value = text
    input.dispatchEvent(new Event('input'))
  }
  await settle()
}

const lastQuery = () => api.listThings.mock.calls.at(-1)?.[0]
/** Each card's second line, by the Thing's name. */
const cardLines = () =>
  Object.fromEntries(
    [...document.querySelectorAll('.t-tile')].map((tile) => [
      tile.querySelector('.t-tile__name')?.textContent?.trim(),
      tile.querySelector('.t-tile__meta')?.textContent?.replace(/\s+/g, ' ').trim(),
    ]),
  )
/** Each match's second line in the tree, by the Thing's name. */
const rowLines = () =>
  Object.fromEntries(
    [...document.querySelectorAll('.t-tree__row--match')].map((row) => [
      row.querySelector('.t-tree__label')?.textContent?.trim(),
      row.querySelector('.t-tree__sub')?.textContent?.replace(/\s+/g, ' ').trim(),
    ]),
  )
/** The places the tree shows the matches in (a chain of single places is one row). */
const placeRows = () =>
  [...document.querySelectorAll('[role="treeitem"]:not(.t-tree__row--match) .t-tree__name')].map(
    (name) => name.getAttribute('title'),
  )
const headers = () =>
  [...document.querySelectorAll('.ik-data-table thead th')].map((th) => th.textContent?.trim())
const header = (label: string) =>
  [...document.querySelectorAll<HTMLElement>('.ik-data-table thead th')].find(
    (th) => th.textContent?.trim() === label,
  )
const firstRowCells = () =>
  [...(document.querySelector('.ik-data-table tbody tr')?.querySelectorAll('td') ?? [])].map((td) =>
    (td.querySelector('.t-table__name-text') ?? td).textContent?.trim(),
  )

describe('a list sorted by a class field', () => {
  it('cards say the value, named, in place of the path; a Thing without one keeps its path', async () => {
    await open('/things?view=cards&q=sort:cpu.cores:desc')
    expect(lastQuery()?.fields).toEqual(['cpu.cores'])
    const lines = Object.values(cardLines())
    expect(lines).toContain('Cores · 16')
    expect(lines.filter((line) => line?.includes('Kitchen'))).toHaveLength(1)
  })

  it("the tree's rows say the value, named, in place of maker and model; a Thing without one keeps them", async () => {
    await open('/things?q=sort:cpu.cores:desc')
    const lines = rowLines()
    expect(lines.ryzen).toBe('Cores · 16')
    expect(lines.mystery).toBe('AMD')
    expect(placeRows()).toEqual(['Kitchen › Rack'])
  })

  it('names the first sort only, with its unit', async () => {
    await open('/things?q=sort:cpu.cache:desc sort:cpu.cores')
    expect(lastQuery()?.fields).toEqual(['cpu.cache', 'cpu.cores'])
    expect(rowLines().ryzen).toBe('Cache · 128 MB')
  })

  it('a built-in sort no card shows says its value too: when the Thing was added', async () => {
    await open('/things?view=cards&q=sort:added:desc')
    expect(lastQuery()?.fields).toBeUndefined()
    expect(cardLines().ryzen).toBe('Added · 1 Jan 2026')
  })

  it("a built-in field the Thing's pages leave out stays out: that Thing keeps its maker", async () => {
    await open('/things?q=sort:serial')
    const lines = rowLines()
    expect(lines.ryzen).toBe('Serial · SN-1')
    expect(lines.mystery).toBe('AMD')
  })

  it('a sort by name leaves the path on every card and row, and asks for no field', async () => {
    await open('/things?view=cards')
    expect(lastQuery()?.fields).toBeUndefined()
    expect(Object.values(cardLines()).every((line) => line?.includes('Kitchen'))).toBe(true)
  })
})

describe('a field the workspace added to Details', () => {
  const FIRMWARE = {
    items: [
      {
        key: 'details',
        name: 'Details',
        fields: [],
        custom_fields: [{ id: 'f9', name: 'Firmware', type: 'text', unit: null, required: false }],
        things_count: 2,
      },
    ],
  }

  it('says its value on a row when the list is sorted by it', async () => {
    api.builtinClasses.mockResolvedValue(FIRMWARE)
    await open('/things?q=sort:details.firmware:desc')
    expect(lastQuery()?.fields).toEqual(['details.firmware'])
    expect(rowLines().ryzen).toBe('Firmware · 2.1')
    expect(rowLines().mystery).toBe('AMD')
  })

  it('is a table column shown for its sort', async () => {
    api.builtinClasses.mockResolvedValue(FIRMWARE)
    await open('/things?view=table&q=sort:details.firmware:desc')
    expect(headers()).toEqual(['Name', 'Firmware', 'Class', 'Place', 'Status', 'Qty'])
    expect(firstRowCells().slice(0, 2)).toEqual(['ryzen', '2.1'])
  })

  it('is a column the table keeps when chosen', async () => {
    api.builtinClasses.mockResolvedValue(FIRMWARE)
    await open('/things?view=table&cols=name,details.firmware')
    expect(headers()).toEqual(['Name', 'Firmware'])
    expect(lastQuery()?.fields).toEqual(['details.firmware'])
  })
})

describe('the table sorted by a class field', () => {
  it('shows its column after Name, sorted, without choosing it; the column goes with the sort', async () => {
    await open('/things?view=table&q=sort:cpu.cores:desc')
    expect(headers()).toEqual(['Name', 'Cores', 'Class', 'Place', 'Status', 'Qty'])
    expect(header('Cores')?.getAttribute('aria-sort')).toBe('descending')
    expect(firstRowCells().slice(0, 2)).toEqual(['ryzen', '16'])
    // Not one of the chosen columns: not remembered, not in the address.
    expect(localStorage.getItem('thinginator.columns:w1') ?? '').not.toContain('cpu.cores')
    expect(router.currentRoute.value.query.cols).toBeUndefined()
    // The old address's view is a layout: term in the search now: kept, the sort taken out.
    expect(router.currentRoute.value.query.q).toContain('layout:table')
    await typeSearch('layout:table')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
  })

  it('marks a chosen column sorted rather than showing it twice', async () => {
    await open('/things?view=table&cols=name,status,cpu.cores&q=sort:cpu.cores:desc')
    expect(headers()).toEqual(['Name', 'Status', 'Cores'])
    expect(header('Cores')?.getAttribute('aria-sort')).toBe('descending')
  })

  it('adds a column for each sort, in their order', async () => {
    await open('/things?view=table&cols=name,status&q=sort:cpu.cache:desc sort:cpu.cores')
    expect(headers()).toEqual(['Name', 'Cache', 'Cores', 'Status'])
  })

  it('asks for the sorted-by fields before the chosen ones when there are more than a list may ask for', async () => {
    // Columns holds Name and 39 more; two sorts make one field too many.
    const chosen = Array.from({ length: 39 }, (_, i) => `cpu.extra_${i}`)
    await open(
      `/things?view=table&cols=name,${chosen.join(',')}&q=sort:cpu.cores:desc sort:cpu.cache`,
    )
    expect(lastQuery()?.fields).toHaveLength(40)
    expect(lastQuery()?.fields).toEqual(expect.arrayContaining(['cpu.cores', 'cpu.cache']))
  })

  it('adds nothing for a sort by name', async () => {
    await open('/things?view=table&cols=name,status&q=sort:name:desc')
    expect(headers()).toEqual(['Name', 'Status'])
  })
})

describe('the table sorted when a Thing was added', () => {
  it('shows Added after Name, newest first, without choosing it; the column goes with the sort', async () => {
    await open('/things?view=table&q=sort:added:desc')
    expect(headers()).toEqual(['Name', 'Added', 'Class', 'Place', 'Status', 'Qty'])
    expect(header('Added')?.getAttribute('aria-sort')).toBe('descending')
    expect(firstRowCells().slice(0, 2)).toEqual(['ryzen', '1 Jan 2026'])
    expect(router.currentRoute.value.query.cols).toBeUndefined()
    // The old address's view is a layout: term in the search now: kept, the sort taken out.
    expect(router.currentRoute.value.query.q).toContain('layout:table')
    await typeSearch('layout:table')
    expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty'])
  })
})

describe('the table sorted by several terms', () => {
  const arrow = (label: string) => header(label)?.querySelector('.ik-data-table__arrow')

  it('every sorted header shows its arrow, the first one the sort, each later one its own way', async () => {
    await open('/things?view=table&cols=name,status&q=sort:cpu.cores:desc sort:added')
    expect(headers()).toEqual(['Name', 'Cores', 'Added', 'Status'])
    expect(header('Cores')?.getAttribute('aria-sort')).toBe('descending')
    expect(header('Added')?.classList.contains('ik-data-table__head--then')).toBe(true)
    expect(arrow('Added')?.classList.contains('ik-data-table__arrow--desc')).toBe(false)
    expect(header('Status')?.classList.contains('ik-data-table__head--then')).toBe(false)
  })

  it('a press on a later sorted header sorts by it in place of the first, not twice', async () => {
    await open('/things?view=table&cols=name,status&q=sort:cpu.cores:desc sort:added sort:name')
    header('Added')?.querySelector('button')?.click()
    await settle()
    expect(router.currentRoute.value.query.q).toBe('sort:added:desc sort:name layout:table')
    expect(headers()).toEqual(['Name', 'Added', 'Status'])
    expect(header('Added')?.getAttribute('aria-sort')).toBe('descending')
    expect(header('Name')?.classList.contains('ik-data-table__head--then')).toBe(true)
  })
})
