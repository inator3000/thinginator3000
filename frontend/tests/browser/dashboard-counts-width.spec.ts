// The counts take the dashboard's whole row, and Customize shows them as wide
// as the page does: across both columns on a desktop (1280), the screen's
// width on a phone (390). Customize once put them in the main column, two
// thirds as wide as on the page (Misaka). Measured in Chromium with the
// kit's stylesheet and the page's own.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import type { DashboardCard } from '../../src/api/contracts'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboardCards: vi.fn(),
  lists: vi.fn(),
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const CARDS = [
  'counts',
  'recently_added',
  'places',
  'paid',
  'warranties_ending',
  'needs_attention',
  'classes',
].map((key) => ({ key, kind: 'builtin', builtin_key: key, hidden: false }) as DashboardCard)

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
  paid_by_currency: [{ currency: 'EUR', total: '120.00', things: 1 }],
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
  api.dashboardCards.mockResolvedValue({ cards: CARDS, can_edit: true })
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

/** The counts' width and the row's: the columns' grid, the page's content width. */
function widths() {
  const width = (selector: string) => {
    const el = document.querySelector(selector)
    if (!el) throw new Error(`no ${selector}`)
    return el.getBoundingClientRect().width
  }
  return { counts: width('[data-card="counts"]'), row: width('.t-cols') }
}

describe('the counts on the dashboard', () => {
  for (const [width, height] of [
    [1280, 900],
    [390, 844],
  ] as const) {
    it(`take the whole row at ${width}, in Customize as on the page`, async () => {
      await page.viewport(width, height)
      await open()
      const normal = widths()
      expect(normal.counts).toBeCloseTo(normal.row, 1)

      const customize = document.querySelector<HTMLButtonElement>(
        'button[aria-label="Customize dashboard"]',
      )
      customize?.click()
      await flushPromises()
      await settle()
      const editing = widths()
      expect(editing.counts).toBeCloseTo(editing.row, 1)
      expect(editing.row).toBeCloseTo(normal.row, 1)
    })
  }
})
