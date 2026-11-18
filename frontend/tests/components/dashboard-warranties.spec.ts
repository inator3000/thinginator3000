// The dashboard's "Warranties ending", a card of the warranty format: the
// server finds its search's Things and says which "Warranty ends soon" the
// workspace has (30 days unless changed); the page colours each chip amber
// within it, green further out, grey once ended, and counts the ended ones.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Dashboard, ThingSummary } from '../../src/api/contracts'
import { builtin, cardsBody, dashboardsBody } from './dashboard-support'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { useSettingsStore } from '../../src/stores/settings'
import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const thing = (name: string, warranty_until: string) =>
  ({
    id: `019f0000-0000-7000-8000-${name.padStart(12, '0')}`,
    name,
    cover: null,
    warranty_until,
  }) as unknown as ThingSummary

const board: Dashboard = {
  // A workspace with Things in it: an empty one shows its own welcome instead.
  things: 5,
  status_counts: { owned: 5, wanted: 0, gone: 0 },
  places: 0,
  top_level_places: 0,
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

/** The page's cards: Warranties ending, of these Things, in a workspace that says `soonDays`. */
function shown(things: ThingSummary[], soonDays = 30) {
  return cardsBody([
    builtin('warranties_ending', false, {
      things: things.length,
      rows: things.map((one) => ({ thing: one })),
      soon_days: soonDays,
    }),
  ])
}

// 13 Nov 2026: 30 days ahead is 13 Dec, 31 is 14 Dec, 3 days ago is 10 Nov.
const ending = [
  thing('ended3', '2026-11-10'),
  thing('in30', '2026-12-13'),
  thing('in31', '2026-12-14'),
  thing('in40', '2026-12-23'),
]

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 10, 13, 12))
  api.dashboard.mockResolvedValue(board)
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(shown(ending))
})

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  const pinia = createPinia()
  setActivePinia(pinia)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, pinia] } },
  )
  await flushPromises()
}

function card(): HTMLElement {
  const found = [...document.body.querySelectorAll<HTMLElement>('.ik-card')].find((one) =>
    one.textContent?.includes('Warranties ending'),
  )
  if (!found) throw new Error('no Warranties ending card')
  return found
}

/** Each row's Thing and its chip's tone, in the card's order. */
function chips(): [string, string][] {
  return [...card().querySelectorAll<HTMLElement>('.ik-chip')].map((chip) => {
    const tone = [...chip.classList].find((name) =>
      /^ik-chip--(success|warning|neutral)$/.test(name),
    )
    const row = chip.closest('.ik-row, [role="button"], li') ?? chip.parentElement
    const name = ['ended3', 'in30', 'in31', 'in40'].find((one) => row?.textContent?.includes(one))
    return [name ?? '?', tone?.replace('ik-chip--', '') ?? '?']
  })
}

it('is amber 30 days ahead and green from 31 in a workspace that keeps the defaults', async () => {
  await open()

  expect(chips()).toEqual([
    ['ended3', 'neutral'],
    ['in30', 'warning'],
    ['in31', 'success'],
    ['in40', 'success'],
  ])
  expect(card().textContent).toContain('1 expired')
})

it('follows the workspace’s own "Warranty ends soon"', async () => {
  api.dashboardCards.mockResolvedValue(shown([thing('in40', '2026-12-23')], 45))
  await open()

  expect(chips()).toEqual([['in40', 'warning']])
  expect(card().textContent).not.toContain('expired')
})

it('says its search finds nothing when it does', async () => {
  api.dashboardCards.mockResolvedValue(shown([], 14))
  await open()

  expect(card().textContent).toContain('Its search finds nothing yet.')
})

it('asks again when Settings changes the windows over it: 0 days drops the ended ones', async () => {
  await open()
  expect(chips().map(([name]) => name)).toContain('ended3')
  api.dashboardCards.mockResolvedValue(shown(ending.filter((one) => one.name !== 'ended3')))
  useSettingsStore().adoptWarrantyWindows(30, 0)
  await flushPromises()
  expect(api.dashboardCards).toHaveBeenCalledTimes(2)
  expect(chips().map(([name]) => name)).not.toContain('ended3')
})

it('opens its search in the workspace’s window the server says it lists', async () => {
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      builtin('warranties_ending', false, {
        things: 1,
        rows: [{ thing: thing('in30', '2026-12-13') }],
        soon_days: 30,
        window: 'warranty:-7d..+30d',
      }),
    ]),
  )
  await open()

  const link = card().querySelector<HTMLAnchorElement>('a[aria-label="Open Warranties ending"]')
  const href = new URL(link?.getAttribute('href') ?? '', 'https://app.example.test')
  expect(href.pathname).toBe('/things')
  expect(href.searchParams.get('q')).toBe('status:owned sort:warranty warranty:-7d..+30d')
})
