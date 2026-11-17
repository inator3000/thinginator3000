// In Customize every card's title stays readable beside its tools: on a phone
// (390) the tools once squeezed "Consumables" and "Spending" to "Co…" and
// "Spe…" (Misaka). Where they do not fit on one line they move to a second
// one, and no tool leaves its card. Measured in Chromium with the kit's
// stylesheet and the page's own.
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
import {
  BUILTIN_KEYS,
  builtin,
  cardsBody,
  countsGroup,
  dashboardsBody,
} from '../components/dashboard-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  lists: vi.fn(),
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

function query(key: string, title: string, column: 'wide' | 'narrow'): DashboardCard {
  return {
    key,
    id: key,
    kind: 'query',
    query: 'tag:consumable',
    aggregate: 'count',
    field: null,
    title,
    column,
    span: 'column',
    click_through: true,
    hidden: false,
    result: { things: 4 },
  }
}

const CARDS = [
  countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }),
  query('consumables', 'Consumables', 'wide'),
  query('spending', 'Spending', 'narrow'),
  ...BUILTIN_KEYS.filter((key) => key !== 'maintenance_due').map((key) => builtin(key)),
]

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

async function customize() {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(cardsBody(CARDS))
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
  document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
  await flushPromises()
  await settle()
}

describe('a card title in Customize', () => {
  for (const [width, height] of [
    [390, 844],
    [1280, 900],
  ] as const) {
    it(`is shown whole beside its tools at ${width}`, async () => {
      await page.viewport(width, height)
      await customize()
      const slots = [...document.querySelectorAll<HTMLElement>('.t-dash-slot--editing')]
      expect(slots).toHaveLength(CARDS.length)
      const cut = slots
        .map((slot) => slot.querySelector<HTMLElement>('.t-dash-slot__title'))
        .filter((title) => title && title.scrollWidth > title.clientWidth)
        .map((title) => title?.textContent)
      expect(cut).toEqual([])
      let wrapped = 0
      for (const slot of slots) {
        const box = slot.getBoundingClientRect()
        // Tools on a line of their own end at the bar's right edge, not under the handle.
        const bar = slot.querySelector('.t-dash-slot__bar')?.getBoundingClientRect()
        const title = slot.querySelector('.t-dash-slot__title')?.getBoundingClientRect()
        const tools = slot.querySelector('.t-dash-slot__tools')?.getBoundingClientRect()
        if (bar && title && tools && tools.top >= title.bottom) {
          wrapped += 1
          const last = [...slot.querySelectorAll('.t-dash-slot__tools [data-control]')].at(-1)
          expect(last?.getBoundingClientRect().right ?? 0).toBeGreaterThanOrEqual(bar.right - 2)
        }
        for (const tool of slot.querySelectorAll('[data-control]')) {
          const at = tool.getBoundingClientRect()
          expect(
            at.right,
            `${slot.dataset.card} ${tool.getAttribute('data-control')}`,
          ).toBeLessThanOrEqual(box.right + 0.5)
        }
      }
      // On a phone every bar wraps; on a desktop the narrow column's do.
      expect(wrapped).toBeGreaterThan(0)
      for (const name of ['Consumables', 'Spending']) {
        const title = [...document.querySelectorAll<HTMLElement>('.t-dash-slot__title')].find(
          (el) => el.textContent === name,
        )
        expect(title?.getBoundingClientRect().width ?? 0).toBeGreaterThanOrEqual(
          title?.scrollWidth ?? 1,
        )
      }
    })
  }
})
