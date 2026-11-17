// The "What it cost" card's hint counts the owned Things its totals add up:
// those with a price, not every owned thing ("199 owned things" read as the
// whole collection when 412 were owned).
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

const board = (paid: { currency: string; total: string; things: number }[]) => ({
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
  paid_by_currency: paid,
})

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function costHint() {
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
  return card?.querySelector('.ik-card__header')?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
}

describe('the What it cost card', () => {
  it('counts the things with a price, across the currencies', async () => {
    api.places.mockResolvedValue({ items: [] })
    api.dashboard.mockResolvedValue(
      board([
        { currency: 'EUR', total: '15230.00', things: 150 },
        { currency: 'UAH', total: '48000.00', things: 49 },
      ]),
    )
    const hint = await costHint()
    expect(hint).toContain('199 things with a price')
    expect(hint).not.toContain('owned things')
  })

  it('says one thing in the singular', async () => {
    api.places.mockResolvedValue({ items: [] })
    api.dashboard.mockResolvedValue(board([{ currency: 'EUR', total: '80.00', things: 1 }]))
    expect(await costHint()).toContain('1 thing with a price')
  })
})
