// The Things table in the app's frame (Misaka 2026-11-29: "the scrollbar is
// still somewhere off screen"): under the page's header, its search card
// and the table's card, the table's box ran past the foot of the window,
// its horizontal scrollbar with it, so the page had to be scrolled first.
// Now the table ends inside the page's pane (above a phone's tab bar, and
// above the selection bar while selecting), the page has nothing left to
// scroll, and the rows scroll inside the table. In Chromium with the kit's
// and the app's styles; the API is answered here.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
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

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  mocks.fetcher.mockImplementation(async () => new Response(null, { status: 404 }))
  api.listThings.mockResolvedValue({
    items: Array.from({ length: 40 }, (_, index) => thing(index)),
    next_cursor: null,
    has_more: false,
    total: 40,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
})

afterEach(() => {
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

async function openTable(width: number, height: number) {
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
  expect(document.querySelector('.ik-data-table')).not.toBeNull()
}

// Where the table's box ends, and the visible page's foot: the pane's, or
// the top of a phone's tab bar or of the selection bar over it.
function measure() {
  const table = document.querySelector<HTMLElement>('.ik-data-table')!
  const pane = document.querySelector<HTMLElement>('.ik-app__scroll')!
  let end = pane.getBoundingClientRect().bottom
  for (const bar of document.querySelectorAll<HTMLElement>('.ik-app-tabs, .ik-selection-bar')) {
    end = Math.min(end, bar.getBoundingClientRect().top)
  }
  return {
    bottom: table.getBoundingClientRect().bottom,
    cardBottom: table.closest('.ik-card')!.getBoundingClientRect().bottom,
    end,
    pageScroll: pane.scrollHeight - pane.clientHeight,
    sideways: table.scrollWidth > table.clientWidth,
    rowsScroll: table.scrollHeight - table.clientHeight,
  }
}

function expectFits(what: string) {
  const at = measure()
  expect(at.sideways, `${what}: twelve columns scroll sideways`).toBe(true)
  expect(at.rowsScroll, `${what}: the rows scroll inside the table`).toBeGreaterThan(100)
  expect(at.bottom, `${what}: the table's foot (its scrollbar) is on screen`).toBeLessThanOrEqual(
    at.end + 0.5,
  )
  expect(at.pageScroll, `${what}: the page has nothing left to scroll`).toBeLessThanOrEqual(1)
}

// Misaka 2026-11-29, after the fit: "too much empty space below": the
// card ended 76px above the window's foot (the page's bottom space, the
// pane's padding and the gap above the idle load-more row). Now one card
// gap under it, as between two cards; on a phone as much above the tab bar.
function expectTight(what: string) {
  const at = measure()
  const gap = at.end - at.cardBottom
  expect(gap, `${what}: the space under the table's card`).toBeLessThanOrEqual(24)
  expect(gap, `${what}: the space under the table's card`).toBeGreaterThanOrEqual(8)
}

for (const [width, height] of [
  [1200, 970],
  [1280, 900],
  [1440, 900],
  [1200, 720],
  [390, 844],
] as const) {
  it(`at ${width}×${height} the table's foot and scrollbar are on screen without a page scroll, one card gap under its card`, async () => {
    await openTable(width, height)
    expectFits(`${width}×${height}`)
    expectTight(`${width}×${height}`)
  })
}

it('on a phone the last row scrolls out from under the + button inside the table', async () => {
  await openTable(390, 844)
  const table = document.querySelector<HTMLElement>('.ik-data-table')!
  table.scrollTop = table.scrollHeight
  await settle()
  const button = document.querySelector<HTMLElement>('.ik-page-action--floating')
  expect(button, 'the + button floats over the page').not.toBeNull()
  const rows = table.querySelectorAll('tbody tr')
  expect(rows[rows.length - 1]!.getBoundingClientRect().bottom).toBeLessThanOrEqual(
    button!.getBoundingClientRect().top,
  )
})

it('a window made shorter fits the table to it again', async () => {
  await openTable(1200, 970)
  await page.viewport(1200, 720)
  await settle()
  expectFits('1200×720')
  expectTight('1200×720')
})

it('while selecting, the table ends above the selection bar', async () => {
  await openTable(1200, 970)
  const select = document.querySelector<HTMLButtonElement>('button.t-select-toggle')
  expect(select).not.toBeNull()
  select!.click()
  await settle()
  expect(document.querySelector('.ik-selection-bar')).not.toBeNull()
  expectFits('selecting')
})
