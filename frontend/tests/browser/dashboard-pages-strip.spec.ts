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

async function open(pages = PAGES) {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue({ dashboards: pages, last_id: null, can_add_shared: true })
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

// Misaka's strip (topic 1144): page names far longer than a tab, more of
// them than the row holds. Each name is cut, the last tab is reached, the
// page stays as wide as the screen, and in Customize the + (Add page) stands
// right after the strip with the page's ⋮ at the row's right end.
const LONG = 'superlongpagename'.repeat(3)
const LONG_PAGES: DashboardPage[] = Array.from(
  { length: 9 },
  (_, at) =>
    ({
      id: `p${at + 1}`,
      name: `${LONG} ${at + 1}`,
      scope: at < 6 ? 'shared' : 'personal',
      can_edit: true,
    }) as DashboardPage,
)

const strip = () => document.querySelector<HTMLElement>('[role="tablist"]')!
const tabs = () => [...strip().querySelectorAll<HTMLElement>('[role="tab"]')]
/** What the strip shows of its tabs (it clips what it scrolls), on the screen. */
function shown() {
  const list = strip()
  const box = list.getBoundingClientRect()
  const left = box.left + list.clientLeft
  const top = box.top + list.clientTop
  return { left, top, right: left + list.clientWidth, bottom: top + list.clientHeight }
}
const within = (
  inner: DOMRect | ReturnType<typeof shown>,
  outer: ReturnType<typeof shown>,
  by = 0,
) =>
  inner.left >= outer.left + by - 0.5 &&
  inner.right <= outer.right - by + 0.5 &&
  inner.top >= outer.top + by - 0.5 &&
  inner.bottom <= outer.bottom - by + 0.5
/** The strip's row (its line under the tabs), on the screen. */
const row = () => strip().closest<HTMLElement>('.ik-page-tabs')!.getBoundingClientRect()
const tool = (label: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button[aria-haspopup="menu"]')].find(
    (el) => el.getAttribute('aria-label') === label,
  )

/** Until the strip has stopped scrolling (a smooth scroll runs over several frames). */
async function still() {
  let was = -1
  for (let frame = 0; frame < 120 && strip().scrollLeft !== was; frame += 1) {
    was = strip().scrollLeft
    await settle()
  }
}
/** The tab held by a mouse and moved `dx` along, not let go: the slot shows where it lands. */
function hold(tab: HTMLElement, dx: number) {
  const at = tab.getBoundingClientRect()
  const x = at.left + at.width / 2
  const y = at.top + at.height / 2
  const init = { pointerId: 9, pointerType: 'mouse', isPrimary: true, bubbles: true, button: 0 }
  tab.dispatchEvent(new PointerEvent('pointerdown', { ...init, clientX: x, clientY: y }))
  for (let step = 1; step <= 6; step += 1)
    window.dispatchEvent(
      new PointerEvent('pointermove', { ...init, clientX: x + (dx * step) / 6, clientY: y }),
    )
  return () =>
    window.dispatchEvent(new PointerEvent('pointerup', { ...init, clientX: x + dx, clientY: y }))
}
/** Until the tab let go has settled in its place (no slot, no lifted copy). */
async function dropped() {
  for (let frame = 0; frame < 120; frame += 1) {
    await settle()
    if (!document.querySelector('.ik-reorder-active, .ik-reorder-lifted')) return
  }
}
/** The dashed slot of the group a tab is held in (its ::after), on the screen. */
function slot() {
  const group = document.querySelector<HTMLElement>('.ik-reorder-active')
  if (!group) return null
  const after = getComputedStyle(group, '::after')
  const origin = group.getBoundingClientRect()
  const left = origin.left + parseFloat(after.left)
  const top = origin.top + parseFloat(after.top)
  return {
    left,
    top,
    right: left + parseFloat(after.width),
    bottom: top + parseFloat(after.height),
  }
}

describe('the page strip with many long-named pages', () => {
  for (const [width, height] of [
    [390, 844],
    [1280, 900],
  ] as const) {
    it(`cuts the names, reaches the last tab and keeps + after the strip, ⋮ at the row's end at ${width}`, async () => {
      await page.viewport(width, height)
      await open(LONG_PAGES)
      expect(tabs()).toHaveLength(LONG_PAGES.length)
      expect(strip().scrollWidth).toBeGreaterThan(strip().clientWidth)
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
      const first = tabs()[0]!
      expect(first.getBoundingClientRect().width).toBeLessThan(width === 390 ? 300 : 320)
      expect(first.getAttribute('title')).toBe(`${LONG} 1`)
      // End opens the last page and brings it into view.
      first.focus()
      first.dispatchEvent(new KeyboardEvent('keydown', { key: 'End', bubbles: true }))
      await flushPromises()
      await settle()
      await still()
      const last = tabs().at(-1)!
      expect(last.getAttribute('aria-selected')).toBe('true')
      expect(
        within(last.getBoundingClientRect(), shown()),
        JSON.stringify({
          tab: last.getBoundingClientRect(),
          shown: shown(),
          left: strip().scrollLeft,
          end: strip().scrollWidth - strip().clientWidth,
        }),
      ).toBe(true)

      document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
      await flushPromises()
      await settle()
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
      const add = tool('Add page')
      const actions = tool(`${LONG} 9: page actions`)
      expect(add).toBeDefined()
      expect(actions).toBeDefined()
      // A + alone, quiet at rest (no frame, no fill), "Add page" in its tooltip.
      expect(add!.textContent?.trim()).toBe('')
      expect(add!.getAttribute('title')).toBe('Add page')
      const look = getComputedStyle(add!)
      expect(look.backgroundColor).toBe('rgba(0, 0, 0, 0)')
      expect(look.borderTopColor).toBe('rgba(0, 0, 0, 0)')
      const plus = add!.getBoundingClientRect()
      const more = actions!.getBoundingClientRect()
      expect(plus.width).toBeGreaterThanOrEqual(32)
      expect(plus.height).toBeGreaterThanOrEqual(32)
      // Right after the strip, the ⋮ at the row's right end, both on the screen.
      expect(plus.left - shown().right).toBeGreaterThanOrEqual(0)
      expect(plus.left - shown().right).toBeLessThanOrEqual(8)
      expect(more.left).toBeGreaterThan(plus.right)
      expect(Math.abs(more.right - row().right)).toBeLessThanOrEqual(2)
      expect(more.right).toBeLessThanOrEqual(window.innerWidth)

      // Its menu open: the tooltip is the button's, none of the rows'.
      add!.click()
      await flushPromises()
      await settle()
      const rows = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')]
      expect(rows.map((row) => row.textContent?.trim())).toContain('Just for me')
      for (const row of rows) expect(row.closest('[title]'), row.textContent ?? '').toBeNull()
      add!.click()
      await flushPromises()
      await settle()

      // A tab held at the last place and at the first: its slot is drawn whole.
      let letGo = hold(tabs().at(-1)!, -6)
      await flushPromises()
      await settle()
      const atEnd = slot()
      letGo()
      await dropped()
      expect(atEnd).not.toBeNull()
      expect(within(atEnd!, shown(), 1), JSON.stringify({ atEnd, shown: shown() })).toBe(true)
      strip().scrollTo({ left: 0, behavior: 'instant' })
      await settle()
      letGo = hold(tabs()[0]!, 6)
      await flushPromises()
      await settle()
      const atStart = slot()
      letGo()
      await dropped()
      expect(atStart).not.toBeNull()
      expect(within(atStart!, shown(), 1), JSON.stringify({ atStart, shown: shown() })).toBe(true)
    })

    // Misaka, 2026-11-18: on a phone the cut last tab and the faint fade did not
    // say there were more pages; a chevron on the side that hides some does.
    it(`shows a chevron on the side with more pages and moves along with it at ${width}`, async () => {
      await page.viewport(width, height)
      await open(LONG_PAGES)
      await still()
      const chevron = (label: string) =>
        document.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)
      const seen = () => ({
        previous: !!chevron('Previous pages')?.checkVisibility(),
        more: !!chevron('More pages')?.checkVisibility(),
      })
      expect(strip().scrollLeft).toBe(0)
      expect(seen()).toEqual({ previous: false, more: true })
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
      const toEnd = async () => {
        for (let step = 0; step < 20 && seen().more; step += 1) {
          chevron('More pages')!.click()
          await still()
          expect(strip().scrollLeft).toBeGreaterThan(0)
          expect(seen().previous).toBe(true)
        }
        expect(strip().scrollLeft).toBeGreaterThanOrEqual(
          strip().scrollWidth - strip().clientWidth - 1,
        )
      }
      // At the end only the way back is left.
      await toEnd()
      expect(seen()).toEqual({ previous: true, more: false })
      // In Customize the chevrons stay on the strip, clear of + and ⋮ after it.
      document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
      await flushPromises()
      await settle()
      await still()
      const add = tool('Add page')!.getBoundingClientRect()
      expect(seen().more).toBe(true)
      expect(chevron('More pages')!.getBoundingClientRect().right).toBeLessThanOrEqual(add.left)
      await toEnd()
      expect(seen()).toEqual({ previous: true, more: false })
      expect(chevron('Previous pages')!.getBoundingClientRect().left).toBeGreaterThanOrEqual(0)
      chevron('Previous pages')!.click()
      await still()
      expect(seen().more).toBe(true)
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
    })
  }
})

// Misaka (topic 1144): with a page or two the + is a browser's new-tab
// button right after the last tab, while the page's ⋮ keeps to the row's
// right end, over the cards' edge, not next to the +.
const FEW_PAGES: DashboardPage[] = [
  { id: 'home', name: 'Home', scope: 'shared', can_edit: true },
  { id: 'buy', name: 'Buy it', scope: 'shared', can_edit: true },
] as DashboardPage[]

describe('the page strip with two pages, in Customize', () => {
  for (const [width, height] of [
    [390, 844],
    [1280, 900],
  ] as const) {
    it(`keeps + after the last tab and ⋮ at the row's right end at ${width}`, async () => {
      await page.viewport(width, height)
      await open(FEW_PAGES)
      document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
      await flushPromises()
      await settle()
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
      const last = tabs().at(-1)!.getBoundingClientRect()
      const plus = tool('Add page')!.getBoundingClientRect()
      const more = tool('Home: page actions')!.getBoundingClientRect()
      const line = row()
      expect(plus.left - last.right).toBeGreaterThanOrEqual(0)
      expect(plus.left - last.right).toBeLessThanOrEqual(12)
      expect(Math.abs(more.right - line.right), JSON.stringify({ more, line })).toBeLessThanOrEqual(
        2,
      )
      // Far from the + on a row this empty.
      expect(more.left - plus.right).toBeGreaterThan(width / 3)
      expect(line.right).toBeLessThanOrEqual(window.innerWidth)
    })
  }
})
