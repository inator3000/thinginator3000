// A dashboard answer that comes after the member went on: a card copied or
// removed on a page left meanwhile, and a dashboard left as it was opening.
// And a Places card's Open, which goes where the card looks.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ConfirmHost, clearToasts, Toaster } from '@inator3000/ui-kit/v2'
import type { DashboardCard, DashboardPage } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup } from './dashboard-support'
import { asRole, type Role } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  createDashboard: vi.fn(),
  updateDashboard: vi.fn(),
  deleteDashboard: vi.fn(),
  orderDashboards: vi.fn(),
  rememberDashboard: vi.fn(),
  duplicateDashboardCard: vi.fn(),
  deleteDashboardCard: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardFormatCard from '../../src/components/dashboard/DashboardFormatCard.vue'
import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const board = {
  things: 9,
  status_counts: { owned: 7, wanted: 2, gone: 0 },
  places: 1,
  top_level_places: 1,
  added_last_7_days: 0,
  recently_added: [],
  warranties_ending: [],
  warranty_soon_days: 30,
  maintenance_due: [],
  maintenance_due_count: 0,
  maintenance_overdue_count: 0,
  needs_attention_count: 0,
  needs_attention: [],
  classes: [],
  paid_by_currency: [],
}

const page = (id: string, name: string, scope: 'shared' | 'personal', canEdit = true) =>
  ({ id, name, scope, can_edit: canEdit }) satisfies DashboardPage
const HOME = page('home', 'Home', 'shared')
const GARAGE = page('garage', 'Garage', 'shared')
const HOME_CARDS = [countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }), builtin('places')]
// Garage has a Places card of its own, under the same key.
const GARAGE_CARDS: DashboardCard[] = [builtin('recently_added'), builtin('places')]

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function open(
  pages: DashboardPage[],
  {
    role = 'owner',
    path = '/',
    last = null,
  }: { role?: Role; path?: string; last?: string | null } = {},
) {
  asRole(role)
  const editor = role !== 'viewer'
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue({ dashboards: pages, last_id: last, can_add_shared: editor })
  api.dashboardCards.mockImplementation(async (id: string) => {
    const at = pages.find((one) => one.id === id)
    const cards = id === 'home' ? HOME_CARDS : id === 'garage' ? GARAGE_CARDS : []
    return { ...cardsBody(cards, at?.can_edit ?? false), dashboard: at }
  })
  api.rememberDashboard.mockResolvedValue(undefined)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: { template: '<p>Things</p>' } },
      { path: '/:rest(.*)*', component: DashboardView },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { components: { ConfirmHost, Toaster }, template: '<router-view /><ConfirmHost /><Toaster />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
const tab = (name: string) =>
  [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find((el) => text(el) === name)

/** A server answer the test gives when it chooses. */
function held() {
  let resolve!: (body: unknown) => void
  let reject!: (error: unknown) => void
  const promise = new Promise((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}

function button(label: string) {
  const found = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}

async function pick(menu: string, item: string) {
  const trigger = button(menu)
  trigger.click()
  await flushPromises()
  // The rows of the menu it opened: each card on the page has a menu of its own.
  const list = document.getElementById(trigger.getAttribute('aria-controls') ?? '') ?? document
  const found = [...list.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
    (el) => text(el) === item,
  )
  if (!found) throw new Error(`No ${item} in ${menu}`)
  found.click()
  await flushPromises()
}

async function customize() {
  button('Customize dashboard').click()
  await flushPromises()
}

const drawn = () =>
  [...document.querySelectorAll<HTMLElement>('[data-card]')].map((one) => one.dataset.card)

it('a copy that answers after another page was opened is not drawn on that page', async () => {
  const slow = held()
  await open([HOME, GARAGE])
  await customize()
  api.duplicateDashboardCard.mockReturnValue(slow.promise)
  await pick('More for Places', 'Duplicate')
  expect(api.duplicateDashboardCard).toHaveBeenCalledTimes(1)
  tab('Garage')?.click()
  await flushPromises()
  const before = drawn()
  slow.resolve({ ...HOME_CARDS[1], key: 'copy-of-home', id: 'copy-of-home' })
  await flushPromises()
  expect(drawn()).toEqual(before)
})

it('a card removed on a page left meanwhile takes none from the page open now', async () => {
  const slow = held()
  await open([HOME, GARAGE])
  await customize()
  api.deleteDashboardCard.mockReturnValue(slow.promise)
  await pick('More for Places', 'Remove')
  ;[...document.querySelectorAll<HTMLButtonElement>('dialog[open] button')]
    .find((one) => text(one) === 'Remove')
    ?.click()
  await flushPromises()
  expect(api.deleteDashboardCard).toHaveBeenCalledTimes(1)
  tab('Garage')?.click()
  await flushPromises()
  const before = drawn()
  slow.resolve(undefined)
  await flushPromises()
  expect(drawn()).toEqual(before)
})

it('a dashboard left before its pages answered asks for none of their cards', async () => {
  const slow = held()
  await open([HOME])
  wrapper?.unmount()
  vi.clearAllMocks()
  api.dashboards.mockReturnValue(slow.promise)
  wrapper = mount(DashboardView, { global: { plugins: [router, createPinia()] } })
  await flushPromises()
  wrapper.unmount()
  wrapper = undefined
  slow.resolve({ dashboards: [HOME], last_id: null, can_add_shared: true })
  await flushPromises()
  expect(api.dashboardCards).not.toHaveBeenCalled()
})

it('a Places card with a search of its own opens that search, as a tree', async () => {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(DashboardFormatCard, {
    attachTo: document.body,
    global: { plugins: [router, createPinia()] },
    props: {
      title: 'Sheds',
      query: 'tag:shed has:children',
      format: 'places',
      clickThrough: true,
      result: { things: 0, rows: [] },
    } as never,
  })
  await flushPromises()
  const link = document.querySelector<HTMLAnchorElement>('a[aria-label="Open Sheds"]')
  expect(new URLSearchParams(link?.getAttribute('href')?.split('?')[1]).get('q')).toBe(
    'tag:shed has:children layout:tree',
  )
})
