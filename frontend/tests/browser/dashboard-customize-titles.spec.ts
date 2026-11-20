// In Customize a card's tools stay on its title's row at every width, and the
// title gives way: two lines beside them, then it is cut with an ellipsis
// (its whole name on hover). The
// tools once moved to a second line where they did not fit, which looked
// crooked (Misaka). No tool leaves its card, and no card's content leaves the
// dashed frame around it: the Classes bars once pushed the frame's contents
// (and its hide button) past its right edge. Measured in Chromium with the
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

const LONG = 'Consumables and spare parts for the rack servers'

const CARDS = [
  countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }),
  query('consumables', 'Consumables', 'wide'),
  query('spending', 'Spending', 'narrow'),
  query('long', LONG, 'narrow'),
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
  needs_attention_count: 3,
  needs_attention: [
    attention('1', 'EVA-07', ['CPU', 'RAM', 'PSU']),
    attention('2', 'Motherboard Aorus B550M Elite', ['BIOS version']),
    attention('3', 'Motherboard Asus ROG STRIX X870E-E Gaming WiFi', ['CPU']),
  ],
  classes: [
    ['RAM', 28],
    ['CPU', 12],
    ['Motherboard', 10],
    ['GPU', 9],
    ['Server', 5],
    ['SSD', 1],
  ].map(([name, count], at) => ({
    id: `019f0000-0000-7000-8000-00000000c00${at}`,
    name: String(name),
    things_count: Number(count),
  })),
  paid_by_currency: [{ currency: 'EUR', total: '120.00', things: 1 }],
}

function attention(id: string, name: string, missing: string[]) {
  return {
    id: `019f0000-0000-7000-8000-00000000a00${id}`,
    parent_id: null,
    name,
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    purchased_at: null,
    price: null,
    currency: null,
    warranty_until: null,
    tags: [],
    path: [],
    children_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: missing,
    hidden_fields: [],
    cover: null,
    created_at: '2026-10-01T10:00:00Z',
    updated_at: '2026-10-01T10:00:00Z',
  }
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

const WIDTHS = [
  [390, 844],
  [1280, 900],
] as const

const slots = () => [...document.querySelectorAll<HTMLElement>('.t-dash-slot--editing')]
const rect = (el: Element | null | undefined) => el?.getBoundingClientRect()

describe('a card in Customize', () => {
  for (const [width, height] of WIDTHS) {
    it(`keeps its tools on its title's row at ${width}, the title cut instead`, async () => {
      await page.viewport(width, height)
      await customize()
      expect(slots()).toHaveLength(CARDS.length)
      for (const slot of slots()) {
        const name = slot.dataset.card
        const title = slot.querySelector<HTMLElement>('.t-dash-slot__title')
        const tools = rect(slot.querySelector('.t-dash-slot__tools'))
        const at = rect(title)
        if (!title || !tools || !at) throw new Error(`${name}: no bar`)
        // One row: the tools sit beside the title, not under it.
        expect(tools.top, `${name} tools`).toBeLessThan(at.bottom)
        expect(at.top, `${name} title`).toBeLessThan(tools.bottom)
        expect(at.right, `${name} title`).toBeLessThanOrEqual(tools.left + 0.5)
        expect(title.title, `${name} title`).toBe(title.textContent)
      }
      // The long title gives way to the tools, cut after two lines with an ellipsis.
      const long = [...document.querySelectorAll<HTMLElement>('.t-dash-slot__title')].find(
        (el) => el.textContent === LONG,
      )
      expect(long && long.scrollHeight > long.clientHeight).toBe(true)
      expect(long && getComputedStyle(long).webkitLineClamp).toBe('2')
    })

    it(`keeps every tool and its content inside its frame at ${width}`, async () => {
      await page.viewport(width, height)
      await customize()
      const frames = slots()
      expect(frames).toHaveLength(CARDS.length)
      // Classes and Needs attention sit in the narrow column on a desktop.
      expect(frames.map((slot) => slot.dataset.card)).toEqual(
        expect.arrayContaining(['classes', 'needs_attention']),
      )
      for (const slot of frames) {
        const name = slot.dataset.card
        const frame = slot.getBoundingClientRect()
        expect(frame.right, `${name} frame`).toBeLessThanOrEqual(window.innerWidth + 0.5)
        const body = slot.querySelector('.t-dash-slot__body')
        const inside = [
          body,
          body?.firstElementChild,
          ...slot.querySelectorAll('[data-control], .ik-ranked-bar, .ik-ranked-bar__value'),
        ]
        for (const el of inside) {
          const box = rect(el)
          if (!el || !box) throw new Error(`${name}: missing`)
          const what = `${name} ${el.getAttribute('data-control') ?? el.className}`
          expect(box.left, what).toBeGreaterThanOrEqual(frame.left - 0.5)
          expect(box.right, what).toBeLessThanOrEqual(frame.right + 0.5)
        }
        // A tool is not clipped by the bar either.
        const bar = rect(slot.querySelector('.t-dash-slot__bar'))
        for (const tool of slot.querySelectorAll('[data-control]')) {
          const box = rect(tool)
          expect(box && bar && box.right <= bar.right + 0.5, `${name} tool`).toBe(true)
        }
      }
    })
  }
})
