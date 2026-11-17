// The dashboard's count tiles (the Counts group) are links: each opens its
// own search on the Things page (Things, Places, Wanted and Gone), each
// reachable with Tab and opened with Enter as any link.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  places: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'
import { BUILTIN_KEYS, builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'

const board = () => ({
  things: 7,
  status_counts: { owned: 7, wanted: 2, gone: 1 },
  places: 1,
  top_level_places: 1,
  added_last_7_days: 0,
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

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open() {
  api.dashboard.mockResolvedValue(board())
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      countsGroup({ things: 7, places: 1, wanted: 2, gone: 1 }),
      ...BUILTIN_KEYS.map((key) => builtin(key)),
    ]),
  )
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return router
}

/** The tile whose label says `label`: the link it is, or null. */
function tile(label: string): HTMLAnchorElement | null {
  const card = [...document.querySelectorAll<HTMLElement>('.ik-metric')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  return card?.closest('a') ?? null
}

describe('dashboard count tiles', () => {
  it('link Things, Places, Wanted and Gone to what they count', async () => {
    const router = await open()
    // The counts leave the places out (they have a tile of their own); so do the lists they open.
    expect(tile('Things')?.getAttribute('href')).toBe('/things?q=-is:place')
    expect(tile('Places')?.getAttribute('href')).toBe('/things?q=is:place')
    expect(tile('Wanted')?.getAttribute('href')).toBe('/things?q=status:wanted+-is:place')
    expect(tile('Gone')?.getAttribute('href')).toBe('/things?q=status:gone+-is:place')

    tile('Wanted')?.click()
    await flushPromises()
    expect(router.currentRoute.value.query.q).toBe('status:wanted -is:place')
  })
})
