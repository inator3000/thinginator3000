// A band with cards only in the narrow column shows them where Customize put
// them: in the right-hand column at its width on a desktop (1280), the left
// one left empty. The empty wide column once dropped out of the grid and the
// narrow card took its place at the wide width (Misaka). On a phone (390) the
// columns stack and the empty one leaves no gap above the card. A band with
// only wide cards keeps them at the wide column's width on the left, as
// Customize shows it (it once took the whole row after Done: Misaka); a card
// meant to take the whole row says so with its span. A mixed band keeps both.
// Measured in Chromium with the kit's stylesheet and the page's own.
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
import { builtin, cardsBody, dashboardsBody } from '../components/dashboard-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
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

async function open(cards: DashboardCard[]) {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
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

async function customize() {
  document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
  await flushPromises()
  await settle()
}

/** A card's box and the band's (the columns' grid). */
function box(key: string) {
  const rect = (selector: string) => {
    const el = document.querySelector(selector)
    if (!el) throw new Error(`no ${selector}`)
    return el.getBoundingClientRect()
  }
  return { card: rect(`[data-card="${key}"]`), row: rect('.t-cols') }
}

// Paid sits in the narrow column, Places in the wide one.
const narrowOnly = () => [builtin('paid')]

describe('a band with cards in one column only', () => {
  it('keeps a narrow-only card in the right column at 1280, as Customize shows it', async () => {
    await page.viewport(1280, 900)
    await open(narrowOnly())
    const normal = box('paid')
    expect(normal.card.left).toBeGreaterThan(normal.row.left + normal.row.width / 2)
    expect(normal.card.right).toBeCloseTo(normal.row.right, 1)
    expect(normal.card.width).toBeLessThan(normal.row.width / 2)

    await customize()
    const editing = box('paid')
    expect(normal.card.left).toBeCloseTo(editing.card.left, 1)
    expect(normal.card.width).toBeCloseTo(editing.card.width, 1)
  })

  it('leaves no gap above a narrow-only card at 390', async () => {
    await page.viewport(390, 844)
    await open(narrowOnly())
    const { card, row } = box('paid')
    expect(card.top).toBeCloseTo(row.top, 1)
    expect(card.width).toBeCloseTo(row.width, 1)
    expect(row.height).toBeCloseTo(card.height, 1)
  })

  it('keeps a wide-only card at the wide column width at 1280, as Customize shows it', async () => {
    await page.viewport(1280, 900)
    await open([builtin('places'), builtin('paid')])
    const mixed = box('places')
    wrapper?.unmount()
    await open([builtin('places')])
    const normal = box('places')
    expect(normal.card.left).toBeCloseTo(normal.row.left, 1)
    expect(normal.card.width).toBeCloseTo(mixed.card.width, 1)
    expect(normal.card.right).toBeLessThan(normal.row.right - 300)

    await customize()
    const editing = box('places')
    expect(normal.card.left).toBeCloseTo(editing.card.left, 1)
    expect(normal.card.width).toBeCloseTo(editing.card.width, 1)
  })

  it('leaves no gap beside or under a wide-only card at 390', async () => {
    await page.viewport(390, 844)
    await open([builtin('places')])
    const { card, row } = box('places')
    expect(card.top).toBeCloseTo(row.top, 1)
    expect(card.width).toBeCloseTo(row.width, 1)
    expect(row.height).toBeCloseTo(card.height, 1)
  })

  it('gives a card across the row the whole width at 1280', async () => {
    await page.viewport(1280, 900)
    await open([{ ...builtin('places'), span: 'row' }, builtin('paid')])
    const across = box('places')
    expect(across.card.left).toBeCloseTo(across.row.left, 1)
    expect(across.card.width).toBeCloseTo(across.row.width, 1)
  })

  it('keeps a mixed band wide on the left and narrow on the right at 1280', async () => {
    await page.viewport(1280, 900)
    await open([builtin('places'), builtin('paid')])
    const wide = box('places')
    const narrow = box('paid')
    expect(wide.card.left).toBeCloseTo(wide.row.left, 1)
    expect(narrow.card.right).toBeCloseTo(narrow.row.right, 1)
    expect(narrow.card.top).toBeCloseTo(wide.card.top, 1)
    expect(narrow.card.left).toBeGreaterThan(wide.card.right)
  })
})
