// A page whose cards are all across the row has no wide or narrow column, so
// in Customize no card could be dragged into one. A real page: "Most valued
// items" and "Total cores · Total RAM", both across the row. Customize now
// shows an empty wide and narrow column below the last card; the page itself
// never does. Measured in Chromium with the kit's stylesheet and the page's own.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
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
// Paid, then the counts, both across the row.
const realPage = (): DashboardCard[] => [
  { ...builtin('paid'), span: 'row' },
  countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }),
]

let wrapper: ReturnType<typeof mount> | undefined
let stored: DashboardCard[] = []

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

async function open(cards: DashboardCard[], customize = true) {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(cardsBody(cards))
  api.rememberDashboard.mockResolvedValue(undefined)
  // The server keeps the layout it is sent.
  stored = cards
  api.saveDashboardLayout.mockImplementation(
    async (_id: string, body: { cards: Partial<DashboardCard>[] }) => {
      stored = body.cards.map((one) => ({ ...stored.find((card) => card.key === one.key), ...one }))
      return { cards: stored }
    },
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
  if (!customize) return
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

/** The layout the server has: each card's key, column and span, in order. */
function saved() {
  return stored.map(({ key, column, span }) => `${key}:${span === 'row' ? 'row' : column}`)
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
 * is at `to()` (the kit drops it where the lifted card's middle is). `to()` is
 * asked at each step, as an eye follows the place: a card across the row the
 * dragged one passes makes room below it, so the columns there move down.
 * Not let go.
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
  let end = at
  for (let step = 1; step <= 12; step += 1) {
    const target = to()
    const part = Math.min(step, 8) / 8
    end = { x: at.x + (target.x - from.x) * part, y: at.y + (target.y - from.y) * part }
    window.dispatchEvent(
      new PointerEvent('pointermove', { ...init, clientX: end.x, clientY: end.y }),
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

const shows = (found: Element | null) =>
  !!found && (found as HTMLElement).getBoundingClientRect().height > 0

describe('a page with every card across the row, in Customize (1280)', () => {
  it('shows an empty wide and narrow column, side by side below its last card', async () => {
    await page.viewport(1280, 900)
    await open(realPage())
    expect(column('wide').textContent).toContain('Wide column: drag a card here')
    expect(column('narrow').textContent).toContain('Narrow column: drag a card here')
    const wide = column('wide').getBoundingClientRect()
    const narrow = column('narrow').getBoundingClientRect()
    expect(wide.top).toBeGreaterThan(card(COUNTS).getBoundingClientRect().bottom)
    expect(narrow.top).toBeCloseTo(wide.top, 0)
    expect(narrow.left).toBeGreaterThan(wide.right)
  })

  it('takes a card into the narrow column, on the right below the last card after Done', async () => {
    await page.viewport(1280, 900)
    await open(realPage())
    const letGo = await drag('paid', () => middle(column('narrow').getBoundingClientRect()))
    expect(slot(column('narrow'))).not.toBeNull()
    await letGo()
    await expect
      .poll(() => document.querySelector('.ik-reorder-status')?.textContent ?? '')
      .toMatch(/ moved to Narrow column, position 1 of 1$/)
    await done()
    expect(saved()).toEqual([`${COUNTS}:row`, 'paid:narrow'])
    expect(column('narrow').contains(card('paid'))).toBe(true)
    const counts = card(COUNTS).getBoundingClientRect()
    const paid = card('paid').getBoundingClientRect()
    expect(paid.top).toBeGreaterThan(counts.bottom)
    expect(paid.left).toBeGreaterThan(counts.left + counts.width / 2)
  })

  it('takes a card into the wide column, below the last card after Done', async () => {
    await page.viewport(1280, 900)
    await open(realPage())
    const letGo = await drag('paid', () => middle(column('wide').getBoundingClientRect()))
    expect(slot(column('wide'))).not.toBeNull()
    await letGo()
    await done()
    expect(saved()).toEqual([`${COUNTS}:row`, 'paid:wide'])
    expect(column('wide').contains(card('paid'))).toBe(true)
    const counts = card(COUNTS).getBoundingClientRect()
    const paid = card('paid').getBoundingClientRect()
    expect(paid.top).toBeGreaterThan(counts.bottom)
    // Alone in its band, the wide column takes the row, as on any page.
    expect(paid.left).toBeCloseTo(counts.left, 0)
  })

  it('saves nothing for the two empty columns: Done leaves the layout as it was', async () => {
    await page.viewport(1280, 900)
    await open(realPage())
    await done()
    expect(api.saveDashboardLayout).not.toHaveBeenCalled()
    expect(saved()).toEqual(['paid:row', `${COUNTS}:row`])
    expect(document.querySelector('.t-dash-column')).toBeNull()
  })

  it('shows them on a page with no card yet', async () => {
    await page.viewport(1280, 900)
    await open([])
    expect(shows(column('wide'))).toBe(true)
    expect(shows(column('narrow'))).toBe(true)
  })
})

describe('a page with every card across the row, not customized', () => {
  it('shows no empty column', async () => {
    await page.viewport(1280, 900)
    await open(realPage(), false)
    expect(shows(card(COUNTS))).toBe(true)
    expect(document.querySelector('.t-dash-column')).toBeNull()
    expect(document.querySelector('.t-dash-drop')).toBeNull()
  })
})

describe('a page with every card across the row, on a phone (390)', () => {
  it('stacks the empty narrow column under the wide one and takes a card into it', async () => {
    await page.viewport(390, 844)
    await open(realPage())
    expect(column('narrow').getBoundingClientRect().top).toBeGreaterThan(
      column('wide').getBoundingClientRect().bottom,
    )
    const letGo = await drag('paid', () => middle(column('narrow').getBoundingClientRect()))
    await letGo()
    await done()
    expect(saved()).toEqual([`${COUNTS}:row`, 'paid:narrow'])
    expect(card('paid').getBoundingClientRect().top).toBeGreaterThan(
      card(COUNTS).getBoundingClientRect().bottom,
    )
  })
})
