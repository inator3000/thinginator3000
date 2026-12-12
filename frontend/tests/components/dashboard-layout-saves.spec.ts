// Customize saves every change to the cards' places as it is made, as it
// saves everything else: a card moved, hidden or shown, laid across the row
// or put in the other column. Done only leaves Customize. Saves go one at a
// time in order, a burst ending in its last change; one that fails puts the
// page back as the server has it.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator3000/ui-kit/api'
import { ConfirmHost, clearToasts, Toaster } from '@inator3000/ui-kit/v2'
import type { DashboardCard } from '../../src/api/contracts'
import { BUILTIN_KEYS, builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'
import { asRole } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  rememberDashboard: vi.fn(),
  duplicateDashboardCard: vi.fn(),
  deleteDashboardCard: vi.fn(),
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
  added_last_7_days: 3,
  recently_added: [],
  warranties_ending: [],
  warranty_soon_days: 30,
  maintenance_due: [],
  maintenance_due_count: 0,
  maintenance_overdue_count: 0,
  needs_attention_count: 0,
  needs_attention: [],
  classes: [],
  paid_by_currency: [{ currency: 'EUR', total: '120.00', things: 1 }],
}

const home = () => [
  countsGroup({ things: 9, places: 1, wanted: 2, gone: 0, week: 3, top: 1 }),
  ...BUILTIN_KEYS.map((key) => builtin(key)),
]

// The server: the layout it has, read and saved as the page asks.
let stored: DashboardCard[] = []
let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

type Layout = { cards: (Partial<DashboardCard> & { key: string })[] }
function keep(body: Layout) {
  stored = body.cards.flatMap((place) => {
    const card = stored.find((one) => one.key === place.key)
    return card ? [{ ...card, ...place }] : []
  })
  return cardsBody(stored)
}

/** As the server does: a layout naming other cards than it has is refused. */
function keepSameCards(body: Layout) {
  const keys = (cards: { key: string }[]) =>
    cards
      .map((one) => one.key)
      .sort()
      .join()
  if (keys(body.cards) !== keys(stored)) {
    throw new ApiError(new Response(null, { status: 409 }), 'Conflict', {}, 'PUT')
  }
  return keep(body)
}

/** A server answer the test gives when it chooses. */
function held() {
  let resolve!: () => void
  let reject!: (error: unknown) => void
  const promise = new Promise<void>((yes, no) => {
    resolve = yes
    reject = no
  })
  return { promise, resolve, reject }
}

async function open(cards: DashboardCard[] = home()) {
  asRole('owner')
  stored = cards
  api.dashboard.mockResolvedValue(board)
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockImplementation(async () => cardsBody(stored))
  api.rememberDashboard.mockResolvedValue(undefined)
  api.saveDashboardLayout.mockImplementation(async (_id: string, body: Layout) => keep(body))
  await mountPage()
}

async function mountPage() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    // As the app's frame mounts a page: AppScaffold's ConfirmHost beside it.
    {
      components: { ConfirmHost, Toaster },
      template: '<router-view /><ConfirmHost /><Toaster />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
function button(label: string) {
  const found = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}
async function press(label: string) {
  button(label).click()
  await flushPromises()
}
// Hide is in the card's menu.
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
const wide = () =>
  [...document.querySelectorAll<HTMLElement>('[data-column="wide"] > [data-card]')].map(
    (el) => el.dataset.card,
  )
const where = (key: string) => stored.find((one) => one.key === key)
const storedWide = () =>
  stored.filter((one) => one.column === 'wide' && one.span === 'column').map((one) => one.key)

describe('Customize saves the layout as it changes', () => {
  it('saves a card moved down its column without Done, and the page reads it so again', async () => {
    await open()
    await press('Customize dashboard')
    await press('Move Recently added down')
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    expect(storedWide()).toEqual(['places', 'recently_added'])

    // Read again (the page reloaded), it is where it was moved.
    wrapper?.unmount()
    await mountPage()
    expect(wide()).toEqual(['places', 'recently_added'])
  })

  it('saves Hide and Show, across the row and the other column, each at once', async () => {
    await open()
    await press('Customize dashboard')
    await pick('More for Classes', 'Hide')
    expect(where('classes')?.hidden).toBe(true)
    await press('Show Classes')
    expect(where('classes')?.hidden).toBe(false)
    await press('What it cost across the row')
    expect(where('paid')?.span).toBe('row')
    await press('What it cost across the row')
    expect(where('paid')?.span).toBe('column')
    await press('Move Places to the narrow column')
    expect(where('places')?.column).toBe('narrow')
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(5)
    // Nothing is left for Done.
    await press('Done')
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(5)
  })

  it('sends one save at a time, and a quick run of moves ends in the last order', async () => {
    await open()
    const answers: ReturnType<typeof held>[] = []
    api.saveDashboardLayout.mockImplementation(async (_id: string, body: Layout) => {
      const answer = held()
      answers.push(answer)
      await answer.promise
      return keep(body)
    })
    await press('Customize dashboard')
    await press('Move Recently added down')
    await press('Move Recently added up')
    await press('Move Recently added down')
    // The screen has the last move; the server has the first on its way, only.
    expect(wide()).toEqual(['places', 'recently_added'])
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    answers[0]?.resolve()
    await flushPromises()
    // The two waiting were one: the last.
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(2)
    answers[1]?.resolve()
    await flushPromises()
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(2)
    expect(storedWide()).toEqual(['places', 'recently_added'])
    expect(wide()).toEqual(['places', 'recently_added'])
  })

  it('ends with the server holding both of two quick changes, the second after the first', async () => {
    await open()
    const answers: ReturnType<typeof held>[] = []
    api.saveDashboardLayout.mockImplementation(async (_id: string, body: Layout) => {
      const answer = held()
      answers.push(answer)
      await answer.promise
      return keep(body)
    })
    await press('Customize dashboard')
    await press('Move Recently added down')
    await pick('More for Classes', 'Hide')
    answers[0]?.resolve()
    await flushPromises()
    answers[1]?.resolve()
    await flushPromises()
    expect(storedWide()).toEqual(['places', 'recently_added'])
    expect(where('classes')?.hidden).toBe(true)
    expect(wide()).toEqual(['places', 'recently_added'])
    expect(document.querySelector('[data-card="classes"]')).toBeNull()
  })

  it('puts the page back as the server has it when a save fails, saying so', async () => {
    await open()
    const answer = held()
    api.saveDashboardLayout.mockImplementation(async () => {
      await answer.promise
      throw new Error('unreachable')
    })
    await press('Customize dashboard')
    await press('Move Recently added down')
    // A change made while the failing one is on its way builds on it: it goes too.
    await pick('More for Classes', 'Hide')
    expect(wide()).toEqual(['places', 'recently_added'])
    answer.reject(new ApiError(new Response(null, { status: 500 }), 'Server error', {}, 'PUT'))
    await flushPromises()
    expect(wide()).toEqual(['recently_added', 'places'])
    expect(document.querySelector('[data-card="classes"]')).not.toBeNull()
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    expect(text(document.querySelector('.ik-toast__text'))).toBe(
      'The service is temporarily unavailable. Try again in a moment.',
    )
    expect(where('classes')?.hidden).toBe(false)
  })

  it('keeps what each card shows as read for the browser’s day once a move is saved', async () => {
    const total = (amount: string) => ({
      things: 1,
      valued: 1,
      lines: [{ currency: 'EUR', amount, things: 1 }],
    })
    await open(
      home().map((one) => (one.key === 'paid' ? { ...one, result: total('1240.00') } : one)),
    )
    // The save's answer is worked out on the server's day: another total.
    api.saveDashboardLayout.mockImplementation(async (_id: string, body: Layout) => {
      const answer = keep(body)
      return {
        ...answer,
        cards: answer.cards.map((one) =>
          one.key === 'paid' ? { ...one, result: total('5.00') } : one,
        ),
      }
    })
    await press('Customize dashboard')
    expect(text(document.querySelector('[data-card="paid"]'))).toContain('1,240')
    await press('Move Recently added down')
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    expect(wide()).toEqual(['places', 'recently_added'])
    expect(text(document.querySelector('[data-card="paid"]'))).toContain('1,240')
  })

  it('asks before the tab closes while a save is on its way, and not after', async () => {
    await open()
    const answer = held()
    api.saveDashboardLayout.mockImplementation(async (_id: string, body: Layout) => {
      await answer.promise
      return keep(body)
    })
    await press('Customize dashboard')
    await pick('More for Classes', 'Hide')
    const closing = () => {
      const event = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(event)
      return event.defaultPrevented
    }
    expect(closing()).toBe(true)
    answer.resolve()
    await flushPromises()
    expect(closing()).toBe(false)
  })

  // The server takes a layout only with the cards it has: a card added or
  // removed while a move is on its way would have it refused, and the member
  // told someone else changed the page.
  it('removes a card once the layout save on its way is done, the move kept', async () => {
    await open()
    const answer = held()
    api.saveDashboardLayout.mockImplementation(async (_id: string, body: Layout) => {
      await answer.promise
      return keepSameCards(body)
    })
    api.deleteDashboardCard.mockImplementation(async (id: string) => {
      stored = stored.filter((one) => one.id !== id)
    })
    await press('Customize dashboard')
    await press('Move Recently added down')
    await pick('More for Classes', 'Remove')
    const question = document.querySelector('dialog[open]')
    const yes = [...(question?.querySelectorAll('button') ?? [])].find(
      (el) => text(el) === 'Remove',
    )
    if (!yes) throw new Error('No Remove in the question')
    yes.click()
    await flushPromises()
    expect(api.deleteDashboardCard).not.toHaveBeenCalled()
    answer.resolve()
    await flushPromises()
    expect(api.deleteDashboardCard).toHaveBeenCalledWith('classes')
    expect(storedWide()).toEqual(['places', 'recently_added'])
    expect(where('classes')).toBeUndefined()
    expect(document.querySelector('[data-card="classes"]')).toBeNull()
    expect(text(document.querySelector('.ik-toast__text'))).toBe('Classes is off the dashboard')
  })

  it('copies a card once the layout save on its way is done, the move kept', async () => {
    await open()
    const answer = held()
    api.saveDashboardLayout.mockImplementation(async (_id: string, body: Layout) => {
      await answer.promise
      return keepSameCards(body)
    })
    api.duplicateDashboardCard.mockImplementation(async (id: string) => {
      const at = stored.findIndex((one) => one.id === id)
      const copy = { ...stored[at], key: 'classes_copy', id: 'classes_copy' } as DashboardCard
      stored.splice(at + 1, 0, copy)
      return copy
    })
    await press('Customize dashboard')
    await press('Move Recently added down')
    await pick('More for Classes', 'Duplicate')
    expect(api.duplicateDashboardCard).not.toHaveBeenCalled()
    answer.resolve()
    await flushPromises()
    expect(api.duplicateDashboardCard).toHaveBeenCalledWith('classes')
    expect(storedWide()).toEqual(['places', 'recently_added'])
    expect(where('classes_copy')).toBeDefined()
    expect(document.querySelector('[data-card="classes_copy"]')).not.toBeNull()
    expect(text(document.querySelector('.ik-toast__text'))).toBe(
      'A copy of Classes is on the dashboard',
    )
  })
})
