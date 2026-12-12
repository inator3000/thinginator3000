// In Customize the bar over a card names it: in the narrow column at 1280
// and on a phone (390) the built-in cards' titles show whole there, and
// two cards can be told apart without hovering (a phone has no hover). The
// bar's eight tools once left the title about 40px ("Wh…", "War…", "Cla…").
// Every tool is still reachable: the rarer ones (hide, duplicate, remove)
// are in the bar's ⋮. Measured in Chromium with the kit's stylesheet and
// the page's own.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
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
  ...BUILTIN_KEYS.map((key) => builtin(key)),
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

/** Each card's bar title as shown: its text, and whether it is cut. */
function titles() {
  return [...document.querySelectorAll<HTMLElement>('.t-dash-slot--editing')].map((slot) => {
    const title = slot.querySelector<HTMLElement>('.t-dash-slot__title')
    if (!title) throw new Error(`${slot.dataset.card}: no title`)
    return {
      card: slot.dataset.card,
      text: title.textContent ?? '',
      cut:
        title.scrollWidth > title.clientWidth + 0.5 ||
        title.scrollHeight > title.clientHeight + 0.5,
      width: Math.round(title.getBoundingClientRect().width),
    }
  })
}

describe('a built-in card in Customize', () => {
  for (const [label, width] of [
    ['the narrow column at 1280', 1280],
    ['a phone at 390', 390],
  ] as const) {
    it(`shows its title whole in ${label}`, async () => {
      await page.viewport(width, 900)
      await customize()
      const all = titles()
      const builtins = all.filter((one) =>
        (BUILTIN_KEYS as readonly string[]).includes(one.card ?? ''),
      )
      expect(builtins.map((one) => one.text)).toEqual(
        expect.arrayContaining(['What it cost', 'Warranties ending', 'Needs attention']),
      )
      for (const one of builtins)
        expect(one, `${one.card} (${one.width}px)`).toMatchObject({ cut: false })
    })
  }
})
