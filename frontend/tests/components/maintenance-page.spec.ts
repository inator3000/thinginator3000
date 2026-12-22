// The workspace's /maintenance page: the address picks its view and filters,
// each filter asks the API for those entries on the reader's day, a row opens
// its Thing, an open one has a quick Done, and History says what it cost.
// A viewer gets no Done. The nav badge is the overdue count.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import type { WorkspaceMaintenance } from '../../src/api/contracts'
import { asRole, type Role } from './workspace-role'

const api = vi.hoisted(() => ({
  workspaceMaintenance: vi.fn(),
  maintenanceSummary: vi.fn(),
  markMaintenanceDone: vi.fn(),
  places: vi.fn(),
  tags: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import {
  maintenanceBadge,
  refreshMaintenanceSummary,
  resetMaintenanceSummary,
} from '../../src/lib/maintenanceSummary'
import MaintenanceView from '../../src/views/maintenance/MaintenanceView.vue'

const CAR = '019f0000-0000-7000-8000-0000000000c1'
const oil = {
  id: '019f0000-0000-7000-8000-0000000000e1',
  thing_id: CAR,
  title: 'Oil change',
  notes: null,
  cost: null,
  currency: null,
  scheduled_on: '2026-10-30',
  done_on: null,
  skipped_on: null,
  state: 'planned',
  series_id: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  days_left: -3,
  series: null,
  thing: { id: CAR, name: 'Car', cover: null },
} as unknown as WorkspaceMaintenance

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 10, 2, 9, 0))
  api.workspaceMaintenance.mockResolvedValue({
    items: [oil],
    next_cursor: null,
    has_more: false,
    spent: null,
  })
  api.places.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.settings.mockResolvedValue({ default_currency: 'EUR' })
  api.markMaintenanceDone.mockResolvedValue({ done: oil, next: null })
  api.maintenanceSummary.mockResolvedValue({ overdue: 3, due_soon: 1, today: '2026-11-02' })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  resetMaintenanceSummary()
  vi.useRealTimers()
  document.body.innerHTML = ''
})

async function open(path: string, role: Role = 'editor') {
  asRole(role)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/maintenance', component: MaintenanceView },
      { path: '/things/:id', component: { template: '<p>thing</p>' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const lastQuery = () => api.workspaceMaintenance.mock.calls.at(-1)?.[0]
const button = (label: string) =>
  [...document.body.querySelectorAll<HTMLElement>('button')].find(
    (node) => node.textContent?.trim() === label && !node.closest('dialog:not([open])'),
  )

it('opens on the address: the overdue ones, counted from the reader’s day', async () => {
  await open('/maintenance?due=overdue')
  expect(lastQuery()).toMatchObject({ view: 'upcoming', due: 'overdue', today: '2026-11-02' })
  expect(document.body.textContent).toContain('overdue 3 days')
  expect(document.body.textContent).toContain('Car')
})

it('asks for what a filter names and keeps it in the address, the search after a pause in typing', async () => {
  await open('/maintenance')
  vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
  vi.setSystemTime(new Date(2026, 10, 2, 9, 0))
  const search = document.body.querySelector<HTMLInputElement>('input[aria-label="Search"]')
  if (!search) throw new Error('no search')
  const asked = api.workspaceMaintenance.mock.calls.length
  for (const text of ['o', 'oi', 'oil']) {
    search.value = text
    search.dispatchEvent(new Event('input'))
    await flushPromises()
  }
  expect(api.workspaceMaintenance).toHaveBeenCalledTimes(asked)
  vi.advanceTimersByTime(250)
  await flushPromises()
  expect(api.workspaceMaintenance).toHaveBeenCalledTimes(asked + 1)
  expect(lastQuery()).toMatchObject({ q: 'oil', view: 'upcoming' })
  expect(router.currentRoute.value.query).toEqual({ q: 'oil' })
})

it('another address of the page reads its filters, as a reload of it would', async () => {
  await open('/maintenance?due=overdue')
  expect(lastQuery()).toMatchObject({ due: 'overdue' })
  await router.push('/maintenance')
  await flushPromises()
  expect(lastQuery()).toMatchObject({ view: 'upcoming', due: 'all' })
  await router.push('/maintenance?view=history&q=oil')
  await flushPromises()
  expect(lastQuery()).toMatchObject({ view: 'history', q: 'oil' })
  expect(document.body.querySelector<HTMLInputElement>('input[aria-label="Search"]')?.value).toBe(
    'oil',
  )
})

it('History asks for done and skipped ones and says what they cost', async () => {
  api.workspaceMaintenance.mockResolvedValue({
    items: [{ ...oil, state: 'done', done_on: '2026-10-31', days_left: null }],
    next_cursor: null,
    has_more: false,
    spent: [{ currency: 'EUR', total: '40.00', entries: 1 }],
  })
  await open('/maintenance?view=history&from=2026-10-01')
  expect(lastQuery()).toMatchObject({ view: 'history', from: '2026-10-01', due: undefined })
  expect(document.body.textContent).toContain('€40 spent')
  // A done one has no quick Done.
  expect(button('Done')).toBeUndefined()
})

it('each Done says which entry it is for', async () => {
  const tyres = { ...oil, id: '019f0000-0000-7000-8000-0000000000d9', title: 'Rotate the tyres' }
  api.workspaceMaintenance.mockResolvedValue({
    items: [oil, tyres],
    next_cursor: null,
    has_more: false,
    spent: null,
  })
  await open('/maintenance')
  const names = [...document.body.querySelectorAll('.ik-row button')]
    .filter((one) => one.textContent?.trim() === 'Done')
    .map((one) => one.getAttribute('aria-label'))
  expect(names).toHaveLength(2)
  expect(names[0]).toContain(oil.title)
  expect(names[1]).toContain('Rotate the tyres')
})

it('a row opens its Thing', async () => {
  await open('/maintenance')
  const row = document.body.querySelector<HTMLAnchorElement>('.ik-row a[href], a.ik-row')
  expect(row?.getAttribute('href')).toBe(`/things/${CAR}`)
  row?.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe(`/things/${CAR}`)
})

it('a row shows its notes on one line under the Thing and the day', async () => {
  api.workspaceMaintenance.mockResolvedValue({
    items: [{ ...oil, notes: 'Use 5W-30\nand a new filter' }],
    next_cursor: null,
    has_more: false,
    spent: null,
  })
  await open('/maintenance')
  const note = document.body.querySelector('.ik-row .t-note-line')
  expect(note?.textContent).toBe('Use 5W-30\nand a new filter')
  // One line, cut short: CSS folds the line break into a space.
  expect(note?.classList.contains('t-line')).toBe(true)
})

it('a row without notes has no notes line', async () => {
  await open('/maintenance')
  expect(document.body.querySelector('.ik-row .t-note-line')).toBeNull()
})

it('Done marks the entry done on the reader’s day and reads the list again', async () => {
  await open('/maintenance')
  button('Done')?.click()
  await flushPromises()
  button('Mark done')?.click()
  await flushPromises()
  expect(api.markMaintenanceDone).toHaveBeenCalledWith(
    CAR,
    oil.id,
    expect.objectContaining({ done_on: '2026-11-02' }),
  )
  expect(api.workspaceMaintenance).toHaveBeenCalledTimes(2)
  expect(router.currentRoute.value.path).toBe('/maintenance')
})

it('Done on a repeating entry says where the next one lands', async () => {
  const series = {
    id: '019f0000-0000-7000-8000-0000000000f1',
    thing_id: CAR,
    title: 'Oil change',
    notes: null,
    cost: null,
    currency: null,
    every: 3,
    unit: 'month',
    anchor: 'done',
    starts_on: '2026-07-30',
    open_id: oil.id,
    created_at: '2026-07-30T10:00:00Z',
    updated_at: '2026-07-30T10:00:00Z',
  }
  api.workspaceMaintenance.mockResolvedValue({
    items: [{ ...oil, series_id: series.id, series }],
    next_cursor: null,
    has_more: false,
    spent: null,
  })
  await open('/maintenance')
  button('Done')?.click()
  await flushPromises()
  expect(document.body.querySelector('dialog[open]')?.textContent).toContain('Next: 2 Feb 2027')
})

it('offers a viewer no Done', async () => {
  await open('/maintenance', 'viewer')
  expect(document.body.textContent).toContain('Oil change')
  expect(button('Done')).toBeUndefined()
})

it('the nav badge is the overdue count, and nothing at none', async () => {
  await refreshMaintenanceSummary()
  // Asked for the reader's calendar day.
  expect(api.maintenanceSummary.mock.calls[0]?.[0]).toBe('2026-11-02')
  expect(maintenanceBadge()).toBe('3')
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-02' })
  await refreshMaintenanceSummary()
  expect(maintenanceBadge()).toBe('')
})

// The view switch badges what wants doing: Upcoming the overdue entries,
// Rules what the unmuted rules find besides; the two make the nav's count.
describe('the view switch’s badges', () => {
  const badges = () =>
    Object.fromEntries(
      [
        ...document.body.querySelectorAll<HTMLElement>(
          '[role="radiogroup"][aria-label="Maintenance view"] [role="radio"]',
        ),
      ].map((radio) => [
        radio.querySelector('.ik-segments__label')?.textContent?.trim(),
        radio.querySelector('.ik-segments__badge')?.textContent?.trim() ?? null,
      ]),
    )

  it('counts Upcoming’s overdue and Rules’ found apart, adding up to the nav badge; History none', async () => {
    api.maintenanceSummary.mockResolvedValue({
      overdue: 2,
      due_soon: 1,
      rule_things: 3,
      today: '2026-11-02',
    })
    await refreshMaintenanceSummary()
    await open('/maintenance')
    expect(badges()).toEqual({ Upcoming: '2', Rules: '3', History: null })
    expect(maintenanceBadge()).toBe('5')
    // Each named for what it is, not heard as a bare figure.
    expect(
      document.body.querySelector('[role="radio"][aria-label="Rules, 3 found"]'),
    ).not.toBeNull()
    expect(
      document.body.querySelector('[role="radio"][aria-label="Upcoming, 2 overdue"]'),
    ).not.toBeNull()
  })

  it('shows the badges whichever view is chosen', async () => {
    api.maintenanceSummary.mockResolvedValue({
      overdue: 1,
      due_soon: 0,
      rule_things: 4,
      today: '2026-11-02',
    })
    await refreshMaintenanceSummary()
    await open('/maintenance?view=history')
    expect(badges()).toEqual({ Upcoming: '1', Rules: '4', History: null })
  })

  it('has no badge where there is nothing', async () => {
    api.maintenanceSummary.mockResolvedValue({
      overdue: 0,
      due_soon: 2,
      rule_things: 1,
      today: '2026-11-02',
    })
    await refreshMaintenanceSummary()
    await open('/maintenance')
    expect(badges()).toEqual({ Upcoming: null, Rules: '1', History: null })
  })

  it('Done reads the count again and the Upcoming badge follows, without a reload', async () => {
    api.maintenanceSummary.mockResolvedValue({
      overdue: 1,
      due_soon: 0,
      rule_things: 0,
      today: '2026-11-02',
    })
    await refreshMaintenanceSummary()
    await open('/maintenance')
    expect(badges().Upcoming).toBe('1')
    api.maintenanceSummary.mockResolvedValue({
      overdue: 0,
      due_soon: 0,
      rule_things: 0,
      today: '2026-11-02',
    })
    button('Done')?.click()
    await flushPromises()
    button('Mark done')?.click()
    await flushPromises()
    expect(api.markMaintenanceDone).toHaveBeenCalled()
    expect(badges()).toEqual({ Upcoming: null, Rules: null, History: null })
    expect(maintenanceBadge()).toBe('')
  })
})

describe('when nothing is found', () => {
  const none = { items: [], next_cursor: null, has_more: false, spent: null }
  const emptyText = () => document.body.querySelector('.ik-empty-state')?.textContent ?? ''

  it('says nothing is due when the page shows everything', async () => {
    api.workspaceMaintenance.mockResolvedValue(none)
    await open('/maintenance')
    expect(emptyText()).toContain('Nothing is due')
  })

  it('says nothing matches, not that nothing is due, for a search or a filter', async () => {
    api.workspaceMaintenance.mockResolvedValue(none)
    await open('/maintenance?q=zzzzz')
    expect(emptyText()).toContain('Nothing matches')
    expect(emptyText()).not.toContain('Nothing is due')

    wrapper?.unmount()
    await open('/maintenance?view=history&tag=lab')
    expect(emptyText()).toContain('Nothing matches')
    expect(emptyText()).not.toContain('Nothing done yet')
  })
})

describe('the line under the title', () => {
  const subtitle = () =>
    document.body.querySelector('.ik-page-header__description')?.textContent?.trim() ?? ''
  const upcoming = (matching: number, overdue: number, total: number) => ({
    items: [oil],
    next_cursor: null,
    has_more: false,
    spent: null,
    scheduled: { matching, overdue, total },
  })

  it('counts what Upcoming lists over every page, the overdue part only when some are', async () => {
    api.workspaceMaintenance.mockResolvedValue({ ...upcoming(73, 4, 73), has_more: true })
    await open('/maintenance')
    expect(subtitle()).toBe('73 scheduled · 4 overdue')

    wrapper?.unmount()
    api.workspaceMaintenance.mockResolvedValue(upcoming(2, 0, 2))
    await open('/maintenance')
    expect(subtitle()).toBe('2 scheduled')

    wrapper?.unmount()
    api.workspaceMaintenance.mockResolvedValue({ ...upcoming(0, 0, 0), items: [] })
    await open('/maintenance')
    expect(subtitle()).toBe('Nothing scheduled')
  })

  it('under a search or a filter, says how many of all are shown', async () => {
    api.workspaceMaintenance.mockResolvedValue(upcoming(2, 1, 5))
    await open('/maintenance?q=oil')
    expect(subtitle()).toBe('2 of 5 scheduled · 1 overdue')

    wrapper?.unmount()
    api.workspaceMaintenance.mockResolvedValue({ ...upcoming(0, 0, 5), items: [] })
    await open('/maintenance?tag=lab')
    expect(subtitle()).toBe('0 of 5 scheduled')
  })

  it('is blank while its view’s first page loads, not the other view’s words', async () => {
    let answer: (page: unknown) => void = () => {}
    api.workspaceMaintenance.mockImplementation(
      (query: { view: string }) =>
        new Promise((resolve) => {
          if (query.view === 'history')
            resolve({
              ...upcoming(0, 0, 0),
              scheduled: null,
              spent: [{ currency: 'EUR', total: '40.00', entries: 1 }],
            })
          else answer = resolve
        }),
    )
    await open('/maintenance')
    expect(subtitle()).toBe('')
    answer(upcoming(3, 1, 3))
    await flushPromises()
    expect(subtitle()).toBe('3 scheduled · 1 overdue')

    await router.push('/maintenance?view=history')
    await flushPromises()
    expect(subtitle()).toBe('€40 spent')
    await router.push('/maintenance')
    await flushPromises()
    expect(subtitle()).toBe('')
    answer(upcoming(3, 1, 3))
    await flushPromises()
    expect(subtitle()).toBe('3 scheduled · 1 overdue')
  })
})
