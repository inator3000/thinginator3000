// The dashboard's page strip with many pages: on a phone (390) the tabs
// scroll sideways inside the strip while the page itself stays as wide as
// the screen, and in Customize Add page and the open page's actions stay on
// it. Measured in Chromium with the kit's stylesheet and the page's own.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import type { DashboardPage } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup } from '../components/dashboard-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  rememberDashboard: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const PAGES: DashboardPage[] = [
  ['home', 'Home', 'shared'],
  ['garage', 'Garage and workshop', 'shared'],
  ['kitchen', 'Kitchen', 'shared'],
  ['servers', 'Servers and network', 'shared'],
  ['mine', 'My collection', 'personal'],
  ['wishlist', 'Wishlist', 'personal'],
].map(([id, name, scope]) => ({ id, name, scope, can_edit: true }) as DashboardPage)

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

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

async function open() {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue({ dashboards: PAGES, last_id: null, can_add_shared: true })
  api.dashboardCards.mockResolvedValue(
    cardsBody([countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }), builtin('places')]),
  )
  api.rememberDashboard.mockResolvedValue(undefined)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  await settle()
}

describe('the page strip with six pages', () => {
  for (const [width, height] of [
    [390, 844],
    [1280, 900],
  ] as const) {
    it(`keeps the page as wide as the screen at ${width}, in Customize too`, async () => {
      await page.viewport(width, height)
      await open()
      const list = document.querySelector<HTMLElement>('[role="tablist"]')
      expect(list?.querySelectorAll('[role="tab"]')).toHaveLength(PAGES.length)
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
      // On a phone the tabs scroll inside the strip.
      if (width === 390) expect(list?.scrollWidth ?? 0).toBeGreaterThan(list?.clientWidth ?? 0)
      document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
      await flushPromises()
      await settle()
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
      for (const label of ['Add page', 'Home: page actions']) {
        const tool = [...document.querySelectorAll('button[aria-haspopup="menu"]')].find(
          (el) => (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
        )
        const at = tool?.getBoundingClientRect()
        expect(at, label).toBeDefined()
        expect(at?.width ?? 0, label).toBeGreaterThan(0)
        expect(at?.left ?? -1, label).toBeGreaterThanOrEqual(0)
        expect(at?.right ?? Infinity, label).toBeLessThanOrEqual(window.innerWidth)
      }
    })
  }
})
