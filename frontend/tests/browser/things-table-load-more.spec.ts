// The Things table's next pages (Misaka 2026-11-29: "Loading more…" with a
// spinner under the table's card for ~3s on opening, while it walked every
// page). The table is its own box fitted to the page, always on screen, so
// a load-more row under its card was always in reach. Now the next page is
// asked for only as the table's own rows near their end (a scroll inside
// the table, or the keys moving down the rows), and "Loading more…" is a
// last row inside the table. In Chromium with the kit's and the app's
// styles; the API is answered here, three pages of 50 Things.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})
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
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import App from '../../src/App.vue'
import { setTokensFromResponse, type User, workspaceStore } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'
import ThingsView from '../../src/views/things/ThingsView.vue'

const home = { id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }
const thing = (index: number) => ({
  id: `019f0000-0000-7000-8000-${String(index).padStart(12, '0')}`,
  parent_id: null,
  name: `Bench power supply number ${index}`,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Rigol Technologies',
  model: `DP832A rev ${index}`,
  serial_number: `SN-${10_000 + index}`,
  purchased_at: '2026-01-02',
  price: '399.00',
  currency: 'EUR',
  warranty_until: '2028-01-02',
  tags: [],
  path: [{ id: 'p', name: 'Garage', is_place: true }],
  children_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  fields: {},
})
const COLUMNS =
  'name,place,status,quantity,maker,model,serial,bought,price,sum(price),warranty,added'
const PAGE = 50
const PAGES = 3

let wrapper: ReturnType<typeof mount> | undefined
// The next pages asked for (by their cursor), each answered once `release()` is called.
let asked: string[] = []
let held: Array<() => void> = []
const release = () => {
  for (const go of held.splice(0)) go()
}

beforeEach(() => {
  localStorage.clear()
  asked = []
  held = []
  mocks.fetcher.mockImplementation(async () => new Response(null, { status: 404 }))
  api.listThings.mockImplementation(async (query: { cursor?: string; limit?: number }) => {
    const at = query.cursor ? Number(query.cursor) : 0
    const size = query.cursor ? PAGE : (query.limit ?? PAGE)
    if (query.cursor) {
      asked.push(query.cursor)
      await new Promise<void>((resolve) => held.push(resolve))
    }
    const end = Math.min(at + size, PAGE * PAGES)
    return {
      items: Array.from({ length: end - at }, (_, index) => thing(at + index)),
      next_cursor: end < PAGE * PAGES ? String(end) : null,
      has_more: end < PAGE * PAGES,
      total: PAGE * PAGES,
    }
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
})

afterEach(() => {
  release()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  sessionStorage.clear()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
}

async function openTable(width = 1200, height = 910) {
  await page.viewport(width, height)
  localStorage.setItem('thinginator.view', 'table')
  setActivePinia(createPinia())
  useAuthStore().applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'misaka',
    email: 'misaka@example.test',
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [home],
    default_workspace_id: home.id,
  } as unknown as User)
  workspaceStore.sync({ workspaces: [home], default_workspace_id: home.id } as never)
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things?cols=${COLUMNS}`)
  await router.isReady()
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await settle()
  await settle()
  await settle()
  expect(document.querySelector('.ik-data-table--fitted')).not.toBeNull()
}

const table = () => document.querySelector<HTMLElement>('.ik-data-table')!
const rowCount = () => table().querySelectorAll('tr[data-key]').length
// The load-more rows showing anything, and whether each is inside the table's box.
function shownMore() {
  const box = table().getBoundingClientRect()
  return [...document.querySelectorAll<HTMLElement>('.ik-auto-load--shown')].map((element) => {
    const at = element.getBoundingClientRect()
    return {
      inside: table().contains(element),
      loading: /Loading more/.test(element.textContent ?? ''),
      within:
        at.left >= box.left - 0.5 &&
        at.right <= box.right + 0.5 &&
        at.top >= box.top - 0.5 &&
        at.bottom <= box.bottom + 0.5,
    }
  })
}

it('opening the table with three pages asks for one, and nothing loads under its card', async () => {
  await openTable()
  expect(asked, 'no next page asked for on opening').toEqual([])
  expect(rowCount()).toBe(PAGE)
  expect(
    shownMore().filter((one) => !one.inside),
    'no load-more row outside the table',
  ).toEqual([])
  expect(
    shownMore().some((one) => one.loading),
    'no "Loading more…" anywhere',
  ).toBe(false)
})

it('scrolling the table to its end loads page 2, "Loading more…" in a last row inside the table', async () => {
  await openTable()
  table().scrollTop = table().scrollHeight
  await settle()
  expect(asked, 'the end in view asks for page 2').toEqual([String(PAGE)])
  const more = shownMore()
  expect(more).toHaveLength(1)
  expect(more[0], 'inside the table, on screen').toEqual({
    inside: true,
    loading: true,
    within: true,
  })
  // Scrolled sideways, the words stay in sight.
  table().scrollLeft = table().scrollWidth
  await settle()
  expect(shownMore()[0]?.within, 'in view while the table is scrolled sideways').toBe(true)
  release()
  await settle()
  expect(rowCount()).toBe(PAGE * 2)
  expect(asked, 'page 2 pushes the end away: nothing more asked for').toEqual([String(PAGE)])
  expect(shownMore().some((one) => one.loading || !one.inside)).toBe(false)
})

it('the keys going down past the loaded rows load the next page and go on into it', async () => {
  await openTable()
  table().querySelector<HTMLElement>('.t-table__name')!.focus()
  await userEvent.keyboard('{End}')
  await settle()
  expect(asked, 'End brings the end of the rows in view: page 2 asked for').toEqual([String(PAGE)])
  release()
  await settle()
  await userEvent.keyboard('{ArrowDown}')
  await settle()
  const key = document.activeElement?.closest<HTMLElement>('tr')?.dataset.key
  expect(key, 'the next row is the first of page 2').toBe(thing(PAGE).id)
})
