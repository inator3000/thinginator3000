// A Photo tiles card shows as many tiles as its How many: the server sends
// that many and every one of them shows. Once the card hid what did not make
// whole rows of the built-in Recently added's ten, so a card of 15 showed 8
// in the wide column at 1280 (Misaka). In the wide and the narrow column and
// across the row at 1280, and on a phone (390), the tiles lie in a grid of
// equal columns inside the card, none on another, the last row short.
// Measured in Chromium with the kit's stylesheet and the page's own.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import type { DashboardCard, ThingSummary } from '../../src/api/contracts'
import { builtin, cardsBody, dashboardsBody } from '../components/dashboard-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  lists: vi.fn(),
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const thing = (n: number): ThingSummary =>
  ({
    id: `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`,
    parent_id: null,
    name: `Thing ${n}`,
    asset_id: null,
    asset_label: `000-${String(300 - n)}`,
    is_place: false,
    status: 'wanted',
    quantity: 1,
    manufacturer: null,
    model: null,
    tags: [],
    path: [],
    children_count: 0,
    descendants_count: 0,
    cover: null,
    created_at: '2026-11-17T10:00:00Z',
  }) as unknown as ThingSummary

const board = {
  things: 20,
  status_counts: { owned: 0, wanted: 20, gone: 0 },
  places: 0,
  top_level_places: 0,
  added_last_7_days: 20,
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

/** Recently added with How many `n`, and the `n` Things the server sends for it. */
const recent = (n: number, place: Partial<DashboardCard>): DashboardCard => ({
  ...builtin('recently_added', false, {
    things: 20,
    rows: Array.from({ length: n }, (_, at) => ({ thing: thing(at + 1) })),
  }),
  top_n: n,
  ...place,
})

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

async function open(cards: DashboardCard[]) {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(cardsBody(cards))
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

/** The tiles a reader sees, each its box, and the grid's content box they lie in. */
function tiles() {
  const grid = document.querySelector('[data-card="recently_added"] .t-dash__recent')
  if (!grid) throw new Error('no Recently added tiles')
  const shown = [...grid.children]
    .map((tile) => tile.getBoundingClientRect())
    .filter((box) => box.width > 0 && box.height > 0)
  const box = grid.getBoundingClientRect()
  const style = getComputedStyle(grid)
  const left = box.left + Number.parseFloat(style.paddingLeft)
  const right = box.right - Number.parseFloat(style.paddingRight)
  return { grid: { left, right }, shown }
}

const views = [
  { label: 'the wide column at 1280', width: 1280, place: { column: 'wide' } },
  { label: 'the narrow column at 1280', width: 1280, place: { column: 'narrow' } },
  { label: 'across the row at 1280', width: 1280, place: { span: 'row' } },
  { label: 'a phone at 390', width: 390, place: {} },
] as const

describe('a Photo tiles card', () => {
  for (const view of views) {
    for (const n of [3, 15]) {
      it(`shows its ${n} tiles in a clean grid in ${view.label}`, async () => {
        await page.viewport(view.width, 900)
        await open([recent(n, view.place as Partial<DashboardCard>)])
        const { grid, shown } = tiles()

        expect(shown).toHaveLength(n)
        // Equal columns, from the grid's left edge, inside it.
        const lefts = [...new Set(shown.map((box) => Math.round(box.left)))].sort((a, b) => a - b)
        const columns = lefts.length
        expect(Math.round(shown[0]!.left)).toBe(Math.round(grid.left))
        for (const box of shown) {
          expect(Math.abs(box.width - shown[0]!.width)).toBeLessThan(1)
          expect(box.right).toBeLessThanOrEqual(grid.right + 0.5)
        }
        // Row by row, in order, the last one short: none lies on another.
        const tops = [...new Set(shown.map((box) => Math.round(box.top)))]
        expect(tops).toHaveLength(Math.ceil(n / columns))
        shown.forEach((box, at) => {
          expect(Math.round(box.left)).toBe(lefts[at % columns])
          expect(Math.round(box.top)).toBe(tops[Math.floor(at / columns)])
        })
        for (let row = 1; row < tops.length; row += 1) {
          const above = shown[(row - 1) * columns]!
          expect(tops[row]!).toBeGreaterThanOrEqual(above.bottom - 0.5)
        }
        if (view.width === 390) expect(columns).toBe(2)
      })
    }
  }
})
