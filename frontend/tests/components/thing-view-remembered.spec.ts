// The Rows / Cards view of a Thing's page (its Inside and slots) is the
// user's, for every Thing: it stays as it was left on the next Thing, after
// the Things page, after Back and after a reload. The Things page keeps a
// view of its own (it has a table and a tree a Thing's page has not), and
// neither page's choice changes the other's. A `?view=` in an address — a
// shared link, or Back to a page that had one — is shown, never remembered.
import { ConfirmHost, Toaster } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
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
  getThing: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  thingLists: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingView from '../../src/views/things/ThingView.vue'
import ThingsView from '../../src/views/things/ThingsView.vue'
import { thing } from './thing-page-support'
import { inWorkspaceAs } from './workspace-role'

inWorkspaceAs('owner')

const SHELF = '019f0000-0000-7000-8000-0000000000e1'
const BOX = '019f0000-0000-7000-8000-0000000000e2'
const holding = (id: string, name: string) =>
  thing({ id, name, is_place: true, children_count: 2, descendants_count: 2 })
const things: Record<string, ReturnType<typeof thing>> = {
  [SHELF]: holding(SHELF, 'Shelf'),
  [BOX]: holding(BOX, 'Box'),
}
const child = (n: number, name: string) =>
  thing({ id: `019f0000-0000-7000-8000-00000000000${n}`, parent_id: SHELF, name })
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  api.listThings.mockResolvedValue({
    items: [child(1, 'Drill'), child(2, 'Saw')],
    next_cursor: null,
    has_more: false,
    total: 2,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.getThing.mockImplementation(async (id: string) => structuredClone(things[id]))
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  api.thingLists.mockResolvedValue({ items: [] })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}

/** The app opened at `path`; another call is a reload: a new page over the same browser storage. */
async function open(path: string) {
  wrapper?.unmount()
  document.body.innerHTML = ''
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { render: () => h('p') } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => [h(Toaster), h(ConfirmHost), h('main', [h(RouterView)])] },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await settle()
}
async function go(path: string) {
  await router.push(path)
  await settle()
}
async function back() {
  router.back()
  await settle()
}

/** The Rows / Cards / Table segment named `name`, as the page offers it. */
function segment(name: string): HTMLElement {
  const found = [...document.querySelectorAll<HTMLElement>('[role="radio"]')].find(
    (node) =>
      node.getAttribute('aria-label') === name ||
      node.getAttribute('title') === name ||
      node.textContent?.trim() === name,
  )
  if (!found) throw new Error(`no ${name} segment`)
  return found
}
async function pick(name: string) {
  segment(name).click()
  await settle()
}
const checked = () =>
  [...document.querySelectorAll<HTMLElement>('[role="radio"][aria-checked="true"]')].map(
    (node) => node.getAttribute('aria-label') ?? node.textContent?.trim(),
  )

/** What a Thing's Inside shows its Things as. */
function insideShows(): 'cards' | 'rows' {
  const inside = [...document.querySelectorAll<HTMLElement>('.ik-card')].find(
    (card) => card.querySelector('.ik-card__title')?.textContent?.trim() === 'Inside',
  )
  if (!inside?.textContent?.includes('Drill')) throw new Error('no Inside listing its Things')
  return inside.querySelector('.t-tiles') ? 'cards' : 'rows'
}
const thingsPageTable = () => !!document.querySelector('.ik-data-table')

describe("a Thing page's view", () => {
  it('stays as it was left: on the next Thing, after the Things page and Back, and after a reload', async () => {
    // The Things page in its table; a Thing's page has none, and shows rows.
    await open('/things')
    await pick('Table')
    expect(thingsPageTable()).toBe(true)
    await go(`/things/${SHELF}`)
    expect(insideShows()).toBe('rows')

    await pick('Cards')
    expect(insideShows()).toBe('cards')

    // Back to the table, then the same Thing again.
    await back()
    expect(router.currentRoute.value.path).toBe('/things')
    expect(thingsPageTable()).toBe(true)
    await go(`/things/${SHELF}`)
    expect(insideShows()).toBe('cards')

    // Another Thing: the same view, it is not this Thing's alone.
    await go(`/things/${BOX}`)
    expect(insideShows()).toBe('cards')

    // A reload of a bare address.
    await open(`/things/${SHELF}`)
    expect(insideShows()).toBe('cards')
  })

  it("does not change the Things page's view, nor take it", async () => {
    await open('/things')
    await pick('Table')
    await go(`/things/${SHELF}`)
    await pick('Cards')
    // The menu's Things: a bare address, the page's own view.
    await go('/things')
    expect(thingsPageTable()).toBe(true)
    // Cards on the Things page leave a Thing's page as it was left (rows here).
    await pick('Cards')
    await go(`/things/${BOX}`)
    await pick('Rows')
    await go('/things')
    expect(checked()).toContain('Cards')
    await go(`/things/${SHELF}`)
    expect(insideShows()).toBe('rows')
  })

  it('shows the view a shared link asks for without remembering it', async () => {
    await open(`/things/${SHELF}`)
    await pick('Cards')

    await open(`/things/${BOX}?view=rows`)
    expect(insideShows()).toBe('rows')
    await go(`/things/${SHELF}`)
    expect(insideShows()).toBe('cards')

    // The same on the Things page: a link with the table shows it, the page's own view stays.
    await open('/things?view=table')
    expect(thingsPageTable()).toBe(true)
    await go('/things/' + SHELF)
    expect(insideShows()).toBe('cards')
    await open('/things')
    expect(thingsPageTable()).toBe(false)
  })

  it('remembers a view picked over a shared link', async () => {
    await open(`/things/${SHELF}?view=cards`)
    expect(insideShows()).toBe('cards')
    await pick('Rows')
    expect(insideShows()).toBe('rows')
    expect(router.currentRoute.value.query.view).toBeUndefined()
    await open(`/things/${BOX}`)
    expect(insideShows()).toBe('rows')
    await pick('Cards')
    expect(router.currentRoute.value.query.view).toBe('cards')
    await open(`/things/${SHELF}`)
    expect(insideShows()).toBe('cards')
  })
})
