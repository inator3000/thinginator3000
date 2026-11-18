// "What it cost", a sum of the owned Things' prices, says how many of them
// its totals add up: those with a price, of every owned thing ("199 owned
// things" read as the whole collection when 412 were owned).
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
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

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const board = {
  things: 412,
  status_counts: { owned: 412, wanted: 0, gone: 0 },
  places: 0,
  top_level_places: 0,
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
}

function paid(lines: { currency: string; amount: string; things: number }[]) {
  api.dashboard.mockResolvedValue(board)
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      builtin('paid', false, {
        things: 412,
        valued: lines.reduce((sum, line) => sum + line.things, 0),
        lines,
      }),
    ]),
  )
}

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function costText() {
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
  const card = [...document.querySelectorAll('.ik-card')].find((el) =>
    el.textContent?.includes('What it cost'),
  )
  return card?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
}

describe('the What it cost card', () => {
  it('counts the things with a price, across the currencies', async () => {
    paid([
      { currency: 'EUR', amount: '15230.00', things: 150 },
      { currency: 'UAH', amount: '48000.00', things: 49 },
    ])
    const text = await costText()
    expect(text).toContain('of 412 things · 213 without a price')
    expect(text).toContain('One per currency: prices are never converted.')
    expect(text).not.toContain('owned things')
  })

  it('says one thing in the singular', async () => {
    paid([{ currency: 'EUR', amount: '80.00', things: 1 }])
    expect(await costText()).toContain('of 412 things · 411 without a price')
  })
})
