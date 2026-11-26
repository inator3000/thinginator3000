// The Things page's view (Tree, Cards, Table) is the search's `layout:` term,
// as its sort is the `sort:` term: the view switcher writes the term into the
// box, a typed term switches the view, the workspace's default search may
// hold one, and an older address's `?view=` opens as the term. Where nothing
// names a layout, the view last picked here shows, remembered between visits.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(),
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

const thing = {
  id: '019f0000-0000-7000-8000-000000000001',
  parent_id: null,
  name: 'hulk',
  asset_id: null,
  asset_label: null,
  is_place: false,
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

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

function settings(defaultSearch: string) {
  api.settings.mockResolvedValue({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: defaultSearch,
  })
}

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  settings('status:owned')
  api.listThings.mockResolvedValue({ items: [thing], next_cursor: null, has_more: false, total: 1 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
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
    routes: [{ path: '/things', component: ThingsView }],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await settle()
}
const box = () => document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')
const typed = () => box()?.value ?? ''
async function type(text: string) {
  const input = box()
  input!.value = text
  input!.dispatchEvent(new Event('input'))
  await settle()
}
/** The view switcher's segments (Tree, Cards, Table): its radiogroup is named for them, apart
 * from the Filters panel's (Photo). */
const viewRadios = () =>
  [...document.querySelectorAll<HTMLElement>('[role="radiogroup"]')]
    .filter((group) => /cards/u.test(group.getAttribute('aria-label') ?? ''))
    .flatMap((group) => [...group.querySelectorAll<HTMLElement>('[role="radio"]')])
const viewShown = () =>
  viewRadios()
    .filter((node) => node.getAttribute('aria-checked') === 'true')
    .map((node) => node.getAttribute('aria-label') ?? node.textContent?.trim())
async function pick(name: string) {
  const segment = viewRadios().find(
    (node) => node.getAttribute('aria-label') === name || node.textContent?.trim() === name,
  )
  expect(segment, name).toBeDefined()
  segment?.click()
  await settle()
}
const lastQuery = () => api.listThings.mock.calls.at(-1)?.[0]
const table = () => document.querySelector('.ik-data-table')

it('the view switcher writes the layout: term into the search, and a typed term switches the view', async () => {
  await open('/things')
  expect(viewShown()).toEqual(['Tree'])

  await pick('Table')
  expect(typed()).toBe('layout:table')
  expect(table()).not.toBeNull()
  expect(router.currentRoute.value.query).toMatchObject({ q: 'layout:table', default: '1' })
  expect(router.currentRoute.value.query.view).toBeUndefined()

  // Beside what is typed, in place of the term it had.
  await type('hulk layout:table')
  await pick('Cards')
  expect(typed()).toBe('hulk layout:cards')
  expect(viewShown()).toEqual(['Cards'])

  await type('hulk layout:tree')
  expect(viewShown()).toEqual(['Tree'])
  await type('hulk layout:table')
  expect(viewShown()).toEqual(['Table'])
  expect(table()).not.toBeNull()
})

it('a view picked finds the same Things: nothing more is asked of the server', async () => {
  await open('/things?q=hulk')
  const asked = api.listThings.mock.calls.length
  await pick('Cards')
  await pick('Tree')
  expect(api.listThings.mock.calls.length).toBe(asked)
  // What it finds changed: asked again, with the term.
  await type('hulk lamp layout:tree')
  expect(api.listThings.mock.calls.length).toBe(asked + 1)
  expect(lastQuery()).toMatchObject({ q: 'hulk lamp layout:tree' })
})

it('the default search may hold a layout; a typed one takes its place, and picking its view takes the typed one out', async () => {
  settings('status:owned layout:cards')
  localStorage.setItem('thinginator.view', 'table')
  await open('/things')
  expect(viewShown()).toEqual(['Cards'])
  expect(typed()).toBe('')

  await type('layout:table')
  expect(viewShown()).toEqual(['Table'])
  expect(router.currentRoute.value.query).toMatchObject({ q: 'layout:table', default: '1' })

  // layout:any lets go of the default's: the view last picked here shows.
  await type('layout:any')
  expect(viewShown()).toEqual(['Table'])

  // The view the page has with nothing typed: no term needed for it.
  await type('layout:table')
  await pick('Cards')
  expect(typed()).toBe('')
  expect(viewShown()).toEqual(['Cards'])

  // The tree is written by its word, as the switcher says it.
  await pick('Tree')
  expect(typed()).toBe('layout:tree')
  expect(viewShown()).toEqual(['Tree'])
})

it("an older address's ?view= opens as the term in the search", async () => {
  await open('/things?view=cards&q=hulk')
  expect(typed()).toBe('hulk layout:cards')
  expect(viewShown()).toEqual(['Cards'])
  expect(router.currentRoute.value.query.view).toBeUndefined()
  expect(router.currentRoute.value.query.q).toBe('hulk layout:cards')

  // One reached on the page, too; the tree is the Things page's rows.
  await router.push('/things?view=tree&q=hulk')
  await settle()
  expect(typed()).toBe('hulk layout:tree')
  expect(viewShown()).toEqual(['Tree'])
})

it('with no layout: term anywhere, the view last picked shows, remembered between visits', async () => {
  localStorage.setItem('thinginator.view', 'cards')
  await open('/things')
  expect(viewShown()).toEqual(['Cards'])
  await pick('Table')
  expect(localStorage.getItem('thinginator.view')).toBe('table')

  // A search without the term (a link, the box emptied) shows it.
  wrapper?.unmount()
  await open('/things?q=hulk')
  expect(typed()).toBe('hulk')
  expect(viewShown()).toEqual(['Table'])
})

it('a dynamic list keeps its view as the term in its search, and opens in it', async () => {
  api.lists.mockResolvedValue({
    items: [
      {
        id: 'v1',
        kind: 'dynamic',
        item_count: null,
        name: 'Lab gear',
        q: 'tag:lab',
        status: null,
        place_id: null,
        tag: null,
        view: 'cards',
        columns: ['name'],
        sort: 'name',
        sort_field: null,
        direction: 'asc',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
    ],
  })
  localStorage.setItem('thinginator.view', 'table')
  await open('/things?list=v1')
  expect(typed()).toBe('tag:lab layout:cards')
  expect(viewShown()).toEqual(['Cards'])
  expect(lastQuery()).toMatchObject({ q: 'tag:lab layout:cards' })
})

it('All things with a view picked is still All things: a layout: term finds every Thing', async () => {
  await open('/things?q=')
  await pick('Cards')
  expect(typed()).toBe('layout:cards')
  const switcher = document.querySelector('.t-results__head [aria-haspopup="menu"]')
  expect(switcher?.textContent?.trim()).toBe('All things')
  expect(document.querySelector('.t-results__head')?.textContent).not.toContain('match')
})

it('a layout the server refuses shows nothing as switched and is sent for the server to say why', async () => {
  await open('/things')
  await type('layout:grid')
  expect(viewShown()).toEqual(['Tree'])
  expect(lastQuery()).toMatchObject({ q: 'status:owned layout:grid' })
})
