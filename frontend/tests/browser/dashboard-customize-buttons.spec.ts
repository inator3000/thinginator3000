// Entering Customize moves no button from under the pointer (Misaka): Add
// card stands where Add thing stood, Cancel where the Customize button stood,
// Done before them. A press on Customize and then where it was cancels, not
// adds a card or saves. On a phone the page's action floats at the same place
// in both modes, and the header's buttons go to a row of their own under the
// greeting (as they did before), Cancel at the right edge, under Customize.
// Measured in Chromium with the kit's stylesheet and the page's.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { useAuthStore } from '../../src/stores/auth'
import { cardsBody, countsGroup, dashboardsBody } from '../components/dashboard-support'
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

async function open() {
  const pinia = createPinia()
  setActivePinia(pinia)
  // The greeting at its real length: "Good morning, misaka" leaves the header's
  // buttons no room beside it at 390.
  useAuthStore().applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'misaka',
    email: 'misaka@example.test',
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [],
    default_workspace_id: null,
  })
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 })]),
  )
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: document.body, global: { plugins: [router, pinia] } },
  )
  await flushPromises()
  await settle()
}

/** The one shown button whose name (text or aria-label) is `name`. */
function button(name: string): HTMLElement {
  const found = [...document.querySelectorAll<HTMLElement>('button')].filter(
    (el) =>
      (el.getAttribute('aria-label') ?? el.textContent?.trim()) === name &&
      el.getBoundingClientRect().width > 0,
  )
  if (found.length !== 1) throw new Error(`${found.length} buttons "${name}"`)
  return found[0]
}

const across = (a: DOMRect, b: DOMRect) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0
const overlap = (a: DOMRect, b: DOMRect) =>
  across(a, b) && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0

describe('the dashboard header entering Customize', () => {
  for (const [width, height] of [
    [1280, 900],
    [390, 844],
  ] as const) {
    it(`keeps Add card where Add thing was and Cancel where Customize was at ${width}`, async () => {
      await page.viewport(width, height)
      await open()
      const addThing = button('Add thing').getBoundingClientRect()
      const customize = button('Customize dashboard')
      const pencil = customize.getBoundingClientRect()

      customize.click()
      await flushPromises()
      await settle()

      const addCard = button('Add card').getBoundingClientRect()
      expect(addCard.right).toBeCloseTo(addThing.right, 0)
      expect(addCard.top).toBeCloseTo(addThing.top, 0)
      const cancel = button('Cancel').getBoundingClientRect()
      if (width > 767) expect(overlap(cancel, pencil)).toBe(true)
      else expect(across(cancel, pencil)).toBe(true)
      // Done comes first, still the page's primary button, away from both.
      const done = button('Done')
      expect(done.className).toMatch(/primary/)
      expect(done.getBoundingClientRect().right).toBeLessThanOrEqual(
        button('Cancel').getBoundingClientRect().left,
      )
      expect(across(done.getBoundingClientRect(), pencil)).toBe(false)
    })
  }
})
