// The dashboard whose pages or cards cannot be read says so above the
// built-in page it falls back to, with Try again; once they read, the
// member's own page, its strip and Customize are back. It once fell back
// without a word, so to the member their layout and pages looked gone.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator3000/ui-kit/api'
import type { DashboardCard } from '../../src/api/contracts'
import { cardsBody, countsGroup, dashboardsBody } from './dashboard-support'
import { asRole } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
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
  added_last_7_days: 3,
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

const own: DashboardCard = {
  key: 'mine',
  id: 'mine',
  kind: 'query',
  title: 'My servers',
  query: 'class:Server',
  aggregate: 'count',
  field: null,
  top_n: null,
  column: 'narrow',
  span: 'column',
  click_through: true,
  hidden: false,
  result: { things: 4 },
} as DashboardCard

const serverError = () => new ApiError(500, 'Internal Server Error', { detail: 'boom' })

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function mountPage() {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const text = () => document.body.textContent?.replace(/\s+/g, ' ') ?? ''
// The page's own notices, not those of a dialog it holds closed.
const notices = () =>
  [...document.querySelectorAll('.ik-notice')]
    .filter((el) => !el.closest('dialog'))
    .map((el) => el.textContent?.trim() ?? '')
const buttonNamed = (name: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) => el.textContent?.trim() === name || el.getAttribute('aria-label') === name,
  ) ?? null

describe('a dashboard whose pages cannot be read', () => {
  for (const [what, fail] of [
    ['its pages', () => api.dashboards.mockRejectedValueOnce(serverError())],
    ['its cards', () => api.dashboardCards.mockRejectedValueOnce(serverError())],
  ] as const) {
    it(`says so when ${what} fail, and Try again brings the member's page back`, async () => {
      api.dashboards.mockResolvedValue(dashboardsBody())
      api.dashboardCards.mockResolvedValue(cardsBody([countsGroup(board as never), own]))
      fail()
      await mountPage()

      // The built-in page under a word that it is the built-in one.
      expect(text()).not.toContain('My servers')
      const notice = notices().join(' ')
      expect(notice).toMatch(/could not be loaded/)
      expect(notice).toMatch(/built-in/)
      expect(buttonNamed('Customize dashboard')).toBeNull()
      const retry = buttonNamed('Try again')
      expect(retry).not.toBeNull()

      retry?.click()
      await flushPromises()

      expect(notices()).toEqual([])
      expect(text()).toContain('My servers')
      expect(buttonNamed('Customize dashboard')).not.toBeNull()
    })
  }

  it('says nothing of the kind when they load', async () => {
    api.dashboards.mockResolvedValue(dashboardsBody())
    api.dashboardCards.mockResolvedValue(cardsBody([own]))
    await mountPage()
    expect(notices()).toEqual([])
    expect(buttonNamed('Try again')).toBeNull()
  })
})
