// On a phone in Customize, Done stands beside the greeting and the date under
// it wraps. It wrapped before the week's number and left "47" alone on a line
// ("Fri, November 20, 2026 · week" / "47"); it now breaks inside the date and
// keeps "2026 · week 47" together (UI kit 1.82.3). Measured in Chromium with
// the kit's stylesheet and the page's, on the day it was seen.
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
  vi.useRealTimers()
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

async function customize() {
  const pinia = createPinia()
  setActivePinia(pinia)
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
  // The page's own 16px margin a side in the app on a phone.
  const host = document.createElement('div')
  host.style.paddingInline = '16px'
  document.body.append(host)
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: host, global: { plugins: [router, pinia] } },
  )
  await flushPromises()
  document.querySelector<HTMLButtonElement>('button[aria-label="Customize dashboard"]')?.click()
  await flushPromises()
  await settle()
}

/** The tops of the lines the date's text is laid out on, word by word. */
function dateWords() {
  const date = document.querySelector<HTMLElement>('.ik-dashboard-header__date')
  const text = date?.firstChild
  if (!date || !text || text.nodeType !== Node.TEXT_NODE) throw new Error('no date')
  const words: { word: string; top: number }[] = []
  for (const match of (text.textContent ?? '').matchAll(/\S+/g)) {
    const range = document.createRange()
    range.setStart(text, match.index)
    range.setEnd(text, match.index + match[0].length)
    words.push({ word: match[0], top: Math.round(range.getClientRects()[0].top) })
  }
  return words
}

describe('the dashboard date on a phone in Customize', () => {
  it('never leaves the week number alone on a line', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-20T15:00:00'))
    await page.viewport(390, 900)
    await customize()
    const words = dateWords()
    expect(words.map((one) => one.word).join(' ')).toContain('47')
    // The date does wrap there; otherwise this would prove nothing.
    expect(new Set(words.map((one) => one.top)).size, JSON.stringify(words)).toBeGreaterThan(1)
    const last = words.at(-1)
    const onItsLine = words.filter((one) => one.top === last?.top)
    expect(onItsLine.length, JSON.stringify(words)).toBeGreaterThan(1)
  })
})
