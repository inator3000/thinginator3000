// A page cursor belongs to the listing its first page was asked for. The
// Things page asks each next page of that same listing, also after the view
// (the search's `layout:` term) was switched without loading the list anew,
// and a cursor the server refuses starts the list over instead of an error
// that "Try again" cannot get past.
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

import { ApiError } from '@inator/ui-kit/api'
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

const named = (name: string, at: number) => ({
  ...thing,
  id: `019f0000-0000-7000-8000-${String(at).padStart(12, '0')}`,
  name,
})
const refused = () =>
  new ApiError(new Response(null, { status: 400 }), 'refused', {
    detail: {
      code: 'cursor_query_mismatch',
      message: 'The page cursor is invalid or belongs to another listing',
    },
  })
type Asked = { q?: string; cursor?: string }
/** A server whose next page goes on only from a cursor of the very query its first page was
 * asked with (`layout:` and all, as it was in production). */
function server(refuseEvery = false) {
  let firsts = 0
  const bound = new Map<string, string>()
  api.listThings.mockImplementation(async (asked: Asked) => {
    if (!asked.cursor) {
      firsts += 1
      const cursor = `c${firsts}`
      bound.set(cursor, asked.q ?? '')
      return { items: [named('Alpha', 1)], next_cursor: cursor, has_more: true, total: 2 }
    }
    if (refuseEvery || bound.get(asked.cursor) !== (asked.q ?? '')) throw refused()
    return { items: [named('Beta', 2)], next_cursor: null, has_more: false, total: 2 }
  })
}
const button = (label: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (node) => node.textContent?.trim() === label,
  )
async function more(label = 'Load more') {
  const found = button(label)
  expect(found, label).toBeDefined()
  found?.click()
  await settle()
}
const page = () => document.body.textContent ?? ''
const firstPages = () => api.listThings.mock.calls.filter(([asked]) => !asked.cursor).length

it('a view switched after the first page still loads the next one', async () => {
  server()
  await open('/things?q=hulk')
  expect(page()).toContain('Alpha')

  await pick('Table')
  expect(typed()).toBe('hulk layout:table')
  await more()

  expect(page()).toContain('Beta')
  expect(button('Try again')).toBeUndefined()
})

it('a next page whose cursor the server refuses starts the list over, not an error', async () => {
  server()
  await open('/things?q=hulk')
  const before = firstPages()
  // As a server deployed in between answers a cursor it gave.
  api.listThings.mockRejectedValueOnce(refused())
  await more()

  expect(firstPages()).toBe(before + 1)
  expect(page()).toContain('Alpha')
  expect(button('Try again')).toBeUndefined()
  await more()
  expect(page()).toContain('Beta')
})

it('a cursor refused again after starting over says so once, and Try again starts over', async () => {
  server(true)
  await open('/things?q=hulk')
  const before = firstPages()
  await more()
  expect(firstPages()).toBe(before + 1)
  await more()

  // Not round and round: the second refusal is said.
  expect(firstPages()).toBe(before + 1)
  expect(button('Try again')).toBeDefined()
  await more('Try again')
  expect(firstPages()).toBe(before + 2)
})
