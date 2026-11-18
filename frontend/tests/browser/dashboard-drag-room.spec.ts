// While a card is dragged, the page grows by the one slot where it will land.
// Misaka's page: "Total cores · Total RAM" above "Most valued items", both
// across the row. Dragging the counts left their own place open (a card's
// height of nothing) on top of the slot that opened where they were held, so
// the page grew by two cards. Measured in Chromium with the kit's stylesheet
// and the page's own.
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
// The counts, then Paid, both across the row.
const misakas = (): DashboardCard[] => [
  countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }),
  { ...builtin('paid'), span: 'row' },
]
// Paid in the narrow column, the counts across the row below.
const counts = { things: 9, places: 1, wanted: 2, gone: 0 }
const mixed = (): DashboardCard[] => [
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
const order = () =>
  [...document.querySelectorAll<HTMLElement>('[data-card]')].map((one) => one.dataset.card)

/** From the bottom of the narrow column's last card in view to the top of what follows the columns. */
function under() {
  const bottom = Math.max(
    ...[...column('narrow').querySelectorAll('[data-card]')]
      .filter((one) => !one.closest('.ik-reorder-source'))
      .map((one) => one.getBoundingClientRect().bottom),
  )
  return (el('.t-cols').nextElementSibling as HTMLElement).getBoundingClientRect().top - bottom
}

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

/**
 * The card `key` dragged by its handle until its middle is at `away()`, then
 * back over where it was at rest in `steps` moves (one: straight there), and let
 * go there: the pointer on the handle's place at rest (`handle`), or on the
 * card's middle at rest (`middle`); then Done. What Done saved.
 */
async function outAndBack(
  key: string,
  away: () => { x: number; y: number },
  steps: number,
  over: 'handle' | 'middle',
) {
  const handle = card(key).querySelector('[data-control="handle"]') as HTMLElement
  const at = middle(handle.getBoundingClientRect())
  const from = middle(card(key).getBoundingClientRect())
  const init = { pointerId: 9, pointerType: 'mouse', isPrimary: true, bubbles: true, button: 0 }
  const move = async (x: number, y: number) => {
    window.dispatchEvent(new PointerEvent('pointermove', { ...init, clientX: x, clientY: y }))
    await settle()
  }
  handle.dispatchEvent(new PointerEvent('pointerdown', { ...init, clientX: at.x, clientY: at.y }))
  await flushPromises()
  await move(at.x, at.y + 8)
  let end = at
  for (let step = 1; step <= 12; step += 1) {
    const target = away()
    const part = Math.min(step, 8) / 8
    end = { x: at.x + (target.x - from.x) * part, y: at.y + (target.y - from.y) * part }
    await move(end.x, end.y)
  }
  await new Promise((resolve) => setTimeout(resolve, 400))
  const back = over === 'handle' ? at : from
  for (let step = 1; step <= steps; step += 1) {
    await move(end.x + ((back.x - end.x) * step) / steps, end.y + ((back.y - end.y) * step) / steps)
  }
  await new Promise((resolve) => setTimeout(resolve, 400))
  window.dispatchEvent(new PointerEvent('pointerup', { ...init, clientX: back.x, clientY: back.y }))
  await expect.poll(() => document.querySelector('.ik-reorder-lifted')).toBeNull()
  await flushPromises()
  await settle()
  await done()
  return saved()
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

/**
 * What the page shows top to bottom, as it is seen: its cards (one making room
 * is moved down without moving the page), the slot shown and the places to
 * drag to. The lifted card and its own place are not counted.
 */
function shown() {
  const boxes = [...document.querySelectorAll('[data-card], .t-dash-drop')]
    .filter((one) => !one.closest('.ik-reorder-lifted, .ik-reorder-source'))
    .map((one) => one.getBoundingClientRect())
    .filter((box) => box.height > 0)
    .map((box) => ({ top: box.top, bottom: box.bottom }))
  const slots = [...document.querySelectorAll('.ik-reorder-active')].flatMap((one) => {
    const where = slot(one)
    return where ? [{ top: where.top, bottom: where.top + where.height }] : []
  })
  return [...boxes, ...slots].sort((a, b) => a.top - b.top)
}

/**
 * The page dragged as `to()` says: how far down it reaches at rest and while
 * held, the slot's height, and the widest stretch of nothing between the top
 * of the first card (as at rest) and the last thing shown while held; `look()`
 * is what else is seen while held.
 */
async function measure(
  key: string,
  to: () => { x: number; y: number },
  look: () => number = () => 0,
) {
  const before = shown()
  const top = before[0]?.top ?? 0
  const rest = Math.max(...before.map((box) => box.bottom))
  const end = el('.t-dash-hidden').getBoundingClientRect().top - rest
  const height = card(key).getBoundingClientRect().height
  const letGo = await drag(key, to)
  // As it stands once the cards have slid aside.
  await new Promise((resolve) => setTimeout(resolve, 400))
  const during = shown()
  const seen = look()
  const wide = document.documentElement.scrollWidth
  const hidden = el('.t-dash-hidden').getBoundingClientRect().top
  const target = document.querySelector<HTMLElement>('.ik-reorder-active')?.dataset.column
  // A place to drag to that has become the slot says nothing more.
  const words = [...document.querySelectorAll('.ik-reorder-active .t-dash-drop')].filter(
    (one) => one.getBoundingClientRect().height > 0,
  ).length
  let reach = top
  let blank = 0
  for (const box of during) {
    blank = Math.max(blank, box.top - reach)
    reach = Math.max(reach, box.bottom)
  }
  await letGo()
  // Nothing shown runs over the hidden cards below the page, and the page
  // ends where the last thing shown does, as at rest: no blank left under it.
  expect(reach).toBeLessThanOrEqual(hidden + 1)
  expect(hidden - reach).toBeLessThanOrEqual(end + 1)
  // Nor does it scroll sideways.
  expect(wide).toBeLessThanOrEqual(document.documentElement.clientWidth)
  return { rest, held: reach, height, blank, target, words, seen }
}

const step = 16 // --ik-card-step, between two cards

describe('the page while a card is dragged: one slot, no place left open (1280)', () => {
  it('the counts held over Most valued items, on a page of cards across the row', async () => {
    await page.viewport(1280, 900)
    await open(misakas())
    const { rest, held, blank } = await measure(COUNTS, () => {
      const paid = card('paid').getBoundingClientRect()
      return { x: paid.left + paid.width / 2, y: paid.top + 8 }
    })
    expect(blank).toBeLessThanOrEqual(step + 1)
    // The counts only change places: the page is as long as it was.
    expect(held).toBeLessThanOrEqual(rest + 1)
  })

  it('the counts held over the empty narrow column below the cards', async () => {
    await page.viewport(1280, 900)
    await open(misakas())
    const { rest, held, height, blank, target, words } = await measure(COUNTS, () =>
      middle(column('narrow').getBoundingClientRect()),
    )
    // The empty column is the slot, as tall as the card.
    expect(target).toBe('narrow')
    expect(words).toBe(0)
    expect(blank).toBeLessThanOrEqual(step + 1)
    expect(held).toBeLessThanOrEqual(rest + height)
  })

  it('the counts held where they are: the page does not change', async () => {
    await page.viewport(1280, 900)
    await open(misakas())
    const { rest, held, blank } = await measure(COUNTS, () =>
      middle(card(COUNTS).getBoundingClientRect()),
    )
    expect(blank).toBeLessThanOrEqual(step + 1)
    expect(held).toBeLessThanOrEqual(rest + 1)
    // Let go there, the counts stay where they were.
    expect(order()).toEqual([COUNTS, 'paid'])
    await done()
    expect(saved()).toEqual([`${COUNTS}:row`, 'paid:row'])
  })

  it('the counts held above the two columns', async () => {
    await page.viewport(1280, 900)
    await open(mixed())
    const { rest, held, height, blank } = await measure(COUNTS, () =>
      middle(el('[data-row-drop="top"]').getBoundingClientRect()),
    )
    expect(blank).toBeLessThanOrEqual(step + 1)
    expect(held).toBeLessThanOrEqual(rest + height)
  })
})

describe('a card across the row dragged into a column with a card (1280)', () => {
  it('the column makes room for its slot: the card it moves down stays above what is below', async () => {
    await page.viewport(1280, 900)
    await open(mixed())
    const { rest, held, blank, target } = await measure(COUNTS, () => {
      const paid = card('paid').getBoundingClientRect()
      return { x: paid.left + paid.width / 2, y: paid.top + 4 }
    })
    expect(target).toBe('narrow')
    expect(blank).toBeLessThanOrEqual(step + 1)
    // The counts leave the row below the columns for the narrow column: as long as it was.
    expect(held).toBeLessThanOrEqual(rest + 1)
  })
})

describe('a column card dragged out of its column (1280)', () => {
  it('the narrow column closes up where it was, the slot above the two columns', async () => {
    await page.viewport(1280, 900)
    await open([builtin('paid'), builtin('maintenance_due'), countsGroup(counts)])
    const { rest, held, height, blank, seen } = await measure(
      'paid',
      () => middle(el('[data-row-drop="top"]').getBoundingClientRect()),
      under,
    )
    expect(blank).toBeLessThanOrEqual(step + 1)
    expect(held).toBeLessThanOrEqual(rest + height)
    // The column is a card and a gap shorter: what follows it is one gap below its last card.
    expect(Math.abs(seen - step)).toBeLessThanOrEqual(1)
  })

  it('its second card, of another height: the column closes up by that card', async () => {
    await page.viewport(1280, 900)
    await open([builtin('paid'), builtin('maintenance_due'), countsGroup(counts)])
    const { rest, held, height, blank, seen } = await measure(
      'maintenance_due',
      () => middle(el('[data-row-drop="top"]').getBoundingClientRect()),
      under,
    )
    expect(Math.abs(height - card('paid').getBoundingClientRect().height)).toBeGreaterThan(4)
    expect(blank).toBeLessThanOrEqual(step + 1)
    expect(held).toBeLessThanOrEqual(rest + height)
    expect(Math.abs(seen - step)).toBeLessThanOrEqual(1)
  })
})

describe('the page while a card is dragged: one slot, no place left open (390)', () => {
  it('the counts held over Most valued items', async () => {
    await page.viewport(390, 844)
    await open(misakas())
    const { rest, held, blank } = await measure(COUNTS, () => {
      const paid = card('paid').getBoundingClientRect()
      return { x: paid.left + paid.width / 2, y: paid.top + 8 }
    })
    expect(blank).toBeLessThanOrEqual(step + 1)
    expect(held).toBeLessThanOrEqual(rest + 1)
  })

  it("a column's only card dragged above the columns: no gap left where the column was", async () => {
    await page.viewport(390, 844)
    await open([builtin('recently_added'), builtin('paid'), countsGroup(counts)])
    const { rest, held, height, blank } = await measure('paid', () =>
      middle(el('[data-row-drop="top"]').getBoundingClientRect()),
    )
    expect(blank).toBeLessThanOrEqual(step + 1)
    expect(held).toBeLessThanOrEqual(rest + height)
  })
})

describe("a column's only card taken out and put back where it was: nothing moves", () => {
  for (const [width, height] of [
    [1280, 900],
    [390, 844],
  ] as const) {
    for (const steps of [10, 1]) {
      for (const over of ['handle', 'middle'] as const) {
        it(`${width}, back in ${steps === 1 ? 'one move' : `${steps} steps`}, let go over its ${over} at rest`, async () => {
          await page.viewport(width, height)
          await open([builtin('recently_added'), builtin('paid'), countsGroup(counts)])
          const back = await outAndBack(
            'paid',
            () => middle(el('[data-row-drop="top"]').getBoundingClientRect()),
            steps,
            over,
          )
          expect(back).toEqual(['recently_added:wide', 'paid:narrow', `${COUNTS}:row`])
        })
      }
    }
  }
})
