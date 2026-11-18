// A workspace that holds places but no things yet: the dashboard counts the
// places as places (not as things) and shows them, not the "No things yet"
// welcome meant for an empty workspace.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingSummary } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const board = (things: number, places: number) => ({
  things,
  status_counts: { owned: things, wanted: 0, gone: 0 },
  places,
  top_level_places: places,
  added_last_7_days: things,
  recently_added: [],
  warranties_ending: [],
  maintenance_due: [],
  maintenance_due_count: 0,
  maintenance_overdue_count: 0,
  needs_attention_count: 0,
  needs_attention: [],
  classes: [],
  paid_by_currency: [],
})

const place = (id: string, name: string) => ({
  thing: {
    id: `019f0000-0000-7000-8000-0000000000${id}`,
    name,
    is_place: true,
    path: [],
    cover: null,
  } as unknown as ThingSummary,
  preview: [],
  descendants: 0,
})

/** Home's Counts, Recently added (of no thing) and Places, of these places. */
function home(places: ReturnType<typeof place>[]) {
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      countsGroup({ things: 0, places: places.length, wanted: 0, gone: 0, top: places.length }),
      builtin('recently_added'),
      builtin('places', false, { things: places.length, rows: places }),
    ]),
  )
}

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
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
      template: '<router-view />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return document.body.textContent?.replace(/\s+/g, ' ') ?? ''
}

describe('dashboard with places only', () => {
  it('shows the places, not the empty-workspace welcome', async () => {
    api.dashboard.mockResolvedValue(board(0, 2))
    home([place('01', 'Garage'), place('02', 'Office')])

    const text = await pageText()

    expect(text).not.toContain('No things yet')
    expect(text).toContain('Its search finds nothing yet.')
    expect(text).toContain('Garage')
    // Beside its title, how many top-level places it lists.
    const places = document.querySelector('[data-card="places"] .ik-card__header')
    expect(places?.textContent?.replace(/\s+/g, ' ')).toContain('2 top level')
  })

  it('welcomes an empty workspace', async () => {
    api.dashboard.mockResolvedValue(board(0, 0))
    home([])

    expect(await pageText()).toContain('No things yet')
  })
})
