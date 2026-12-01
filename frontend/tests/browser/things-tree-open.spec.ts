// The Things page's Tree view as it first shows and as its sort changes, in
// Chromium: every level open at first, the button saying Close all with its
// arrow turned; a new search open again, Open all or Close all not
// remembered; a sort change (the same search in another order) keeps what is
// open and draws the rows in the new order, a node's contents in it too.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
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
// Home › Rack holds two servers, each with parts; Home › Shelf a lamp and a
// cable. Each Thing: its number, name, parent's name, whether it is a place, price.
const SHAPE: [number, string, string | null, boolean, number | null][] = [
  [1, 'Home', null, true, null],
  [2, 'Rack', 'Home', true, null],
  [3, 'Shelf', 'Home', true, null],
  [10, 'srv1', 'Rack', false, 900],
  [11, 'cpu', 'srv1', false, 300],
  [12, 'psu', 'srv1', false, 50],
  [13, 'ssd', 'srv1', false, 120],
  [20, 'srv2', 'Rack', false, 1500],
  [21, 'nic', 'srv2', false, 40],
  [22, 'ram', 'srv2', false, 80],
  [30, 'cable', 'Shelf', false, 5],
  [31, 'lamp', 'Shelf', false, 20],
]
const byName = new Map(
  SHAPE.map(([n, name, parent, isPlace, price]) => [name, { n, parent, isPlace, price }]),
)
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
  const price = byName.get(name)?.price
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
    price: price == null ? null : `${price}.00`,
    currency: price == null ? null : 'EUR',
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
type Item = ReturnType<typeof thing>
const nameOfId = new Map(SHAPE.map(([n, name]) => [uuid(n), name]))
// As the server orders by a query's `sort:` term: by price or by name, either way.
function sorted(list: Item[], q = '') {
  const [, key = 'name', way = 'asc'] = /sort:(\w+)(?::(asc|desc))?/.exec(q) ?? []
  const value = (one: Item) => (key === 'price' ? Number(one.price ?? -1) : one.name)
  const out = [...list].sort((a, b) => (value(a) < value(b) ? -1 : value(a) > value(b) ? 1 : 0))
  return way === 'desc' ? out.reverse() : out
}
const contentsOf = (id: string, q?: string) => {
  const items = sorted(
    SHAPE.filter(([, , parent]) => parent === nameOfId.get(id)).map(([, name]) => thing(name)),
    q,
  )
  return { items, total: items.length, next_cursor: null, has_more: false }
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
// The contents asked for, each request: its parents' names.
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
  api.listThings.mockImplementation(async (query: { q?: string; parent_id?: string }) => {
    if (query.parent_id) return contentsOf(query.parent_id, query.q)
    // The servers, in the order the query's sort says.
    const items = sorted([thing('srv1'), thing('srv2')], query.q)
    return { items, next_cursor: null, has_more: false, total: items.length }
  })
  api.listChildren.mockReset()
  api.listChildren.mockImplementation(
    async ({ parent_id, q }: { parent_id: string[]; q?: string }) => ({
      parents: parent_id.map((id) => ({ parent_id: id, ...contentsOf(id, q) })),
    }),
  )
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

async function open(path = '/things?q=srv') {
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
// Away from the page and back: the tree is made again.
async function again(path = '/things?q=srv') {
  wrapper?.unmount()
  document.body.innerHTML = ''
  await open(path)
}
// The same search in another order, as the Sort menu writes it.
async function sortBy(term: string) {
  await router.push(`/things?q=${encodeURIComponent(`srv ${term}`.trim())}`)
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
// The angle the button's arrow is drawn at, whatever turns it on the way
// up to the button: 0 down (it opens), 180 up (it closes).
const arrow = () => {
  let angle = 0
  for (let at: Element | null = button().querySelector('svg'); at && at !== button(); ) {
    const { transform } = getComputedStyle(at)
    if (transform !== 'none') {
      const [a = 1, b = 0] = transform.slice(7, -1).split(',').map(Number)
      angle += (Math.atan2(b, a) * 180) / Math.PI
    }
    at = at.parentElement
  }
  return Math.round(angle + 360) % 360
}

const ALL_OPEN = [
  '1 Home › Rack +',
  '2 srv1 +',
  '3 cpu',
  '3 psu',
  '3 ssd',
  '2 srv2 +',
  '3 nic',
  '3 ram',
]

describe('the Tree as it first shows', () => {
  it('has every level open and says Close all, the contents asked for together', async () => {
    await page.viewport(1280, 800)
    await open()
    expect(shape()).toEqual(ALL_OPEN)
    expect(label()).toBe('Close all')
    expect(asked()).toEqual([['srv1', 'srv2']])
  })

  it("turns the button's arrow up while it closes, down while it opens", async () => {
    await page.viewport(1280, 800)
    await open()
    expect(arrow()).toBe(180)
    button().click()
    await settle()
    expect(label()).toBe('Open all')
    expect(arrow()).toBe(0)
  })

  it('does not remember Close all: shown again, every level is open', async () => {
    await page.viewport(1280, 800)
    await open()
    button().click()
    await settle()
    expect(shape()).toEqual(['1 Home › Rack -'])
    expect(localStorage.getItem('thinginator.tree.sweep')).toBeNull()

    await again()
    expect(shape()).toEqual(ALL_OPEN)
    expect(label()).toBe('Close all')
  })

  // Misaka: `class:server` showed one closed "Kitchen › Rack" row, the
  // matches hidden, because a Close all pressed once was kept and closed
  // every search after it.
  it('shows the matches of a new search, the way open, after a Close all pressed before', async () => {
    await page.viewport(1280, 800)
    await open()
    button().click()
    await settle()
    toggle('Rack')
    await settle()
    expect(shape()).toEqual(['1 Home › Rack +', '2 srv1 -', '2 srv2 -'])
    await router.push('/things?q=class:server')
    await settle()
    expect(shape()).toEqual(ALL_OPEN)
    expect(label()).toBe('Close all')
  })

  it('a new search forgets the nodes closed by hand: every level open again', async () => {
    await page.viewport(1280, 800)
    await open()
    toggle('srv1')
    await settle()
    expect(item('srv1')?.getAttribute('aria-expanded')).toBe('false')
    await router.push('/things?q=srv%20class:any')
    await settle()
    expect(shape()).toEqual(ALL_OPEN)
  })

  it('forgets a Close all an earlier version kept: the tree opens all, and the key goes', async () => {
    await page.viewport(1280, 800)
    localStorage.setItem('thinginator.tree.sweep', 'closed')
    await open('/things?q=class:server')
    expect(shape()).toEqual(ALL_OPEN)
    expect(localStorage.getItem('thinginator.tree.sweep')).toBeNull()
  })
})

describe('the Tree as the sort changes', () => {
  it('keeps every level open and draws the rows in the new order, the contents too', async () => {
    await page.viewport(1280, 800)
    await open()
    await sortBy('sort:price:desc')
    expect(shape()).toEqual([
      '1 Home › Rack +',
      '2 srv2 +',
      '3 ram',
      '3 nic',
      '2 srv1 +',
      '3 cpu',
      '3 ssd',
      '3 psu',
    ])
    expect(label()).toBe('Close all')
    // What came is asked for again in the new order, together.
    expect(asked()).toEqual([
      ['srv1', 'srv2'],
      ['srv1', 'srv2'],
    ])
    expect(api.listChildren.mock.calls.at(-1)?.[0].q).toBe('sort:price:desc')

    // And back by name, A to Z: the tree's own order, nothing sent for it.
    await sortBy('')
    expect(shape()).toEqual(ALL_OPEN)
    expect(api.listChildren.mock.calls.at(-1)?.[0].q).toBeUndefined()
  })

  it('keeps Close all, and the nodes opened or closed by hand', async () => {
    await page.viewport(1280, 800)
    await open()
    button().click()
    await settle()
    toggle('Rack')
    await settle()
    expect(shape()).toEqual(['1 Home › Rack +', '2 srv1 -', '2 srv2 -'])
    toggle('srv1')
    await settle()

    await sortBy('sort:price:desc')
    expect(shape()).toEqual(['1 Home › Rack +', '2 srv2 -', '2 srv1 +', '3 cpu', '3 ssd', '3 psu'])
    expect(label()).toBe('Open all')

    // Open all, one closed by hand: the sort keeps both.
    button().click()
    await settle()
    toggle('srv2')
    await settle()
    await sortBy('sort:name:desc')
    expect(shape()).toEqual(['1 Home › Rack +', '2 srv2 -', '2 srv1 +', '3 ssd', '3 psu', '3 cpu'])
  })

  it("brings a node opened alone in the page's order too", async () => {
    await page.viewport(1280, 800)
    // A search for srv1 finds it alone: its contents come by themselves.
    const answer = api.listThings.getMockImplementation()!
    api.listThings.mockImplementation(async (query: { q?: string; parent_id?: string }) =>
      !query.parent_id && query.q?.includes('srv1')
        ? { items: [thing('srv1')], next_cursor: null, has_more: false, total: 1 }
        : answer(query),
    )
    await open(`/things?q=${encodeURIComponent('srv1 sort:price:desc')}`)
    expect(shape()).toEqual([
      '1 Home › Rack +',
      '2 srv1 +',
      '3 cpu',
      '3 ssd',
      '3 psu',
      '2 +1 not matching',
    ])
    expect(asked()).toEqual([['srv1']])
    expect(api.listThings.mock.calls.find(([query]) => query.parent_id)?.[0].q).toBe(
      'sort:price:desc',
    )
  })

  it('draws the contents in the new order when the answer in the old one comes last', async () => {
    await page.viewport(1280, 800)
    // The first answer, by name, is slow: it comes after the sort changed.
    let late: () => void = () => {}
    const answer = api.listChildren.getMockImplementation()!
    api.listChildren.mockImplementationOnce(
      (query) => new Promise((resolve) => (late = () => resolve(answer(query)))),
    )
    await open()
    await sortBy('sort:price:desc')
    late()
    await settle()
    expect(shape()).toEqual([
      '1 Home › Rack +',
      '2 srv2 +',
      '3 ram',
      '3 nic',
      '2 srv1 +',
      '3 cpu',
      '3 ssd',
      '3 psu',
    ])
  })

  // Rei, #473 r1: only the first page's late answer was dropped. A next page
  // asked in the old order and answered after the sort changed was merged
  // into the contents asked again, its rows and its cursor in the old order.
  it('drops a next page asked in the old order and answered after the sort changed', async () => {
    await page.viewport(1280, 800)
    // srv1 holds three, a page of one each: the first comes with the others,
    // the next ones as its row for more comes into view. A cursor carries the
    // order it was asked in, as the server binds it.
    const srv1 = stepOf('srv1').id
    const pageAt = (q: string | undefined, at: number) => {
      const all = sorted(inside('srv1').map(thing), q)
      const more = at + 1 < all.length
      return {
        items: all.slice(at, at + 1),
        total: all.length,
        has_more: more,
        next_cursor: more ? `${q ?? ''}|${at + 1}` : null,
      }
    }
    const batch = api.listChildren.getMockImplementation()!
    api.listChildren.mockImplementation(async (query) => {
      const out = await batch(query)
      return {
        parents: out.parents.map((one: { parent_id: string }) =>
          one.parent_id === srv1 ? { parent_id: srv1, ...pageAt(query.q, 0) } : one,
        ),
      }
    })
    // Each next page is held until let go, in the order asked.
    const held: (() => void)[] = []
    const single = api.listThings.getMockImplementation()!
    api.listThings.mockImplementation((query: { cursor?: string }) => {
      if (!query.cursor) return single(query)
      const [q, at] = query.cursor.split('|')
      return new Promise((resolve) => held.push(() => resolve(pageAt(q || undefined, Number(at)))))
    })
    const next = () => document.querySelector<HTMLElement>('.t-tree__row--next')
    await open()
    if (!held.length) {
      next()?.scrollIntoView({ block: 'end' })
      await settle()
    }
    // srv1's second page, asked by name, has no answer yet.
    expect(held).toHaveLength(1)
    await sortBy('sort:price:desc')
    // Every answer let go as it was asked, the row for more brought into view
    // until none is left.
    for (let round = 0; round < 12; round++) {
      const answer = held.shift()
      if (answer) answer()
      else if (next()) next()!.scrollIntoView({ block: 'end' })
      else break
      await settle()
    }
    expect(shape()).toEqual([
      '1 Home › Rack +',
      '2 srv2 +',
      '3 ram',
      '3 nic',
      '2 srv1 +',
      '3 cpu',
      '3 ssd',
      '3 psu',
    ])
  })

  it('keeps Close all on the places of is:place, Open all showing them in the new order', async () => {
    await page.viewport(1280, 800)
    // With is:place the list is the places, in the query's order.
    const answer = api.listThings.getMockImplementation()!
    api.listThings.mockImplementation(async (query: { q?: string; parent_id?: string }) =>
      query.q?.split(' ').includes('is:place')
        ? {
            items: sorted([thing('Home'), thing('Rack'), thing('Shelf')], query.q),
            next_cursor: null,
            has_more: false,
            total: 3,
          }
        : answer(query),
    )
    await open('/things?q=is:place')
    expect(shape()).toEqual(['1 Home +', '2 Rack', '2 Shelf'])
    button().click()
    await settle()
    await router.push(`/things?q=${encodeURIComponent('is:place sort:name:desc')}`)
    await settle()
    expect(shape()).toEqual(['1 Home -'])
    expect(label()).toBe('Open all')
    button().click()
    await settle()
    expect(shape()).toEqual(['1 Home +', '2 Shelf', '2 Rack'])
    expect(api.listChildren).not.toHaveBeenCalled()
  })
})
