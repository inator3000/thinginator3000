// The counts take the dashboard's whole row, and Customize shows them as wide
// as the page does: across both columns on a desktop (1280), the screen's
// width on a phone (390). Customize once put them in the main column, two
// thirds as wide as on the page (Misaka). And a card dragged by its handle
// goes into the other column. Measured in Chromium with the kit's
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
  saveDashboardLayout: vi.fn(),
  lists: vi.fn(),
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const CARDS = [
  countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }),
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
  vi.clearAllMocks()
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

async function open() {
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
  await settle()
}

/** The counts' width and the row's: the columns' grid, the page's content width. */
function widths() {
  const width = (selector: string) => {
    const el = document.querySelector(selector)
    if (!el) throw new Error(`no ${selector}`)
    return el.getBoundingClientRect().width
  }
  return { counts: width('[data-card="counts-id"]'), row: width('.t-cols') }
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

/** A press on `handle`, then a move in steps to the middle of `target`, let go there. */
async function drag(handle: Element, target: Element) {
  const from = handle.getBoundingClientRect()
  const at = { x: from.x + from.width / 2, y: from.y + from.height / 2 }
  const init = { pointerId: 9, pointerType: 'mouse', isPrimary: true, bubbles: true, button: 0 }
  handle.dispatchEvent(new PointerEvent('pointerdown', { ...init, clientX: at.x, clientY: at.y }))
  await flushPromises()
  window.dispatchEvent(
    new PointerEvent('pointermove', { ...init, clientX: at.x, clientY: at.y + 8 }),
  )
  await settle()
  const box = target.getBoundingClientRect()
  const end = { x: box.x + box.width / 2, y: box.y + 12 }
  for (let step = 1; step <= 8; step += 1) {
    window.dispatchEvent(
      new PointerEvent('pointermove', {
        ...init,
        clientX: at.x + ((end.x - at.x) * step) / 8,
        clientY: at.y + ((end.y - at.y) * step) / 8,
      }),
    )
    await settle()
  }
  window.dispatchEvent(new PointerEvent('pointerup', { ...init, clientX: end.x, clientY: end.y }))
  // The lifted copy settles into the slot before the move lands.
  await new Promise((done) => setTimeout(done, 400))
  await flushPromises()
  await settle()
}

describe('a card dragged by its handle', () => {
  it('goes into the other column where it is let go, saved there as it is let go', async () => {
    await page.viewport(1280, 900)
    await open()
    api.saveDashboardLayout.mockImplementation(async (_id, body) =>
      cardsBody(
        body.cards.map((place: { key: string }) => ({
          ...(CARDS.find((one) => one.key === place.key) ?? CARDS[0]),
          ...place,
        })),
      ),
    )
    document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
    await flushPromises()
    await settle()
    const column = (name: string) =>
      [...document.querySelectorAll<HTMLElement>(`[data-column="${name}"] > [data-card]`)].map(
        (el) => el.dataset.card,
      )
    const handle = document.querySelector('button[aria-label="Move Places"]')
    const top = document.querySelector('[data-column="narrow"] > [data-card="paid"]')
    if (!handle || !top) throw new Error('no handle or no What it cost')
    await drag(handle, top)
    // Above What it cost, the first of the narrow column.
    expect(column('wide')).toEqual(['recently_added'])
    expect(column('narrow')[0]).toBe('places')

    // Saved on the drop, still in Customize: no Done.
    await flushPromises()
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    const sent = api.saveDashboardLayout.mock.calls[0]?.[1].cards
    expect(sent.find((one: { key: string }) => one.key === 'places')).toMatchObject({
      column: 'narrow',
      span: 'column',
    })
  })
})
