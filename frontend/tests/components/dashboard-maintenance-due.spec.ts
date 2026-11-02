// The dashboard's "Maintenance due": planned entries due within 30 days or
// overdue, each with its Thing, day and cost; overdue ones say so in red,
// counted on the browser's calendar like the Thing page; the header counts
// every overdue one, not only those named, on that same calendar; more than it names are counted
// below; nothing due, no card.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Dashboard, ThingSummary } from '../../src/api/contracts'

const api = vi.hoisted(() => ({ dashboard: vi.fn(), places: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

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
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return document.body.textContent?.replace(/\s+/g, ' ') ?? ''
}

it('names each due entry with its thing, day and cost', async () => {
  api.places.mockResolvedValue({ items: [] })
  api.dashboard.mockResolvedValue(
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
  expect(text).toContain('30 Oct 2026 · ₴1,800 · Газовий котел')
  expect(text).toContain('overdue 4 days')
  expect(text).toContain('today')
  expect(text).toContain('in 4 days')
  expect(text).toContain('2 more due')
  const overdueChip = [...document.body.querySelectorAll('.inator-tone-chip')].find((chip) =>
    chip.textContent?.includes('overdue 4 days'),
  )
  expect(overdueChip?.className).toContain('inator-tone-chip--danger')
})

it('counts every overdue entry in the header, not only those it names', async () => {
  api.places.mockResolvedValue({ items: [] })
  api.dashboard.mockResolvedValue(
    board([entry('Oldest', -10, '2026-10-24'), entry('Next', -9, '2026-10-25')], 12, 10),
  )

  const text = await pageText()

  expect(text).toContain('10 overdue')
  expect(text).toContain('10 more due')
})

it('counts overdue in the header on the same calendar as the chips', async () => {
  // 00:30 on 3 Nov in the browser (UTC+2): 22:30 on 2 Nov on the server's UTC
  // clock. The server counts from the day it is asked for, else its own.
  vi.setSystemTime(new Date(2026, 10, 3, 0, 30))
  api.places.mockResolvedValue({ items: [] })
  api.dashboard.mockImplementation(async (today: string | null) =>
    board([entry('Чистка пальника', today === '2026-11-03' ? -1 : 0, '2026-11-02')]),
  )

  const text = await pageText()

  expect(text).toContain('1 overdue')
  expect(text).toContain('overdue 1 day')
})

it('shows no card when nothing is due', async () => {
  api.places.mockResolvedValue({ items: [] })
  api.dashboard.mockResolvedValue(board([]))

  const text = await pageText()

  expect(text).toContain('Warranties ending')
  expect(text).not.toContain('Maintenance due')
})
