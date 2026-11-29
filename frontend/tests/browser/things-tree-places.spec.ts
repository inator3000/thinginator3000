// The Things page's tree of the places alone, in Chromium: a search for a
// top-level `is:place` (over the default search's `-is:place` too) shows
// every place, the empty ones too, as nested as they are, each with how many
// Things it holds, and the count says places; `-is:place`, an `is:place`
// under OR or in a group, is the tree of the matches in their places. The
// old /places, the dashboard's Places card and an old `?places=all`
// bookmark open it on every place, the wanted and gone ones too, searched by
// alone.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter, type RouteRecordRaw, type Router } from 'vue-router'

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
import DashboardFormatCard from '../../src/components/dashboard/DashboardFormatCard.vue'
import { router as appRouter } from '../../src/router'
import ThingsView from '../../src/views/things/ThingsView.vue'

interface Step {
  id: string
  name: string
  is_place: boolean
}
const uuid = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
// Home › Office › Rack holds hulk, nas and 3 more; Home › Closet holds
// pve-2; Home › Cabinet (a Thing, not a place) holds the Drawer, a place
// with two Things in it; Garage is empty; old-optiplex is in no place.
// Each: its number, name, parent's name, whether it is a place, how many it holds.
const SHAPE: [number, string, string | null, boolean, number][] = [
  [1, 'Home', null, true, 3],
  [2, 'Office', 'Home', true, 1],
  [3, 'Rack', 'Office', true, 5],
  [4, 'Closet', 'Home', true, 1],
  [5, 'Cabinet', 'Home', false, 1],
  [6, 'Drawer', 'Cabinet', true, 2],
  [7, 'Garage', null, true, 0],
  [10, 'hulk', 'Rack', false, 3],
  [11, 'nas', 'Rack', false, 0],
  [12, 'pve-2', 'Closet', false, 0],
  [13, 'old-optiplex', null, false, 0],
]
const byName = new Map(
  SHAPE.map(([n, name, parent, isPlace, count]) => [name, { n, parent, isPlace, count }]),
)
const stepOf = (name: string): Step => {
  const one = byName.get(name)!
  return { id: uuid(one.n), name, is_place: one.isPlace }
}
const pathOf = (name: string): Step[] => {
  const parent = byName.get(name)?.parent
  return parent ? [...pathOf(parent), stepOf(parent)] : []
}
function thing(name: string) {
  const path = pathOf(name)
  const count = byName.get(name)!.count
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
const PLACE_NAMES = SHAPE.filter(([, , , isPlace]) => isPlace).map(([, name]) => name)
const PLACES = PLACE_NAMES.map((name) => {
  const path = pathOf(name)
  const count = byName.get(name)!.count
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
const MATCHES = ['hulk', 'nas', 'pve-2', 'old-optiplex']

let wrapper: ReturnType<typeof mount> | undefined
let router: Router
// The page's list as asked for: each request's query.
const listed = () =>
  api.listThings.mock.calls.map(([query]) => query).filter((query) => !query.parent_id)

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockReset()
  // As the server reads them: a top-level `is:place` finds the places, a
  // word narrowing them by name; one under OR or in a group finds the places
  // and the Things; else (`-is:place` too) the Things that are not places.
  api.listThings.mockImplementation(async (query: { q?: string; parent_id?: string }) => {
    if (query.parent_id) return { items: [], total: 0, next_cursor: null, has_more: false }
    const q = query.q ?? ''
    const terms = q.split(' ').filter(Boolean)
    const named = terms.some((one) => /^\(?is:place\)?$/.test(one))
    const mixed = named && (terms.includes('OR') || q.includes('('))
    const words = terms.filter((one) => !one.includes(':') && one !== 'OR')
    const names = mixed ? [...PLACE_NAMES, ...MATCHES] : named ? PLACE_NAMES : MATCHES
    const items = names
      .filter((name) => words.every((word) => name.toLowerCase().includes(word)))
      .map(thing)
    return { items, next_cursor: null, has_more: false, total: items.length }
  })
  api.listChildren.mockReset()
  api.listChildren.mockImplementation(async ({ parent_id }: { parent_id: string[] }) => ({
    parents: parent_id.map((id) => ({
      parent_id: id,
      items: [],
      total: 0,
      next_cursor: null,
      has_more: false,
    })),
  }))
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

// The app's own /places, as its router has it.
const placesRoute = appRouter.options.routes.find((one) => one.path === '/places') as RouteRecordRaw

function makeRouter() {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
      placesRoute,
    ],
  })
  return router
}

async function open(path = '/things?q=is:place') {
  makeRouter()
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
// row for more says), "+" open, "-" closed, and what its count says.
const shape = () =>
  items().map((one) => {
    const name =
      one.querySelector('.t-tree__name')?.getAttribute('title') ??
      one.querySelector('.t-tree__more')?.textContent?.trim()
    const open = { true: ' +', false: ' -' }[one.getAttribute('aria-expanded') ?? ''] ?? ''
    const count = one.querySelector('.t-tree__count')?.textContent?.trim()
    return `${one.getAttribute('aria-level')} ${name}${open}${count ? ` (${count})` : ''}`
  })
const count = () => document.querySelector('.t-results__count')?.textContent?.trim()
const sweep = () => document.querySelector<HTMLButtonElement>('.t-open-all')!
const EVERY_PLACE = [
  '1 Home + (3 inside)',
  '2 Office + (1 inside)',
  '3 Rack (5 inside)',
  '2 Closet (1 inside)',
  '2 Drawer (2 inside)',
  '1 Garage (empty)',
]
// Under the workspace's own default search, which hides the places.
function overDefault(search = 'status:owned -is:place') {
  const settings = api.settings.getMockImplementation()!
  api.settings.mockImplementation(async () => ({
    ...(await settings()),
    default_search: search,
  }))
  onTestFinished(() => {
    api.settings.mockImplementation(settings)
  })
}

describe('is:place', () => {
  it('shows every place and nothing else, each with how many Things it holds', async () => {
    await page.viewport(1280, 800)
    await open('/things?q=is:place')
    expect(shape()).toEqual(EVERY_PLACE)
    expect(count()).toMatch(/^6 places\b/)
    // A drawer in a cabinet (a Thing, not a place) hangs in the cabinet's place.
    expect(item('Cabinet')).toBeUndefined()
    // No Thing inside a place is asked for, nor drawn.
    expect(api.listChildren).not.toHaveBeenCalled()
    expect(api.listThings.mock.calls.some(([query]) => query.parent_id)).toBe(false)
    expect(document.querySelector('.t-tree__row--more, .t-tree__row--deeper')).toBeNull()
    // Close all and Open all fold and unfold the places.
    expect(sweep().textContent?.trim()).toBe('Close all')
    sweep().click()
    await settle()
    expect(shape()).toEqual(['1 Home - (3 inside)', '1 Garage (empty)'])
    sweep().click()
    await settle()
    expect(shape()).toEqual(EVERY_PLACE)
    expect(api.listChildren).not.toHaveBeenCalled()
  })

  it('typed over the default search takes the place of its -is:place', async () => {
    await page.viewport(1280, 800)
    overDefault()
    await open('/things?q=is:place&default=1')
    expect(listed().at(-1)?.q).toBe('status:owned is:place')
    expect(shape()).toEqual(EVERY_PLACE)
    expect(count()).toMatch(/^6 places\b/)
  })

  it('with a word, narrows to the places it finds, with the places they are in', async () => {
    await page.viewport(1280, 800)
    await open(`/things?q=${encodeURIComponent('rack is:place')}`)
    expect(shape()).toEqual(['1 Home + (3 inside)', '2 Office + (1 inside)', '3 Rack (5 inside)'])
    expect(count()).toMatch(/^1 place\b/)
  })

  it("opens a place's own page, where its Things are, on a click", async () => {
    await page.viewport(1280, 800)
    await open()
    item('Rack')!.click()
    await settle()
    expect(router.currentRoute.value.path).toBe(`/things/${uuid(3)}`)
  })

  for (const typed of ['-is:place', 'is:place OR tag:x', '(is:place tag:x)']) {
    it(`${typed} is the tree of the matches in their places`, async () => {
      await page.viewport(1280, 800)
      await open(`/things?q=${encodeURIComponent(typed)}`)
      // The Things are rows, in their places, and the count says Things.
      expect(item('hulk')).toBeTruthy()
      expect(count()).not.toMatch(/place/)
      if (typed !== '-is:place') {
        // The drawer's cabinet is on the way to it, a row of its own.
        expect(item('Cabinet')).toBeTruthy()
      }
    })
  }
})

describe('the links to the places', () => {
  // A place given away, one still wanted and one the workspace's default
  // search below leaves out by its tag, each at the top level: found as the
  // server reads it, unless the search says `status:owned` (the first two)
  // or `-tag:retired` (the last).
  const OTHERS = [
    { ...thing('Garage'), id: uuid(8), name: 'Old shelf', status: 'gone' },
    { ...thing('Garage'), id: uuid(9), name: 'New rack', status: 'wanted' },
    { ...thing('Garage'), id: uuid(14), name: 'Retired bin' },
  ]
  const EVERY_STATUS = [
    ...EVERY_PLACE,
    '1 Old shelf (empty)',
    '1 New rack (empty)',
    '1 Retired bin (empty)',
  ]
  // A default search that leaves places out by a term of its own too.
  const RETIRING = 'status:owned -is:place -tag:retired'
  beforeEach(() => {
    const listing = api.listThings.getMockImplementation()!
    api.listThings.mockImplementation(async (query: { q?: string; parent_id?: string }) => {
      const found = await listing(query)
      const terms = (query.q ?? '').split(' ')
      if (query.parent_id || !terms.includes('is:place')) return found
      const words = terms.filter((one) => !one.includes(':'))
      const others = OTHERS.filter(
        (one) =>
          (one.status === 'owned' || !terms.includes('status:owned')) &&
          (one.name !== 'Retired bin' || !terms.includes('-tag:retired')) &&
          words.every((word) => one.name.toLowerCase().includes(word)),
      )
      const items = [...found.items, ...others]
      return { ...found, items, total: items.length }
    })
  })

  it('/places opens the tree of every place, searched by alone: wanted, gone and left out by the default search too', async () => {
    await page.viewport(1280, 800)
    overDefault(RETIRING)
    await open('/places')
    expect(router.currentRoute.value.path).toBe('/things')
    expect(router.currentRoute.value.query).toEqual({ q: 'is:place layout:tree' })
    expect(listed().at(-1)?.q).toBe('is:place layout:tree')
    expect(shape()).toEqual(EVERY_STATUS)
    expect(count()).toMatch(/^9 places\b/)
    expect(item('Old shelf')?.querySelector('.t-tree__gone')).toBeTruthy()
    // Nothing of the default search is under it, and the count does not say it is.
    expect(document.querySelector('.t-default-search')).toBeNull()
  })

  it("the dashboard's Places card opens the tree of every place, as /places does", async () => {
    await page.viewport(1280, 800)
    overDefault(RETIRING)
    makeRouter()
    await router.push('/things/x')
    const card = mount(DashboardFormatCard, {
      attachTo: document.body,
      props: {
        title: 'Places',
        query: '',
        format: 'places',
        result: { things: 1, rows: [] },
        clickThrough: true,
      },
      global: { plugins: [createPinia(), router] },
    })
    await settle()
    const href = card.find<HTMLAnchorElement>('a[aria-label="Open Places"]').attributes('href')
    card.unmount()
    await open(href)
    expect(listed().at(-1)?.q).toBe('is:place layout:tree')
    expect(shape()).toEqual(EVERY_STATUS)
    expect(document.querySelector('.t-default-search')).toBeNull()
  })

  it('an old ?places=all bookmark opens it, is:place in the search and places out of the address', async () => {
    await page.viewport(1280, 800)
    overDefault(RETIRING)
    // As the old /places sent it, with nothing to find of its own: every
    // place, searched by alone as /places opens it now.
    await open('/things?q=layout:tree&default=1&places=all')
    expect(router.currentRoute.value.query).toEqual({ q: 'layout:tree is:place' })
    expect(listed().at(-1)?.q).toBe('layout:tree is:place')
    expect(shape()).toEqual(EVERY_STATUS)
    expect(
      document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')?.value,
    ).toBe('layout:tree is:place')

    // An order is nothing to find: every place, in it.
    wrapper?.unmount()
    document.body.innerHTML = ''
    await open('/things?q=layout:tree+sort:name:desc&default=1&places=all')
    expect(router.currentRoute.value.query).toEqual({ q: 'layout:tree sort:name:desc is:place' })

    // One with a search of its own: the places that search finds, over the
    // default search still, as Places only had it.
    wrapper?.unmount()
    document.body.innerHTML = ''
    await open('/things?q=layout:tree+rack&default=1&places=all')
    expect(router.currentRoute.value.query).toEqual({
      q: 'layout:tree rack is:place',
      default: '1',
    })
    expect(listed().at(-1)?.q).toBe('status:owned -tag:retired layout:tree rack is:place')
    expect(item('Rack')).toBeTruthy()
    expect(item('New rack')).toBeUndefined()

    // One searching within a place: the same, the places in it.
    wrapper?.unmount()
    document.body.innerHTML = ''
    await open(`/things?q=layout:tree&default=1&places=all&place=${uuid(1)}`)
    expect(router.currentRoute.value.query.q).toBe('layout:tree is:place')
    expect(router.currentRoute.value.query.default).toBe('1')

    // One that says is:place already keeps it once.
    wrapper?.unmount()
    document.body.innerHTML = ''
    await open('/things?q=is:place&places=all')
    expect(router.currentRoute.value.query.q).toBe('is:place')
    expect(router.currentRoute.value.query.places).toBeUndefined()
  })
})
