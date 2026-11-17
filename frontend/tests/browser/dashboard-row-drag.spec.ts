// A card across the row is dragged into a column like any card there, and a
// card is dragged out of a column to go across the row: above the first band,
// or beside a card across the row. Misaka's page: an empty wide column, a list
// in the narrow one, then the counts across the row. The counts could not be
// dropped into either column, nor put above the two; dragging them only showed
// the slot where they already were. The ↑ button takes them above the band too.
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
import { builtin, cardsBody, countsGroup, dashboardsBody } from '../components/dashboard-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  rememberDashboard: vi.fn(),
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

const COUNTS = 'counts-id'
// Paid alone in the narrow column (the wide one empty), the counts across the row below.
const misakas = (): DashboardCard[] => [
  builtin('paid'),
  countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }),
]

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
  api.rememberDashboard.mockResolvedValue(undefined)
  // The server keeps the layout it is sent.
  api.saveDashboardLayout.mockImplementation(
    async (_id: string, body: { cards: Partial<DashboardCard>[] }) => ({
      cards: body.cards.map((one) => ({ ...cards.find((card) => card.key === one.key), ...one })),
    }),
  )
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
  document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
  await flushPromises()
  await settle()
}

async function done() {
  ;[...document.querySelectorAll('button')]
    .find((one) => one.textContent?.trim() === 'Done')
    ?.click()
  await flushPromises()
  await settle()
}

/** What Done saved: each card's key, column and span, in order. */
function saved() {
  const body = api.saveDashboardLayout.mock.calls.at(-1)?.[1] as
    | { cards: { key: string; column: string; span: string }[] }
    | undefined
  return body?.cards.map(({ key, column, span }) => `${key}:${span === 'row' ? 'row' : column}`)
}

function el(selector: string) {
  const found = document.querySelector<HTMLElement>(selector)
  if (!found) throw new Error(`no ${selector}`)
  return found
}
const card = (key: string) => el(`[data-card="${key}"]`)
const column = (which: 'wide' | 'narrow') => el(`.t-dash-column[data-column="${which}"]`)
const middle = (box: DOMRect) => ({ x: box.left + box.width / 2, y: box.top + box.height / 2 })

/**
 * The card `key` picked up by its handle and moved, in steps, until its middle
 * is at `to()` (the kit drops it where the lifted card's middle is). Not let go.
 */
async function drag(key: string, to: () => { x: number; y: number }) {
  const handle = card(key).querySelector('[data-control="handle"]') as HTMLElement
  const at = middle(handle.getBoundingClientRect())
  const from = middle(card(key).getBoundingClientRect())
  const init = { pointerId: 9, pointerType: 'mouse', isPrimary: true, bubbles: true, button: 0 }
  handle.dispatchEvent(new PointerEvent('pointerdown', { ...init, clientX: at.x, clientY: at.y }))
  await flushPromises()
  window.dispatchEvent(
    new PointerEvent('pointermove', { ...init, clientX: at.x, clientY: at.y + 8 }),
  )
  const target = to()
  const end = { x: at.x + target.x - from.x, y: at.y + target.y - from.y }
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
  await flushPromises()
  return async () => {
    window.dispatchEvent(new PointerEvent('pointerup', { ...init, clientX: end.x, clientY: end.y }))
    // The card settles into its slot, then the kit lets go of it.
    await expect.poll(() => document.querySelector('.ik-reorder-lifted')).toBeNull()
    await flushPromises()
    await settle()
  }
}

/** The slot the dragged card will land in (its list's ::after while one is held), on the screen. */
function slot(container: Element) {
  if (!container.classList.contains('ik-reorder-active')) return null
  const after = getComputedStyle(container, '::after')
  const origin = container.getBoundingClientRect()
  const left = origin.left + container.clientLeft + parseFloat(after.left)
  const top = origin.top + container.clientTop + parseFloat(after.top)
  return { left, top, width: parseFloat(after.width), height: parseFloat(after.height) }
}

describe('a card across the row, dragged (1280)', () => {
  it('goes into the empty wide column, its slot there at the column width', async () => {
    await page.viewport(1280, 900)
    await open(misakas())
    const letGo = await drag(COUNTS, () => middle(column('wide').getBoundingClientRect()))
    const where = slot(column('wide'))
    const wide = column('wide').getBoundingClientRect()
    expect(where).not.toBeNull()
    expect(where?.left).toBeCloseTo(wide.left, 0)
    expect(where?.width).toBeCloseTo(wide.width, 0)
    await letGo()
    await done()
    expect(saved()).toEqual(['paid:narrow', `${COUNTS}:wide`])
    expect(column('wide').contains(card(COUNTS))).toBe(true)
    expect(card(COUNTS).getBoundingClientRect().top).toBeCloseTo(
      card('paid').getBoundingClientRect().top,
      0,
    )
  })

  it('goes into the narrow column above the card there', async () => {
    await page.viewport(1280, 900)
    await open(misakas())
    const letGo = await drag(COUNTS, () => {
      const paid = card('paid').getBoundingClientRect()
      return { x: paid.left + paid.width / 2, y: paid.top + 4 }
    })
    // Its slot where Paid was; Paid makes room below it.
    expect(slot(column('narrow'))?.top).toBeCloseTo(column('narrow').getBoundingClientRect().top, 0)
    await letGo()
    await done()
    expect(saved()).toEqual([`${COUNTS}:narrow`, 'paid:narrow'])
    expect(column('narrow').contains(card(COUNTS))).toBe(true)
    expect(card(COUNTS).getBoundingClientRect().bottom).toBeLessThan(
      card('paid').getBoundingClientRect().top,
    )
  })

  it('goes above the two columns, its slot across the row there', async () => {
    await page.viewport(1280, 900)
    await open(misakas())
    const top = el('[data-row-drop="top"]')
    const letGo = await drag(COUNTS, () => middle(top.getBoundingClientRect()))
    const where = slot(top)
    const cols = el('.t-cols').getBoundingClientRect()
    expect(where?.width).toBeCloseTo(cols.width, 0)
    // The place grows to the slot: the slot covers none of the columns below it.
    expect((where?.top ?? 0) + (where?.height ?? 0)).toBeLessThanOrEqual(cols.top)
    await letGo()
    // A screen reader is told where it went.
    await expect
      .poll(() => document.querySelector('.ik-reorder-status')?.textContent ?? '')
      .toMatch(/ moved to Across the row, position 1 of 1$/)
    await done()
    expect(saved()).toEqual([`${COUNTS}:row`, 'paid:narrow'])
    expect(card(COUNTS).getBoundingClientRect().bottom).toBeLessThan(
      card('paid').getBoundingClientRect().top,
    )
    expect(document.querySelector('[data-row-drop]')).toBeNull()
  })

  it('goes above the two columns by its ↑', async () => {
    await page.viewport(1280, 900)
    await open(misakas())
    el(`[data-card="${COUNTS}"] [data-control="up"]`).click()
    await flushPromises()
    await settle()
    await done()
    expect(saved()).toEqual([`${COUNTS}:row`, 'paid:narrow'])
    expect(card(COUNTS).getBoundingClientRect().bottom).toBeLessThan(
      card('paid').getBoundingClientRect().top,
    )
  })
})

describe('a card dragged below the last band (1280)', () => {
  it('goes across the row below the two columns', async () => {
    await page.viewport(1280, 900)
    const [paid, counts] = misakas() as [DashboardCard, DashboardCard]
    await open([counts, paid])
    const bottom = el('[data-row-drop="bottom"]')
    const letGo = await drag(COUNTS, () => middle(bottom.getBoundingClientRect()))
    await letGo()
    await done()
    expect(saved()).toEqual(['paid:narrow', `${COUNTS}:row`])
    expect(card(COUNTS).getBoundingClientRect().top).toBeGreaterThan(
      card('paid').getBoundingClientRect().bottom,
    )
  })
})

describe('a column card, dragged across the row (1280)', () => {
  it('goes across the row below a card across the row', async () => {
    await page.viewport(1280, 900)
    await open(misakas())
    const letGo = await drag('paid', () => {
      const counts = card(COUNTS).getBoundingClientRect()
      return { x: counts.left + counts.width / 2, y: counts.bottom - 4 }
    })
    // The row makes room for the slot below the counts: none of it past the row's box.
    const row = card(COUNTS).parentElement as HTMLElement
    const where = slot(row)
    expect(where).not.toBeNull()
    expect((where?.top ?? 0) + (where?.height ?? 0)).toBeLessThanOrEqual(
      row.getBoundingClientRect().bottom + 0.5,
    )
    await letGo()
    await done()
    expect(saved()).toEqual([`${COUNTS}:row`, 'paid:row'])
    const paid = card('paid').getBoundingClientRect()
    expect(paid.top).toBeGreaterThan(card(COUNTS).getBoundingClientRect().bottom)
    expect(paid.width).toBeCloseTo(card(COUNTS).getBoundingClientRect().width, 0)
  })
})

describe('on a phone (390)', () => {
  it('drags a card across the row above the columns', async () => {
    await page.viewport(390, 844)
    await open(misakas())
    const top = el('[data-row-drop="top"]')
    const letGo = await drag(COUNTS, () => middle(top.getBoundingClientRect()))
    await letGo()
    await done()
    expect(saved()).toEqual([`${COUNTS}:row`, 'paid:narrow'])
    expect(card(COUNTS).getBoundingClientRect().bottom).toBeLessThan(
      card('paid').getBoundingClientRect().top,
    )
  })

  it('drags a card across the row into the narrow column', async () => {
    await page.viewport(390, 844)
    await open(misakas())
    const letGo = await drag(COUNTS, () => {
      const paid = card('paid').getBoundingClientRect()
      return { x: paid.left + paid.width / 2, y: paid.top + 4 }
    })
    await letGo()
    await done()
    expect(saved()).toEqual([`${COUNTS}:narrow`, 'paid:narrow'])
  })
})
