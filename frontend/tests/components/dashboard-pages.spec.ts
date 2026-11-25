// The dashboard's pages, as dashinator's: no strip while a member sees one
// page; with two, tabs (shared, then their own) that switch the page, put it
// in the link and remember it. Customize carries the strip for one page too,
// with Add page (shared for owners and editors, just for me for anyone),
// Rename and Delete; a viewer's Customize leaves the shared page's cards be.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator/ui-kit/api'
import { ConfirmHost, clearToasts, Toaster } from '@inator/ui-kit/v2'
import type { DashboardCard, DashboardPage } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup } from './dashboard-support'
import { asRole, type Role } from './workspace-role'

// The cards are read as of the browser's calendar day.
const TODAY = { query: { today: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) } }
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
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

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
const MINE = page('mine', 'Mine', 'personal')
const HOME_CARDS = [countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }), builtin('places')]
const GARAGE_CARDS: DashboardCard[] = [builtin('recently_added')]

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
const tabs = () => [...document.querySelectorAll<HTMLElement>('[role="tab"]')].map(text)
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

async function submitName(name: string, action: string) {
  const box = document.querySelector<HTMLInputElement>('input[aria-label="Name"]')
  if (!box) throw new Error('No name box')
  box.value = name
  box.dispatchEvent(new Event('input', { bubbles: true }))
  await flushPromises()
  ;[...(document.querySelector('dialog[open], [role="dialog"]')?.querySelectorAll('button') ?? [])]
    .find((el) => text(el) === action)
    ?.click()
  await flushPromises()
}

async function customize() {
  button('Customize dashboard').click()
  await flushPromises()
}

describe('the page strip', () => {
  it('is not drawn for one page, and is in Customize with Add page', async () => {
    await open([HOME])
    expect(document.querySelector('[role="tablist"]')).toBeNull()
    await customize()
    expect(tabs()).toEqual(['Home'])
    expect(() => button('Add page')).not.toThrow()
  })

  it('switches pages: their cards, the link and the one opened last', async () => {
    await open([HOME, GARAGE, MINE])
    expect(tabs()).toEqual(['Home', 'Garage', 'Mine'])
    expect(api.dashboardCards).toHaveBeenLastCalledWith('home', TODAY)
    tab('Garage')?.click()
    await flushPromises()
    expect(api.dashboardCards).toHaveBeenLastCalledWith('garage', TODAY)
    expect(api.rememberDashboard).toHaveBeenCalledWith('garage')
    expect(router.currentRoute.value.query.page).toBe('garage')
    expect(document.querySelector('[data-card="recently_added"]')).not.toBeNull()
    expect(document.querySelector('[data-card="places"]')).toBeNull()
  })

  it('shows the page asked for last, not the answer that lands last', async () => {
    await open([HOME, GARAGE, MINE])
    let release: () => void = () => undefined
    const held = new Promise<void>((resolve) => {
      release = resolve
    })
    const pages = [HOME, GARAGE, MINE]
    api.dashboardCards.mockImplementation(async (id: string) => {
      if (id === 'garage') await held
      const at = pages.find((one) => one.id === id)
      return { ...cardsBody(id === 'garage' ? GARAGE_CARDS : []), dashboard: at }
    })
    tab('Garage')?.click()
    await flushPromises()
    tab('Mine')?.click()
    await flushPromises()
    release()
    await flushPromises()
    expect(router.currentRoute.value.query.page).toBe('mine')
    expect(document.querySelector('[data-card="recently_added"]')).toBeNull()
    expect(text(document.body)).toContain('No cards on this page yet')
    expect(api.rememberDashboard.mock.calls).toEqual([['mine']])
  })

  it('drops a failure for a page the member has left', async () => {
    await open([HOME, GARAGE, MINE])
    let fail: (error: Error) => void = () => undefined
    const held = new Promise<never>((_resolve, reject) => {
      fail = reject
    })
    api.dashboardCards.mockImplementation(async (id: string) => {
      if (id === 'garage') return held
      return { ...cardsBody(HOME_CARDS), dashboard: MINE }
    })
    tab('Garage')?.click()
    await flushPromises()
    tab('Mine')?.click()
    await flushPromises()
    fail(new Error('offline'))
    await flushPromises()
    expect(document.querySelector('[data-card="places"]')).not.toBeNull()
    expect(document.querySelector('.ik-toast__text')).toBeNull()
  })

  it('opens the page the link names, else the one opened last', async () => {
    await open([HOME, GARAGE, MINE], { path: '/?page=mine', last: 'garage' })
    expect(api.dashboardCards).toHaveBeenCalledWith('mine', TODAY)
    expect(text(document.body)).toContain('No cards on this page yet')
    wrapper?.unmount()
    await open([HOME, GARAGE, MINE], { last: 'garage' })
    expect(api.dashboardCards).toHaveBeenLastCalledWith('garage', TODAY)
  })
})

describe('Customize', () => {
  it('adds a page just for me and opens it', async () => {
    await open([HOME])
    api.createDashboard.mockResolvedValue(MINE)
    await customize()
    await pick('Add page', 'Just for me')
    const name = document.querySelector<HTMLInputElement>('input[aria-label="Name"]')
    if (!name) throw new Error('No name box')
    name.value = 'Mine'
    name.dispatchEvent(new Event('input', { bubbles: true }))
    await flushPromises()
    // The dialog's own Add page, not the strip's menu of that name.
    ;[
      ...(document.querySelector('dialog[open], [role="dialog"]')?.querySelectorAll('button') ??
        []),
    ]
      .find((el) => text(el) === 'Add page')
      ?.click()
    await flushPromises()
    expect(api.createDashboard).toHaveBeenCalledWith({ name: 'Mine', scope: 'personal' })
    expect(tabs()).toEqual(['Home', 'Mine'])
    expect(api.dashboardCards).toHaveBeenLastCalledWith('mine', TODAY)
  })

  it('opens another page once the open page’s layout save on its way is done', async () => {
    await open([HOME, GARAGE])
    const answer = held()
    api.saveDashboardLayout.mockImplementation(() => answer.promise)
    await customize()
    await pick('More for Places', 'Hide')
    tab('Garage')?.click()
    await flushPromises()
    // Read now, Home could come back without Places hidden when the member returns.
    expect(api.dashboardCards).not.toHaveBeenCalledWith('garage', TODAY)
    answer.resolve(cardsBody(HOME_CARDS))
    await flushPromises()
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    expect(api.dashboardCards).toHaveBeenLastCalledWith('garage', TODAY)
    // Still in Customize, on the other page.
    expect(document.querySelector('[data-card="recently_added"] .t-dash-slot__bar')).not.toBeNull()
  })

  it('leaves the dashboard mid-save only once every change is saved, the last one too', async () => {
    await open([HOME, GARAGE])
    const answers: ReturnType<typeof held>[] = []
    api.saveDashboardLayout.mockImplementation(() => {
      answers.push(held())
      return answers.at(-1)?.promise
    })
    await customize()
    button('Move Places up').click()
    await flushPromises()
    // On its way; the next change waits for it.
    await pick('More for Places', 'Hide')
    void router.push('/things')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/')
    answers[0]?.resolve(cardsBody(HOME_CARDS))
    await flushPromises()
    answers[1]?.resolve(cardsBody(HOME_CARDS))
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/things')
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(2)
    const [id, body] = api.saveDashboardLayout.mock.lastCall ?? []
    expect(id).toBe('home')
    expect((body as { cards: { key: string; hidden: boolean }[] }).cards).toEqual([
      expect.objectContaining({ key: 'places', hidden: true }),
      expect.objectContaining({ key: HOME_CARDS[0]?.key, hidden: false }),
    ])
  })

  it('leaves anyway when the layout save on its way fails, saying it was not saved', async () => {
    await open([HOME, GARAGE])
    const answer = held()
    api.saveDashboardLayout.mockImplementation(() => answer.promise)
    await customize()
    await pick('More for Places', 'Hide')
    const reads = api.dashboards.mock.calls.length
    void router.push('/things')
    await flushPromises()
    answer.reject(new ApiError(new Response(null, { status: 409 }), 'Changed', {}, 'PUT'))
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/things')
    expect(text(document.querySelector('.ik-toast__text'))).toBe(
      'Someone changed the dashboard meanwhile: the layout was not saved.',
    )
    // Not read again for a dashboard the member has left.
    expect(api.dashboards.mock.calls.length).toBe(reads)
  })

  it('saves nothing on leaving when Customize changed no place', async () => {
    await open([HOME, GARAGE])
    await customize()
    await router.push('/things')
    await flushPromises()
    expect(api.saveDashboardLayout).not.toHaveBeenCalled()
    expect(router.currentRoute.value.path).toBe('/things')
  })

  it('deletes the open page after asking, and opens the first one', async () => {
    await open([HOME, GARAGE], { path: '/?page=garage' })
    api.deleteDashboard.mockResolvedValue(undefined)
    await customize()
    await pick('Garage: page actions', 'Delete page')
    button('Delete').click()
    await flushPromises()
    expect(api.deleteDashboard).toHaveBeenCalledWith('garage')
    expect(tabs()).toEqual(['Home'])
    expect(api.dashboardCards).toHaveBeenLastCalledWith('home', TODAY)
  })

  it('renames the open page', async () => {
    await open([HOME, GARAGE], { path: '/?page=garage' })
    api.updateDashboard.mockResolvedValue({ ...GARAGE, name: 'Shed' })
    await customize()
    await pick('Garage: page actions', 'Rename')
    await submitName('Shed', 'Rename')
    expect(api.updateDashboard).toHaveBeenCalledWith('garage', { name: 'Shed' })
    expect(tabs()).toEqual(['Home', 'Shed'])
  })

  it('makes an editor’s own page shared, last of the shared ones', async () => {
    await open([HOME, MINE, page('more', 'More', 'personal')], { path: '/?page=mine' })
    api.updateDashboard.mockResolvedValue({ ...MINE, scope: 'shared' })
    await customize()
    await pick('Mine: page actions', 'Make shared')
    expect(api.updateDashboard).toHaveBeenCalledWith('mine', { scope: 'shared' })
    expect(tabs()).toEqual(['Home', 'Mine', 'More'])
    const own = [...document.querySelectorAll('[role="tab"]')].filter((el) =>
      el.querySelector('svg'),
    )
    expect(own.map(text)).toEqual(['More'])
  })

  it('moves a tab within its own group and keeps the order the server sends', async () => {
    await open([HOME, GARAGE, MINE])
    api.orderDashboards.mockResolvedValue({
      dashboards: [GARAGE, HOME, MINE],
      last_id: null,
      can_add_shared: true,
    })
    await customize()
    tab('Home')?.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'ArrowRight', altKey: true, bubbles: true }),
    )
    await flushPromises()
    expect(api.orderDashboards).toHaveBeenCalledWith(['garage', 'home'])
    expect(tabs()).toEqual(['Garage', 'Home', 'Mine'])
  })

  it('reads the pages again when they changed meanwhile', async () => {
    await open([HOME, GARAGE])
    api.orderDashboards.mockRejectedValue(
      new ApiError(new Response(null, { status: 409 }), 'Changed', {}, 'PUT'),
    )
    await customize()
    const reads = api.dashboards.mock.calls.length
    api.dashboards.mockResolvedValue({
      dashboards: [GARAGE, HOME, page('new', 'New', 'shared')],
      last_id: null,
      can_add_shared: true,
    })
    tab('Home')?.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'ArrowRight', altKey: true, bubbles: true }),
    )
    await flushPromises()
    expect(api.dashboards.mock.calls.length).toBe(reads + 1)
    expect(tabs()).toEqual(['Garage', 'Home', 'New'])
  })

  it('tells a viewer the shared pages keep the workspace’s order', async () => {
    const shared = [
      page('home', 'Home', 'shared', false),
      page('garage', 'Garage', 'shared', false),
    ]
    await open([...shared, MINE], { role: 'viewer' })
    await customize()
    tab('Home')?.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'ArrowRight', altKey: true, bubbles: true }),
    )
    await flushPromises()
    expect(api.orderDashboards).not.toHaveBeenCalled()
    expect(tabs()).toEqual(['Home', 'Garage', 'Mine'])
    expect(text(document.querySelector('.ik-toast__text'))).toContain(
      'Shared pages are put in order by the workspace’s owners and editors',
    )
  })

  it('offers no Delete for the last shared page', async () => {
    await open([HOME, MINE])
    await customize()
    button('Home: page actions').click()
    await flushPromises()
    const items = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].map(text)
    expect(items).toContain('Rename')
    expect(items).not.toContain('Delete page')
  })

  it('gives a viewer pages of their own and leaves the shared cards be', async () => {
    await open([page('home', 'Home', 'shared', false)], { role: 'viewer' })
    await customize()
    expect(document.querySelector('.t-dash-slot__bar')).toBeNull()
    expect(() => button('Add card')).toThrow()
    button('Add page').click()
    await flushPromises()
    const items = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].map(text)
    expect(items).toContain('Just for me')
    expect(items).toContain('Import YAML or JSON…')
    expect(items).not.toContain('Shared with the workspace')
  })
})
