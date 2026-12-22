// The dashboard's "Maintenance due": planned entries due within 30 days or
// overdue, each with its Thing, day and cost; overdue ones say so in red,
// counted on the browser's calendar like the Thing page; the header counts
// every overdue one, not only those named, on that same calendar; more than it names are counted
// below; nothing due, no card.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Dashboard, ThingSummary } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  markMaintenanceDone: vi.fn(),
  maintenance: vi.fn(),
  maintenanceSummary: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { useDateTimePreferences } from '@inator3000/ui-kit/v2'
import { workspaceStore } from '../../src/api/client'
import DashboardView from '../../src/views/dashboard/DashboardView.vue'
import { builtin, cardsBody, dashboardsBody } from './dashboard-support'
import { asRole } from './workspace-role'

const boiler = {
  id: '019f0000-0000-7000-8000-0000000000b1',
  name: 'Газовий котел',
  cover: null,
} as unknown as ThingSummary

function board(
  due: Dashboard['maintenance_due'],
  count = due.length,
  overdue = due.filter((item) => item.days_left < 0).length,
): Dashboard {
  return {
    things: 1,
    status_counts: { owned: 1, wanted: 0, gone: 0 },
    places: 0,
    top_level_places: 0,
    added_last_7_days: 1,
    recently_added: [],
    warranties_ending: [],
    maintenance_due: due,
    maintenance_due_count: count,
    maintenance_overdue_count: overdue,
    needs_attention_count: 0,
    needs_attention: [],
    classes: [],
    paid_by_currency: [],
  }
}

const entry = (title: string, days: number, scheduled: string, cost: string | null = null) => ({
  id: `019f0000-0000-7000-8000-0000000000e${days + 5}`,
  title,
  scheduled_on: scheduled,
  cost,
  currency: cost ? 'UAH' : null,
  days_left: days,
  thing: boiler,
})

/** The Thing's own list, as `GET /things/{id}/maintenance` gives it. */
const ownList = (items: ReturnType<typeof entry>[], extra: Record<string, unknown> = {}) => ({
  items: items.map((item) => ({
    ...item,
    thing_id: boiler.id,
    notes: null,
    done_on: null,
    skipped_on: null,
    state: 'planned',
    series_id: null,
    ...extra,
  })),
  series: [],
  spent: [],
  limit: 500,
})

/**
 * The board, and Home's Warranties ending and Maintenance due of the same
 * entries, as of the day the page asks for (`today`, the browser's).
 */
function serve(make: (today: string | null) => Dashboard) {
  api.dashboard.mockImplementation(async (today: string | null) => make(today))
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockImplementation(
    async (_id: string, init: { query?: { today?: string } } = {}) => {
      const summary = make(init.query?.today ?? null)
      return cardsBody([
        builtin('warranties_ending'),
        builtin('maintenance_due', false, {
          things: summary.maintenance_due_count,
          due: summary.maintenance_due_count,
          overdue: summary.maintenance_overdue_count,
          entries: summary.maintenance_due,
        }),
      ])
    },
  )
}

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  // 01:30 on 3 Nov in the browser: the server's UTC day may still be 2 Nov.
  vi.setSystemTime(new Date(2026, 10, 3, 1, 30))
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function pageText() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    {
      template: '<router-view />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return document.body.textContent?.replace(/\s+/g, ' ') ?? ''
}

it('names each due entry with its thing, day and cost', async () => {
  serve(() =>
    board(
      [
        // The server's days_left (UTC), a day behind the browser's calendar.
        entry('Чистка пальника', -3, '2026-10-30', '1800.00'),
        entry('Annual service', 1, '2026-11-03'),
        entry('Filter', 5, '2026-11-07'),
      ],
      5,
    ),
  )

  const text = await pageText()

  expect(text).toContain('Maintenance due')
  expect(text).toContain('1 overdue')
  expect(text).toContain('Чистка пальника')
  expect(text).toContain('Газовий котел')
  expect(text).toContain('30 Oct 2026 · ₴1,800')
  expect(text).toContain('overdue 4 days')
  expect(text).toContain('today')
  expect(text).toContain('in 4 days')
  expect(text).toContain('2 more due')
})

it('counts every overdue entry in the header, not only those it names', async () => {
  serve(() => board([entry('Oldest', -10, '2026-10-24'), entry('Next', -9, '2026-10-25')], 12, 10))

  const text = await pageText()

  expect(text).toContain('10 overdue')
  expect(text).toContain('10 more due')
})

it('counts overdue in the header on the same calendar as the chips', async () => {
  // 00:30 on 3 Nov in the browser (UTC+2): 22:30 on 2 Nov on the server's UTC
  // clock. The server counts from the day it is asked for, else its own.
  vi.setSystemTime(new Date(2026, 10, 3, 0, 30))
  serve((today) => board([entry('Чистка пальника', today === '2026-11-03' ? -1 : 0, '2026-11-02')]))

  const text = await pageText()

  expect(text).toContain('1 overdue')
  expect(text).toContain('overdue 1 day')
})

it("asks for the day that is today on the account's zone's clock", async () => {
  // 00:30 on 3 Nov in the browser (Kyiv), 22:30 on 2 Nov in the zone the account chose.
  vi.setSystemTime(new Date(2026, 10, 3, 0, 30))
  const { timeZone } = useDateTimePreferences()
  timeZone.value = 'UTC'
  try {
    serve(() => board([]))
    await pageText()
    expect(api.dashboard).toHaveBeenCalledWith('2026-11-02')
    expect(api.dashboardCards).toHaveBeenCalledWith(expect.anything(), {
      query: { today: '2026-11-02' },
    })
  } finally {
    timeZone.value = null
  }
})

it('shows no card when nothing is due', async () => {
  serve(() => board([]))

  await pageText()
  const cards = [...document.body.querySelectorAll('.ik-card')].map((card) => card.textContent)
  expect(cards.some((text) => text?.includes('Warranties ending'))).toBe(true)
  expect(cards.some((text) => text?.includes('Maintenance due'))).toBe(false)
})

const visible = (label: string) =>
  [...document.body.querySelectorAll<HTMLElement>('button, a[href]')].filter(
    (node) =>
      !node.closest('dialog:not([open])') &&
      (node.textContent?.trim() || node.getAttribute('aria-label')) === label,
  )

it('links to the overdue ones on the Maintenance page', async () => {
  serve(() => board([entry('Late', -2, '2026-11-01')]))
  await pageText()
  const [link] = visible('All maintenance')
  expect(link?.getAttribute('href')).toBe('/maintenance?due=overdue')
})

it('marks a due entry done from its row, keeping its notes, and reads the board again', async () => {
  asRole('editor')
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-03' })
  api.markMaintenanceDone.mockResolvedValue({ done: {}, next: null })
  const late = entry('Чистка пальника', -3, '2026-10-30', '1800.00')
  serve(() => board([late]))
  api.maintenance.mockResolvedValue(ownList([late], { notes: 'Майстер Олег, 067…' }))
  await pageText()
  const asked = api.dashboard.mock.calls.length

  visible('Done')[0]?.click()
  await flushPromises()
  visible('Mark done')[0]?.click()
  await flushPromises()

  expect(api.markMaintenanceDone).toHaveBeenCalledWith(boiler.id, late.id, {
    done_on: '2026-11-03',
    notes: 'Майстер Олег, 067…',
    cost: '1800.00',
    currency: 'UAH',
  })
  expect(api.dashboard.mock.calls.length).toBeGreaterThan(asked)
  expect(api.maintenanceSummary).toHaveBeenCalled()
})

it('opens no form when the entry cannot be read, so nothing it holds is lost', async () => {
  asRole('editor')
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  const late = entry('Чистка пальника', -3, '2026-10-30', '1800.00')
  serve(() => board([late]))
  api.maintenance.mockRejectedValue(new Error('offline'))
  await pageText()

  visible('Done')[0]?.click()
  await flushPromises()

  expect(document.body.querySelector('dialog[open]')).toBeNull()
  expect(api.markMaintenanceDone).not.toHaveBeenCalled()
})

it('an entry done elsewhere opens no form, and the board reads again', async () => {
  asRole('editor')
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  const late = entry('Чистка пальника', -3, '2026-10-30', '1800.00')
  serve(() => board([late]))
  api.maintenance.mockResolvedValue(ownList([late], { state: 'done', done_on: '2026-11-02' }))
  await pageText()
  const asked = api.dashboard.mock.calls.length

  visible('Done')[0]?.click()
  await flushPromises()

  expect(document.body.querySelector('dialog[open]')).toBeNull()
  expect(api.dashboard.mock.calls.length).toBeGreaterThan(asked)
})

it('each Done says which entry it is for', async () => {
  asRole('editor')
  serve(() => board([entry('Descale', 0, '2026-11-03'), entry('Oil', 2, '2026-11-05')]))
  await pageText()
  const names = visible('Done').map((one) => one.getAttribute('aria-label') ?? '')
  expect(names).toHaveLength(2)
  expect(names[0]).toContain('Descale')
  expect(names[1]).toContain('Oil')
})

it('the latest Done wins when the first one’s entry arrives late', async () => {
  asRole('editor')
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-03' })
  api.markMaintenanceDone.mockResolvedValue({ done: {}, next: null })
  const first = entry('Чистка пальника', -3, '2026-10-30')
  const second = entry('Тиск у системі', -2, '2026-10-31')
  serve(() => board([first, second]))
  let releaseFirst: (value: unknown) => void = () => {}
  api.maintenance
    .mockImplementationOnce(() => new Promise((resolve) => (releaseFirst = resolve)))
    .mockResolvedValueOnce(ownList([first, second]))
  await pageText()

  const [doneFirst, doneSecond] = visible('Done')
  doneFirst?.click()
  await flushPromises()
  doneSecond?.click()
  await flushPromises()
  releaseFirst(ownList([first, second]))
  await flushPromises()
  visible('Mark done')[0]?.click()
  await flushPromises()

  expect(api.markMaintenanceDone).toHaveBeenCalledTimes(1)
  expect(api.markMaintenanceDone.mock.calls[0]?.[1]).toBe(second.id)
})

it('Done on a repeating entry says where the next one lands', async () => {
  asRole('editor')
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-03' })
  const late = entry('Чистка пальника', -3, '2026-10-30', '1800.00')
  const seriesId = '019f0000-0000-7000-8000-0000000000f1'
  serve(() => board([late]))
  api.maintenance.mockResolvedValue({
    items: [
      {
        ...late,
        thing_id: boiler.id,
        notes: null,
        done_on: null,
        skipped_on: null,
        state: 'planned',
        series_id: seriesId,
      },
    ],
    series: [
      {
        id: seriesId,
        thing_id: boiler.id,
        title: late.title,
        notes: null,
        cost: null,
        currency: null,
        every: 1,
        unit: 'year',
        anchor: 'done',
        starts_on: '2025-10-30',
        open_id: late.id,
      },
    ],
    spent: [],
    limit: 500,
  })
  await pageText()

  visible('Done')[0]?.click()
  await flushPromises()

  expect(api.maintenance).toHaveBeenCalledWith(boiler.id)
  expect(document.body.querySelector('dialog[open]')?.textContent).toContain('Next: 3 Nov 2027')
})

it('offers a viewer no Done', async () => {
  asRole('viewer')
  serve(() => board([entry('Late', -2, '2026-11-01')]))
  await pageText()
  expect(document.body.textContent).toContain('Late')
  expect(visible('Done')).toEqual([])
})
