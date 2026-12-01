// The Things page's Tree view over a tree several levels deep (Home › Rack ›
// server › motherboard › CPU and RAM), in Chromium: with no search each node
// opened shows all it holds, no "+N not matching" to click; Open all opens every
// level down to what holds nothing, with a search or without, Close all
// closes them all, and the button says which it will do.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
  })),
  listThings: vi.fn(),
  listChildren: vi.fn(),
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

interface Step {
  id: string
  name: string
  is_place: boolean
}
const uuid = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
// Each Thing: its number, name, parent's name, whether it is a place.
const SHAPE: [number, string, string | null, boolean][] = [
  [1, 'Home', null, true],
  [2, 'Rack', 'Home', true],
  [3, 'Shelf', 'Home', true],
  [10, 'srv1', 'Rack', false],
  [11, 'mb1', 'srv1', false],
  [12, 'cpu1', 'mb1', false],
  [13, 'ram1', 'mb1', false],
  [20, 'srv2', 'Rack', false],
  [21, 'mb2', 'srv2', false],
  [22, 'ram2', 'mb2', false],
  [30, 'cable', 'Shelf', false],
  [31, 'lamp', 'Shelf', false],
]
const byName = new Map(SHAPE.map(([n, name, parent, isPlace]) => [name, { n, parent, isPlace }]))
const stepOf = (name: string): Step => {
  const one = byName.get(name)!
  return { id: uuid(one.n), name, is_place: one.isPlace }
}
const pathOf = (name: string): Step[] => {
  const parent = byName.get(name)?.parent
  return parent ? [...pathOf(parent), stepOf(parent)] : []
}
const inside = (name: string) => SHAPE.filter(([, , parent]) => parent === name).map(([, n]) => n)
function thing(name: string) {
  const path = pathOf(name)
  const count = inside(name).length
  return {
    id: stepOf(name).id,
    parent_id: path.at(-1)?.id ?? null,
    name,
    asset_id: null,
    asset_label: null,
    is_place: stepOf(name).is_place,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    serial_number: null,
    purchased_at: null,
    price: null,
    currency: null,
    warranty_until: null,
    tags: [],
    path,
    children_count: count,
    inside_count: count,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    created_at: '2026-10-01T10:00:00Z',
    updated_at: '2026-10-01T10:00:00Z',
    fields: {},
  }
}
const nameOfId = new Map(SHAPE.map(([n, name]) => [uuid(n), name]))
// How many boxes the Shelf holds besides the cable and the lamp.
let boxes = 0
const box = (n: number) => ({
  ...thing('cable'),
  id: uuid(1000 + n),
  name: `box ${String(n).padStart(3, '0')}`,
  children_count: 0,
  inside_count: 0,
})
// A parent's contents by name, `limit` of them from where `cursor` says.
const contentsOf = (id: string, limit = 200, cursor?: string) => {
  const all = [
    ...(nameOfId.get(id) === 'Shelf' ? Array.from({ length: boxes }, (_, n) => box(n)) : []),
    ...SHAPE.filter(([, , parent]) => parent === nameOfId.get(id)).map(([, name]) => thing(name)),
  ]
  const from = Number(cursor ?? 0)
  const items = all.slice(from, from + limit)
  const more = from + limit < all.length
  return { items, total: all.length, next_cursor: more ? `${from + limit}` : null, has_more: more }
}
const PLACES = SHAPE.filter(([, , , isPlace]) => isPlace).map(([, name]) => {
  const path = pathOf(name)
  const count = inside(name).length
  return {
    id: stepOf(name).id,
    parent_id: path.at(-1)?.id ?? null,
    path,
    name,
    children_count: count,
    inside_count: count,
    descendants_count: count,
    contents_value: { parts: [], inside: [], total: [], own: [], with_self: [], unpriced: 0 },
    cover: null,
  }
})

let wrapper: ReturnType<typeof mount> | undefined
let router: Router
// The contents asked for, each parent's name, request by request.
const asked = () => [
  ...api.listChildren.mock.calls.map(([query]) =>
    (query.parent_id as string[]).map((id) => nameOfId.get(id)),
  ),
  ...api.listThings.mock.calls
    .filter(([query]) => query.parent_id)
    .map(([query]) => [nameOfId.get(query.parent_id)]),
]

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockReset()
  api.listThings.mockImplementation(
    async (query: { q?: string; cursor?: string; parent_id?: string; limit?: number }) => {
      if (query.parent_id) return contentsOf(query.parent_id, query.limit, query.cursor)
      // A search for the servers finds the two; with none the page lists
      // every Thing by name, 50 at a time: the first page's first two here,
      // the next page not come yet.
      if (query.q?.includes('srv')) {
        return {
          items: [thing('srv1'), thing('srv2')],
          next_cursor: null,
          has_more: false,
          total: 2,
        }
      }
      if (query.cursor) return new Promise(() => {})
      return { items: [thing('cpu1'), thing('lamp')], next_cursor: 'c2', has_more: true, total: 9 }
    },
  )
  api.listChildren.mockReset()
  api.listChildren.mockImplementation(
    async ({ parent_id, limit }: { parent_id: string[]; limit: number }) => ({
      parents: parent_id.map((id) => ({ parent_id: id, ...contentsOf(id, limit) })),
    }),
  )
  boxes = 0
  api.placeTree.mockResolvedValue({ items: PLACES })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function settle() {
  for (let round = 0; round < 3; round++) {
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 100))
  }
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function open(path: string) {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

const items = () => [...document.querySelectorAll<HTMLElement>('[role="tree"] [role="treeitem"]')]
const item = (name: string) =>
  items().find((one) => one.querySelector('.t-tree__label')?.textContent?.trim() === name)
// Each row: its level, its name as a folded row says it whole (or what a
// row for more says), and "+" open, "-" closed, nothing for a row that holds nothing.
const shape = () =>
  items().map((one) => {
    const name =
      one.querySelector('.t-tree__name')?.getAttribute('title') ??
      one.querySelector('.t-tree__more')?.textContent?.trim()
    const open = { true: ' +', false: ' -' }[one.getAttribute('aria-expanded') ?? ''] ?? ''
    return `${one.getAttribute('aria-level')} ${name}${open}`
  })
const button = () => document.querySelector<HTMLButtonElement>('.t-open-all')!
const label = () => button().getAttribute('aria-label') ?? button().textContent?.trim()
const toggle = (name: string) =>
  item(name)!.querySelector<HTMLButtonElement>('.t-tree__chevron')!.click()
// Close all on the tree as it first shows, every level open.
async function closeAll() {
  expect(label()).toBe('Close all')
  button().click()
  await settle()
}
const ALL_OPEN = [
  '1 Home +',
  '2 Rack +',
  '3 srv1 +',
  '4 mb1 +',
  '5 cpu1',
  '5 ram1',
  '3 srv2 +',
  '4 mb2 +',
  '5 ram2',
  '2 Shelf +',
  '3 cable',
  '3 lamp',
]

describe('the Tree view with no search', () => {
  it('opens every level at first, each node showing all it holds, with no "+N not matching" rows', async () => {
    await page.viewport(1280, 800)
    await open('/things')
    expect(shape()).toEqual(ALL_OPEN)
    expect(document.querySelector('.t-tree__row--more')).toBeNull()
    expect(label()).toBe('Close all')
    // A level at a time, each level's contents together, each Thing's once.
    const each = asked().flat()
    expect(new Set(each).size).toBe(each.length)
    expect(asked().length).toBeLessThanOrEqual(3)
  })

  it('a node opened by hand shows all it holds', async () => {
    await page.viewport(1280, 800)
    await open('/things')
    await closeAll()
    expect(shape()).toEqual(['1 Home -'])
    for (const name of ['Home', 'Rack', 'srv2']) {
      toggle(name)
      await settle()
    }
    expect(shape().slice(2, 5)).toEqual(['3 srv1 -', '3 srv2 +', '4 mb2 -'])
    expect(document.querySelector('.t-tree__row--more')).toBeNull()
  })

  it('Close all closes every level; Open all opens them again down to what holds nothing', async () => {
    await page.viewport(1280, 800)
    await open('/things')
    expect(shape()).toEqual(ALL_OPEN)

    button().click()
    await settle()
    expect(shape()).toEqual(['1 Home -'])
    expect(label()).toBe('Open all')

    // Open all again: what was loaded opens with no request.
    const before = asked().length
    button().click()
    await settle()
    expect(shape()).toHaveLength(12)
    expect(asked()).toHaveLength(before)
  })

  it('loads what a node holds past a page as its end nears the screen', async () => {
    await page.viewport(1280, 800)
    boxes = 448
    await open('/things')
    // The Shelf's rows: the boxes, the cable and the lamp.
    const shelf = () => shape().filter((row) => /^3 (box \d+|cable|lamp)$/.test(row))
    const next = () => document.querySelector<HTMLElement>('.t-tree__row--next')
    // The first page of the Shelf, and its end far below the screen.
    // (The lamp, a match, shown after them until its page comes.)
    expect(shelf()).toHaveLength(201)
    expect(next()?.textContent?.trim()).toBe('Show 249 more')
    const paged = () =>
      api.listThings.mock.calls.filter(([query]) => query.parent_id && query.cursor)
    expect(paged()).toHaveLength(0)
    next()!.scrollIntoView({ block: 'end' })
    await settle()
    expect(paged().length).toBeGreaterThanOrEqual(1)
    next()?.scrollIntoView({ block: 'end' })
    await settle()
    expect(shelf()).toHaveLength(450)
    expect(next()).toBeNull()
    expect(document.querySelector('.t-tree__row--more')).toBeNull()
  })

  it('asks no more for a next page that failed while its row is in view, until Try again', async () => {
    await page.viewport(1280, 800)
    boxes = 448
    const listed = api.listThings.getMockImplementation()!
    api.listThings.mockImplementation(async (query: { parent_id?: string; cursor?: string }) => {
      if (query.parent_id && query.cursor) throw new Error('offline')
      return listed(query)
    })
    await open('/things')
    const next = () => document.querySelector<HTMLElement>('.t-tree__row--next')
    const paged = () =>
      api.listThings.mock.calls.filter(([query]) => query.parent_id && query.cursor)
    next()!.scrollIntoView({ block: 'end' })
    await settle()
    await settle()
    expect(next()?.textContent?.trim()).toBe('Could not be loaded · Try again')
    expect(paged()).toHaveLength(1)
    api.listThings.mockImplementation(listed)
    next()!.click()
    await settle()
    expect(paged()).toHaveLength(2)
    expect(next()?.textContent?.trim()).not.toBe('Could not be loaded · Try again')
  })

  it('says Open all again once a node is closed by hand', async () => {
    await page.viewport(1280, 800)
    await open('/things')
    expect(label()).toBe('Close all')
    item('mb2')!.querySelector<HTMLButtonElement>('.t-tree__chevron')!.click()
    await settle()
    expect(item('mb2')?.getAttribute('aria-expanded')).toBe('false')
    expect(label()).toBe('Open all')
    button().click()
    await settle()
    expect(item('mb2')?.getAttribute('aria-expanded')).toBe('true')
    expect(label()).toBe('Close all')
  })
})

describe('the Tree view with a search', () => {
  it('after Close all, keeps to the matches until opened: their contents load when asked', async () => {
    await page.viewport(1280, 800)
    await open('/things?q=srv')
    await closeAll()
    const before = asked().length
    expect(shape()).toEqual(['1 Home › Rack -'])
    toggle('Rack')
    await settle()
    expect(shape()).toEqual(['1 Home › Rack +', '2 srv1 -', '2 srv2 -'])
    expect(asked()).toHaveLength(before)
  })

  it('narrows again what the tree showed whole before it', async () => {
    await page.viewport(1280, 800)
    await open('/things')
    expect(shape()).toEqual(ALL_OPEN)
    await router.push('/things?q=srv')
    await settle()
    // The Shelf leads to no server: gone, and every level under the servers open.
    expect(shape()).toEqual([
      '1 Home › Rack +',
      '2 srv1 +',
      '3 mb1 +',
      '4 cpu1',
      '4 ram1',
      '2 srv2 +',
      '3 mb2 +',
      '4 ram2',
    ])
    expect(label()).toBe('Close all')
  })

  it('opens every level under each match at first; Close all closes the places too', async () => {
    await page.viewport(1280, 800)
    await open('/things?q=srv')
    expect(shape()).toEqual([
      '1 Home › Rack +',
      '2 srv1 +',
      '3 mb1 +',
      '4 cpu1',
      '4 ram1',
      '2 srv2 +',
      '3 mb2 +',
      '4 ram2',
    ])
    expect(label()).toBe('Close all')
    // The two servers in one request, then the two motherboards in one.
    expect(asked().map((one) => new Set(one))).toEqual([
      new Set(['srv1', 'srv2']),
      new Set(['mb1', 'mb2']),
    ])
    button().click()
    await settle()
    expect(shape()).toEqual(['1 Home › Rack -'])
    expect(label()).toBe('Open all')
  })

  it('`*` opens a row and its siblings, their contents in one request', async () => {
    await page.viewport(1280, 800)
    await open('/things?q=srv')
    await closeAll()
    toggle('Rack')
    await settle()
    const before = asked()
    item('srv1')!.focus()
    await userEvent.keyboard('*')
    await settle()
    expect(shape()).toEqual(['1 Home › Rack +', '2 srv1 +', '3 mb1 -', '2 srv2 +', '3 mb2 -'])
    // Their contents came in one request, as the tree first showed them
    // open: none is asked for again.
    expect(before[0]).toEqual(expect.arrayContaining(['srv1', 'srv2']))
    expect(asked()).toEqual(before)
  })
})
