// Entering Customize moves no button from under the pointer: Done
// stands where the Customize button stood, Add card where Add thing stood.
// There is no Cancel: everything in Customize saves at once, so Done is
// the only way out. A press on Customize and then where it was is Done, not
// Add card. On a phone the page's action floats at the same place in both
// modes, and Done goes to a row of its own under the greeting, at its right
// edge, under Customize. A viewer customizes too but has no Add thing:
// Customize stood last, so Done does, and Add card stands before it.
// Measured in Chromium with the kit's stylesheet and the page's.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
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

async function open(role: 'owner' | 'viewer') {
  const pinia = createPinia()
  setActivePinia(pinia)
  // The greeting at its real length: "Good morning, jordan" leaves the header's
  // buttons no room beside it at 390.
  useAuthStore().applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'jordan',
    email: 'jordan@example.test',
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [],
    default_workspace_id: null,
  })
  asRole(role)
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

async function enter() {
  const customize = button('Customize dashboard')
  const sliders = customize.getBoundingClientRect()
  customize.click()
  await flushPromises()
  await settle()
  return sliders
}

/** Done where Customize was (at 390, its column on the row the buttons wrap to), and no Cancel. */
function expectDoneOver(sliders: DOMRect, width: number) {
  const done = button('Done')
  expect(done.className).toMatch(/primary/)
  const box = done.getBoundingClientRect()
  if (width > 767) expect(overlap(box, sliders)).toBe(true)
  else expect(across(box, sliders)).toBe(true)
  expect(overlap(button('Add card').getBoundingClientRect(), sliders)).toBe(false)
  expect(() => button('Cancel')).toThrow()
}

describe('the dashboard header entering Customize', () => {
  for (const [width, height] of [
    [1280, 900],
    [390, 844],
  ] as const) {
    it(`keeps Add card where Add thing was and Done where Customize was at ${width}`, async () => {
      await page.viewport(width, height)
      await open('owner')
      const addThing = button('Add thing').getBoundingClientRect()
      const sliders = await enter()

      const addCard = button('Add card').getBoundingClientRect()
      expect(addCard.right).toBeCloseTo(addThing.right, 0)
      expect(addCard.top).toBeCloseTo(addThing.top, 0)
      expectDoneOver(sliders, width)
    })

    it(`keeps Done where Customize was for a viewer, who has no Add thing, at ${width}`, async () => {
      await page.viewport(width, height)
      await open('viewer')
      expect(() => button('Add thing')).toThrow()
      expectDoneOver(await enter(), width)
    })
  }
  it('keeps the focus on the button that took the pressed one’s place, in and out', async () => {
    await page.viewport(1280, 900)
    for (const role of ['owner', 'viewer'] as const) {
      await open(role)
      button('Customize dashboard').focus()
      await enter()
      expect(document.activeElement, role).toBe(button('Done'))

      button('Done').click()
      await flushPromises()
      await settle()
      expect(document.activeElement, role).toBe(button('Customize dashboard'))
      wrapper?.unmount()
      wrapper = undefined
      document.body.innerHTML = ''
    }
  })
})
