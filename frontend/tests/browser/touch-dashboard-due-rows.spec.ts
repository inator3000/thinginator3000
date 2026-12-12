// Maintenance due on the dashboard, in the narrow column at 1280 and on a
// phone (390): every row shows which Thing it is for and the day whole, and
// the row's title holds the Thing, the day and the cost. The line under the
// title once read "30 Oct 20…" and "22 Nov 2026 · …" in every row, the Thing
// cut away first, with no title. With a mouse, the Done that shows only
// under the pointer holds no room at rest (the title wrapped beside a blank
// 51px) and is on top, inside the row, when shown; on a touch screen it is
// always there, beside the text and not over it. Measured in Chromium with
// the kit's stylesheet and the page's own, with a mouse and with touch.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { formatDate } from '../../src/lib/things'
import { builtin, cardsBody, dashboardsBody } from '../components/dashboard-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  maintenanceSummary: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const thing = (id: string, name: string) => ({ id, name, cover: null })
const day = (offset: number) => {
  const date = new Date()
  date.setDate(date.getDate() + offset)
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
const ENTRIES = [
  ['Dust filters', -3, '45.00', 'EUR', thing('a', 'eva-02')],
  ['Replace fans', 3, null, null, thing('a', 'eva-02')],
  ['Scrub the disks', 5, '1800.00', 'UAH', thing('b', 'Synology DS920+')],
  ['Annual service', 9, '120.00', 'EUR', thing('c', 'Газовий котел')],
  ['Firmware', 14, null, null, thing('d', 'UPS')],
].map(([title, offset, cost, currency, owner], index) => ({
  id: `e${index}`,
  title,
  scheduled_on: day(offset as number),
  days_left: offset,
  cost,
  currency,
  thing: owner,
}))

const board = {
  things: 4,
  status_counts: { owned: 4, wanted: 0, gone: 0 },
  places: 0,
  top_level_places: 0,
  added_last_7_days: 0,
  recently_added: [],
  warranties_ending: [],
  warranty_soon_days: 30,
  maintenance_due: [],
  maintenance_due_count: ENTRIES.length,
  maintenance_overdue_count: 1,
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
  api.maintenanceSummary.mockResolvedValue({ overdue: 1, due_soon: 4 })
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      builtin('maintenance_due', false, {
        things: ENTRIES.length,
        due: ENTRIES.length,
        overdue: 1,
        entries: ENTRIES,
      } as never),
    ]),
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
}

const mouse = () => matchMedia('(hover: hover) and (pointer: fine)').matches

/** The box that clips an element's text: its nearest ancestor that hides what overflows. */
function clipOf(el: Element, stop: Element): DOMRect {
  for (let at: Element | null = el; at && at !== stop; at = at.parentElement) {
    if (getComputedStyle(at).overflow !== 'visible') return at.getBoundingClientRect()
  }
  return stop.getBoundingClientRect()
}

/** Whether `text` is laid out whole inside the row's content and every box that clips it. */
function shownWhole(content: Element, text: string) {
  const walker = document.createTreeWalker(content, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const at = node.textContent?.indexOf(text) ?? -1
    if (at < 0) continue
    const range = document.createRange()
    range.setStart(node, at)
    range.setEnd(node, at + text.length)
    const laid = range.getBoundingClientRect()
    const clip = clipOf(node.parentElement!, content)
    const box = content.getBoundingClientRect()
    return laid.right <= Math.min(clip.right, box.right) + 0.5
  }
  throw new Error(`no "${text}" in the row`)
}

const DATE = (iso: string) => formatDate(iso)

function rows() {
  const card = document.querySelector('[data-card="maintenance_due"]')
  if (!card) throw new Error('no Maintenance due card')
  return [...card.querySelectorAll<HTMLElement>('.ik-row')]
}

const views = [
  { label: 'the narrow column at 1280', width: 1280 },
  { label: 'a phone at 390', width: 390 },
]

describe('Maintenance due rows', () => {
  for (const view of views) {
    it(`show the Thing and the day whole, and name them in a title, in ${view.label}`, async () => {
      await page.viewport(view.width, 900)
      await open()
      const all = rows()
      expect(all).toHaveLength(ENTRIES.length)
      all.forEach((row, index) => {
        const entry = ENTRIES[index]!
        const content = row.querySelector('.ik-row__content')!
        const name = entry.thing.name
        expect(shownWhole(content, name), `${entry.title}: ${name}`).toBe(true)
        expect(shownWhole(content, DATE(entry.scheduled_on)), `${entry.title}: day`).toBe(true)
        const title = content.querySelector('[title]')?.getAttribute('title') ?? ''
        expect(title).toContain(name)
        expect(title).toContain(DATE(entry.scheduled_on))
      })
    })

    it(`keep Done where it can be pressed, in ${view.label}`, async () => {
      await page.viewport(view.width, 900)
      await open()
      const row = rows()[1]!
      const done = row.querySelector<HTMLElement>('.ik-row__actions button')!
      const content = row.querySelector('.ik-row__content')!.getBoundingClientRect()
      const inner = row.getBoundingClientRect()
      const padRight = Number.parseFloat(getComputedStyle(row).paddingRight)
      if (mouse()) {
        // At rest: hidden, and the text runs to the row's end.
        expect(getComputedStyle(row.querySelector('.ik-row__actions')!).opacity).toBe('0')
        expect(content.right).toBeGreaterThanOrEqual(inner.right - padRight - 1)
        await userEvent.hover(row)
        await new Promise((resolve) => setTimeout(resolve, 250))
      }
      expect(getComputedStyle(row.querySelector('.ik-row__actions')!).opacity).toBe('1')
      const box = done.getBoundingClientRect()
      // Its word whole on it.
      const word = document.createRange()
      word.selectNodeContents(done)
      expect(word.getBoundingClientRect().width).toBeGreaterThan(0)
      expect(word.getBoundingClientRect().left).toBeGreaterThanOrEqual(box.left)
      expect(word.getBoundingClientRect().right).toBeLessThanOrEqual(box.right)
      expect(box.left).toBeGreaterThanOrEqual(inner.left)
      expect(box.right).toBeLessThanOrEqual(inner.right + 0.5)
      const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2)
      expect(done.contains(hit)).toBe(true)
      // Without a pointer that hovers it is always there, beside the text.
      if (!mouse()) expect(content.right).toBeLessThanOrEqual(box.left + 0.5)
    })
  }
})
