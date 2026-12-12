// Every kind of card draws its own icon in its header when it has one: a
// format card (Warranties ending's shield gives way to it, Places, which
// has none, gains one), a chart, a group with a heading. Without one, or
// with a name the app does not have, each draws what it drew before.
import { flushPromises, mount } from '@vue/test-utils'
import { IconGlyph } from '@inator3000/ui-kit/v2'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { DashboardCard } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'
import { asRole } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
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

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

/** The dashboard with these cards; `offline`: its cards cannot be read, so the built-in ones show. */
async function open(cards: DashboardCard[], offline = false) {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  if (offline) api.dashboards.mockRejectedValue(new Error('offline'))
  else api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(cardsBody(cards))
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

const iconOf = (key: string) =>
  document.querySelector(`[data-card="${key}"] .ik-card__icon`) as HTMLElement | null
const drawing = (key: string) => iconOf(key)?.querySelector('svg')?.innerHTML ?? null
const emoji = (key: string) => iconOf(key)?.querySelector('.ik-icon-emoji')?.textContent ?? null

const chart = (key: string, icon: string | null): DashboardCard =>
  ({
    key,
    id: key,
    kind: 'chart',
    title: 'Spend',
    icon,
    query: '',
    aggregate: 'count',
    field: null,
    column: 'wide',
    span: 'column',
    click_through: false,
    hidden: false,
    chart_by: 'bought',
    chart_step: 'month',
    chart_steps: 3,
    chart: { periods: [], series: [], things: 0 },
  }) as DashboardCard

describe("a card's own icon in its header", () => {
  it('a format card draws it in place of its own, or gains one; without it, as before', async () => {
    const warranty = builtin('warranties_ending')
    await open([
      { ...warranty, key: 'w-own', id: 'w-own', icon: 'car' },
      { ...warranty, key: 'w-lost', id: 'w-lost', icon: 'hoverboard' },
      { ...warranty, key: 'w', id: 'w', icon: null },
      { ...builtin('places'), key: 'p-own', id: 'p-own', icon: '📦' },
      builtin('places'),
    ])
    expect(drawing('w')).toBeTruthy()
    expect(drawing('w-own')).toBeTruthy()
    expect(drawing('w-own')).not.toBe(drawing('w'))
    expect(drawing('w-lost')).toBe(drawing('w'))
    expect(emoji('p-own')).toBe('📦')
    expect(iconOf('places')).toBeNull()
  })

  it('a chart draws it in place of its bars; a group beside its heading', async () => {
    const group = countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 })
    await open([
      chart('bars', null),
      chart('own', '🚲'),
      { ...group, key: 'g-own', id: 'g-own', title: 'Lab', icon: 'tools' },
      { ...group, key: 'g', id: 'g', title: 'Lab', icon: null },
    ])
    expect(drawing('bars')).toBeTruthy()
    expect(emoji('own')).toBe('🚲')
    expect(drawing('g-own')).toBeTruthy()
    expect(iconOf('g')).toBeNull()
  })

  it('a Home whose cards cannot be read draws the built-in cards with their own icons, as a new Home has them', async () => {
    const glyph = (value: string) => {
      const one = mount(IconGlyph, { props: { value } })
      const tag = one.find('svg').element.innerHTML
      one.unmount()
      return tag
    }
    // Places is not among them: the board has no figures for it.
    const own = {
      'preset:paid': glyph('price'),
      'preset:attention': glyph('warning'),
      'preset:classes': glyph('categories'),
    }
    expect(new Set(Object.values(own)).size).toBe(3)
    await open([], true)
    for (const [key, tag] of Object.entries(own)) expect(drawing(key), key).toBe(tag)
    // The rest draw their kind's, as before.
    expect(iconOf('preset:added')).toBeNull()
    expect(drawing('preset:warranties')).toBe(glyph('warranty'))
  })

  it('a group without a title still draws its own icon, as its heading', async () => {
    const group = countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 })
    await open([
      { ...group, key: 'g-icon', id: 'g-icon', title: null, icon: '🔧' },
      { ...group, key: 'g-name', id: 'g-name', title: null, icon: 'tools' },
      { ...group, key: 'g-bare', id: 'g-bare', title: null, icon: null },
      { ...group, key: 'g-lost', id: 'g-lost', title: null, icon: 'hoverboard' },
    ])
    expect(emoji('g-icon')).toBe('🔧')
    expect(drawing('g-name')).toBeTruthy()
    // The glyph is hidden from a screen reader; the heading still says what it is.
    const heading = (key: string) =>
      document.querySelector(`[data-card="${key}"] h2`)?.textContent?.trim()
    expect(heading('g-icon')).toBe('🔧')
    expect(heading('g-name')).toBe('Tools')
    // Without one, or with a name the app does not have, no heading at all, as before.
    expect(document.querySelector('[data-card="g-bare"] .ik-card__header')).toBeNull()
    expect(document.querySelector('[data-card="g-lost"] .ik-card__header')).toBeNull()
  })
})
