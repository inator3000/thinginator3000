// The Things page's tree with Places only, in Chromium: the places alone,
// every one with no search (the empty ones too), each saying how many
// Things it holds, as nested as they are; a search narrows them to those it
// finds with the places they are in; off, the matches in their places as
// before. In the address (`places=all`): the old /places and the
// dashboard's Places card open it.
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

import { ApiError } from '@inator/ui-kit/api'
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
  // As the server reads `is:place`: the places, a word narrowing them by
  // name; else the Things that are not places.
  api.listThings.mockImplementation(async (query: { q?: string; parent_id?: string }) => {
    if (query.parent_id) return { items: [], total: 0, next_cursor: null, has_more: false }
    const terms = (query.q ?? '').split(' ').filter(Boolean)
    const places = terms.includes('is:place') && !terms.includes('-is:place')
    const words = terms.filter((one) => !one.includes(':'))
    const items = (places ? PLACE_NAMES : MATCHES)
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

async function open(path = '/things?q=layout:tree&default=1&places=all') {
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
// The head's toggle for the tree's map (it is pressed or not).
const button = () =>
  document.querySelector<HTMLButtonElement>('.t-results__head button[aria-pressed]')!
const EVERY_PLACE = [
  '1 Home + (3 inside)',
  '2 Office + (1 inside)',
  '3 Rack (5 inside)',
  '2 Closet (1 inside)',
  '2 Drawer (2 inside)',
  '1 Garage (empty)',
]

describe('Places only', () => {
  it('shows every place and nothing else, each with how many Things it holds', async () => {
    await page.viewport(1280, 800)
    await open()
    expect(shape()).toEqual(EVERY_PLACE)
    // The count says what the list is: places (Rei, #474 r1).
    expect(document.querySelector('.t-results__count')?.textContent?.trim()).toMatch(/^6 places\b/)
    // The places alone are asked for, not the Things inside them.
    expect(listed().at(-1)?.q).toMatch(/(^| )is:place( |$)/)
    expect(listed().at(-1)?.q).not.toContain('-is:place')
    expect(api.listChildren).not.toHaveBeenCalled()
    expect(api.listThings.mock.calls.some(([query]) => query.parent_id)).toBe(false)
    expect(document.querySelector('.t-tree__row--more, .t-tree__row--deeper')).toBeNull()
    // Close all and Open all fold and unfold the places.
    const sweep = document.querySelector<HTMLButtonElement>('.t-open-all')!
    expect(sweep.textContent?.trim()).toBe('Close all')
    sweep.click()
    await settle()
    expect(shape()).toEqual(['1 Home - (3 inside)', '1 Garage (empty)'])
    sweep.click()
    await settle()
    expect(shape()).toEqual(EVERY_PLACE)
    expect(api.listChildren).not.toHaveBeenCalled()
  })

  it('is drawn as the remembered Close all left the tree', async () => {
    await page.viewport(1280, 800)
    localStorage.setItem('thinginator.tree.sweep', 'closed')
    await open()
    expect(shape()).toEqual(['1 Home - (3 inside)', '1 Garage (empty)'])
  })

  it("opens a place's own page, where its Things are, on a click", async () => {
    await page.viewport(1280, 800)
    await open()
    item('Rack')!.click()
    await settle()
    expect(router.currentRoute.value.path).toBe(`/things/${uuid(3)}`)
  })

  it('narrows to the places a search finds, with the places they are in', async () => {
    await page.viewport(1280, 800)
    await open('/things?q=rack&default=1&places=all')
    expect(shape()).toEqual(['1 Home + (3 inside)', '2 Office + (1 inside)', '3 Rack (5 inside)'])
    expect(listed().at(-1)?.q).toMatch(/(^| )is:place( |$)/)
    expect(listed().at(-1)?.q).toContain('rack')
    // What is typed stays as typed: neither the box nor the filters say is:place.
    expect(
      document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')?.value,
    ).toBe('rack')
  })

  // Rei, #474 r1: the place terms were taken out of the whole query, the
  // typed part too, and its spaces closed up. The server's span on the typed
  // text then marked other letters, and a quoted value went other than typed.
  it('sends what is typed as typed, and marks in the box what the server could not read', async () => {
    await page.viewport(1280, 800)
    const answer = api.listThings.getMockImplementation()!
    api.listThings.mockImplementation(async (query: { q?: string; parent_id?: string }) => {
      const at = query.parent_id ? -1 : (query.q ?? '').indexOf('>zz')
      if (at < 0) return answer(query)
      throw new ApiError(
        new Response(null, { status: 422 }),
        'invalid',
        {
          detail: {
            code: 'thing.query_invalid',
            message: 'Not a price: "zz"',
            // Of what was sent, as the server reads it.
            params: { start: at + 1, end: at + 3 },
          },
        },
        'GET',
      )
    })
    // Under the workspace's own default search, which hides the places.
    const settings = api.settings.getMockImplementation()!
    api.settings.mockImplementation(async () => ({
      ...(await settings()),
      default_search: 'status:owned -is:place',
    }))
    onTestFinished(() => {
      api.settings.mockImplementation(settings)
    })
    const typed = 'price:>zz is:place'
    await open(`/things?q=${encodeURIComponent(typed)}&default=1&places=all`)
    expect(listed().at(-1)?.q).toBe(`is:place status:owned ${typed}`)
    expect(document.querySelector('.t-query__problem')?.textContent?.trim()).toBe(
      'Not a price: "zz"',
    )
    const marked = [...document.querySelectorAll('.t-q-wrong')].map((one) => one.textContent)
    expect(marked.join('')).toBe('zz')

    // A quoted value goes as it was typed, its two spaces too; of the default
    // search, its -is:place goes and the rest stays, before it.
    wrapper?.unmount()
    document.body.innerHTML = ''
    await open(`/things?q=${encodeURIComponent('name:"a  b"')}&default=1&places=all`)
    // (It finds nothing here, so the page then asks what the default search
    // hid: the list's own request is the one with is:place.)
    expect(listed().map((query) => query.q)).toContain('is:place status:owned name:"a  b"')
  })

  // Rei, #474 r2: the box's room was counted from what the page sends without
  // Places only, so a search typed to its end went over the server's limit
  // by the `is:place ` Places only puts first.
  it("leaves the box the room the server's limit leaves after what Places only sends first", async () => {
    await page.viewport(1280, 800)
    const field = () =>
      document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')!
    await open('/things?q=layout:tree&default=1')
    const off = field().maxLength
    button().click()
    await settle()
    expect(router.currentRoute.value.query.places).toBe('all')
    // With no default search here, `is:place` and its space come first.
    expect(field().maxLength).toBe(off - 'is:place '.length)
  })

  it('off, is the tree of the matches in their places; the button and the address go together', async () => {
    await page.viewport(1280, 800)
    await open('/things?q=layout:tree&default=1')
    expect(item('hulk')).toBeTruthy()
    expect(button().getAttribute('aria-pressed')).toBe('false')
    expect(button().textContent?.trim()).toBe('Places only')

    button().click()
    await settle()
    expect(router.currentRoute.value.query.places).toBe('all')
    expect(button().getAttribute('aria-pressed')).toBe('true')
    expect(shape()).toEqual(EVERY_PLACE)

    button().click()
    await settle()
    expect(router.currentRoute.value.query.places).toBeUndefined()
    expect(button().getAttribute('aria-pressed')).toBe('false')
    expect(item('hulk')).toBeTruthy()
    expect(item('Garage')).toBeUndefined()
    expect(listed().at(-1)?.q ?? '').not.toMatch(/(^| )is:place( |$)/)
  })

  it('on a phone is the icon alone, named Places only', async () => {
    await page.viewport(390, 844)
    await open()
    expect(button().getAttribute('aria-label')).toBe('Places only')
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
  })
})

describe('the links to the places', () => {
  it('/places opens Places only', async () => {
    await page.viewport(1280, 800)
    await open('/places')
    expect(router.currentRoute.value.path).toBe('/things')
    expect(shape()).toEqual(EVERY_PLACE)
    expect(button().getAttribute('aria-pressed')).toBe('true')
  })

  it("the dashboard's Places card opens Places only", async () => {
    await page.viewport(1280, 800)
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
    expect(shape()).toEqual(EVERY_PLACE)
    expect(button().getAttribute('aria-pressed')).toBe('true')
  })
})
