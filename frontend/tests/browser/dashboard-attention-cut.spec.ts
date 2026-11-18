// A Needs attention row says "<thing> · <what it misses>". A long name is cut
// with an ellipsis and what is missing stays whole: the whole line was once
// cut at its end, so "Motherboard Aorus B550M Elite · BIO…" lost what the row
// is there to say (Misaka). What is missing is cut only when it alone would
// take more than about 60% of the row, and then the name still keeps a few
// characters. The whole line stays in the row's title. In the narrow and the
// wide column at 1280 and on a phone (390).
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

// Longer than the wide column at 1280 too.
const LONG_NAME =
  'Motherboard Asus ROG STRIX X870E-E Gaming WiFi, the one from the second build, with the spare M.2 heatsink and the Wi-Fi antenna in its box'
const LONG_MISSING = [
  'BIOS update to the latest firmware from the vendor support page before the new CPU goes in',
  'RAM',
]
const things = [
  { id: 'a', name: LONG_NAME, missing_required: ['RAM'] },
  { id: 'b', name: 'EVA-07', missing_required: ['CPU', 'RAM', 'GPU'] },
  { id: 'c', name: LONG_NAME, missing_required: LONG_MISSING },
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
  needs_attention_count: things.length,
  needs_attention: things,
  classes: [{ id: 'k', name: 'Motherboard', things_count: 3 }],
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

/** A text's own box: cut when its text is wider than the box, or the box runs past the row's. */
function part(el: Element, row: DOMRect) {
  const box = el.getBoundingClientRect()
  return {
    text: el.textContent ?? '',
    width: box.width,
    cut: el.scrollWidth > el.clientWidth || box.right > row.right + 0.5,
  }
}

/** Each Needs attention row: its name, what is missing (with the " · "), the row's title and width. */
function rows() {
  const card = document.querySelector('[data-card="needs_attention"]')
  if (!card) throw new Error('no Needs attention card')
  return [...card.querySelectorAll('.ik-row')].map((row) => {
    const content = row.querySelector('.ik-row__content')!
    const box = content.getBoundingClientRect()
    const [name, missing] = [...content.firstElementChild!.children]
    return {
      title: content.querySelector('[title]')?.getAttribute('title'),
      width: box.width,
      name: part(name!, box),
      missing: part(missing!, box),
    }
  })
}

const views = [
  { label: 'the narrow column at 1280', width: 1280, card: builtin('needs_attention') },
  {
    label: 'the wide column at 1280',
    width: 1280,
    card: { ...builtin('needs_attention'), column: 'wide' } as DashboardCard,
  },
  { label: 'a phone at 390', width: 390, card: builtin('needs_attention') },
]

describe('a Needs attention row with a long name', () => {
  for (const view of views) {
    it(`cuts the name and keeps what is missing whole in ${view.label}`, async () => {
      await page.viewport(view.width, 900)
      await open([view.card])
      const [long, short] = rows()

      expect(long!.missing.text).toBe(' · RAM missing')
      expect(long!.missing.cut).toBe(false)
      expect(long!.name.cut).toBe(true)
      expect(long!.title).toBe(`${LONG_NAME} · RAM missing`)

      // A name that fits is not cut, nor what follows it.
      expect(short!.name.cut).toBe(false)
      expect(short!.missing.text).toBe(' · CPU +2 missing')
      expect(short!.missing.cut).toBe(false)
    })

    it(`cuts both when what is missing is long, the name keeping a few characters, in ${view.label}`, async () => {
      await page.viewport(view.width, 900)
      await open([view.card])
      const row = rows()[2]!

      expect(row.title).toBe(`${LONG_NAME} · ${LONG_MISSING[0]} +1 missing`)
      expect(row.missing.cut).toBe(true)
      expect(row.name.cut).toBe(true)
      // What is missing takes at most about 60% of the row.
      expect(row.missing.width).toBeLessThanOrEqual(row.width * 0.6 + 1)
      // The name keeps more than a few characters' room.
      const ch = Number.parseFloat(getComputedStyle(document.body).fontSize) * 0.5
      expect(row.name.width).toBeGreaterThanOrEqual(5 * ch)
    })
  }
})
