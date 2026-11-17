// The dashboard's layout: the workspace's order of its cards, built-in ones
// and cards from lists, some hidden. Without a saved layout it is the page
// as it always was (counts on top, Recently added and Places beside the
// rest); owners and editors put cards in order, hide them and add cards from
// lists in Customize, and Done saves it for everyone; a viewer sees it.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator/ui-kit/api'
import type { DashboardCard } from '../../src/api/contracts'
import { asRole, type Role } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  previewDashboardCard: vi.fn(),
  createDashboardCard: vi.fn(),
  deleteDashboardCard: vi.fn(),
  lists: vi.fn(),
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const BUILTINS = [
  'counts',
  'recently_added',
  'places',
  'paid',
  'warranties_ending',
  'maintenance_due',
  'needs_attention',
  'classes',
] as const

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
  paid_by_currency: [{ currency: 'EUR', total: '120.00', things: 1 }],
}

const builtin = (key: (typeof BUILTINS)[number], hidden = false): DashboardCard => ({
  key,
  kind: 'builtin',
  builtin_key: key,
  hidden,
})

const servers = { id: 'l1', name: 'Servers', kind: 'dynamic' as const }

const sumCard: DashboardCard = {
  key: 'c1',
  kind: 'list',
  id: 'c1',
  list: servers,
  aggregate: 'sum',
  field: 'price',
  field_label: 'Price',
  title: 'Servers',
  hidden: false,
  result: {
    things: 9,
    valued: 7,
    lines: [
      { currency: 'EUR', amount: '1240.00', things: 5 },
      { currency: 'USD', amount: '320.00', things: 2 },
    ],
  },
}

const thingSummary = {
  parent_id: null,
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
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
} as unknown as NonNullable<NonNullable<DashboardCard['result']>['rows']>[number]['thing']

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** A screen `wide` (from 1024px: two columns) or a phone's. */
function screen(wide: boolean) {
  const real = window.matchMedia.bind(window)
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => {
    const result = real(query)
    if (!query.includes('min-width: 1024px')) return result
    return Object.create(result, {
      matches: { value: wide },
      addEventListener: { value: () => {} },
      removeEventListener: { value: () => {} },
    })
  })
}

async function open(
  cards: DashboardCard[] = BUILTINS.map((key) => builtin(key)),
  { role = 'owner' as Role, wide = true, summary = board } = {},
) {
  asRole(role)
  screen(wide)
  api.dashboard.mockResolvedValue(summary)
  api.places.mockResolvedValue({ items: [] })
  api.dashboardCards.mockResolvedValue({ cards, can_edit: role !== 'viewer' })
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

/** The cards on the page: above the columns, then each column's, by key. */
function arrangement() {
  const top = [...document.querySelectorAll<HTMLElement>('[data-card]')]
    .filter((el) => !el.parentElement?.closest('[data-column]'))
    .map((el) => el.dataset.card)
  const column = (name: string) =>
    [
      ...document.querySelectorAll<HTMLElement>(
        `[data-column="${name}"]:not([style*="display: none"]) > [data-card]`,
      ),
    ].map((el) => el.dataset.card)
  return { top, main: column('main'), side: column('side') }
}

function button(label: string) {
  const found = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}

/** Every card on the page, in the order a reader meets them. */
const onPage = () =>
  [...document.querySelectorAll<HTMLElement>('[data-card]')]
    .filter(
      (el) =>
        el.closest('[data-column]:not([style*="display: none"])') || !el.closest('[data-column]'),
    )
    .map((el) => el.dataset.card)

const card = (key: string) => document.querySelector<HTMLElement>(`[data-card="${key}"]`)
const text = (el: Element | null) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''

describe('the dashboard layout', () => {
  it('is the page it always was without a saved layout: counts on top, two columns', async () => {
    await open()
    expect(arrangement()).toEqual({
      top: ['counts'],
      main: ['recently_added', 'places'],
      // Maintenance due has nothing due: left out, as before.
      side: ['paid', 'warranties_ending', 'needs_attention', 'classes'],
    })
  })

  it('shows a phone the main column, then the side one, as the desktop reads', async () => {
    // Saved with the columns interleaved: What it cost before the counts,
    // Warranties ending between Recently added and Places.
    const order = [
      'paid',
      'counts',
      'recently_added',
      'warranties_ending',
      'places',
      'maintenance_due',
      'needs_attention',
      'classes',
    ] as const
    await open(
      order.map((key) => builtin(key)),
      { wide: false },
    )
    expect(onPage()).toEqual([
      'counts',
      'recently_added',
      'places',
      'paid',
      'warranties_ending',
      'needs_attention',
      'classes',
    ])
  })

  it('shows a viewer the shared layout, hidden cards left out, and no Customize', async () => {
    await open([sumCard, ...BUILTINS.map((key) => builtin(key, key === 'places'))], {
      role: 'viewer',
    })
    expect(arrangement().main).not.toContain('places')
    expect(arrangement().side[0]).toBe('c1')
    expect(() => button('Customize dashboard')).toThrow()
  })

  it('is the built-in one, without Customize, when the layout cannot be read', async () => {
    await open()
    wrapper?.unmount()
    api.dashboardCards.mockRejectedValue(new Error('offline'))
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
    expect(arrangement().main).toEqual(['recently_added', 'places'])
    expect(() => button('Customize dashboard')).toThrow()
    button('Add thing')
  })

  it('says an average of a number field with its unit, and the top N by it', async () => {
    const avg: DashboardCard = {
      ...sumCard,
      key: 'c3',
      id: 'c3',
      aggregate: 'avg',
      field: 'server.ram',
      field_label: 'RAM',
      unit: 'GB',
      result: { things: 9, valued: 7, amount: '64', unit: 'GB' },
    }
    const top: DashboardCard = {
      ...avg,
      key: 'c4',
      id: 'c4',
      aggregate: 'top',
      top_n: 2,
      title: 'Most RAM',
      result: {
        things: 9,
        rows: [
          { thing: { ...thingSummary, id: 't1', name: 'Hulk' }, value: '128', currency: null },
          { thing: { ...thingSummary, id: 't2', name: 'Atom' }, value: '64.5', currency: null },
        ],
      },
    }
    await open([...BUILTINS.map((key) => builtin(key)), avg, top])
    expect(text(card('c3'))).toContain('avg RAM 64 GB')
    expect(text(card('c3'))).toContain('7 of 9 with a value')
    expect(card('c4')?.querySelector('.ik-card__hint')?.textContent?.trim()).toBe('by RAM')
    expect(text(card('c4'))).toMatch(/Hulk.*128 GB.*Atom.*64\.5 GB/)
  })

  it('says a price sum per currency, with how many have no price', async () => {
    await open([...BUILTINS.map((key) => builtin(key)), sumCard])
    const shown = text(card('c1'))
    // One amount per currency, the default first, never added together.
    const amounts = [...(card('c1')?.querySelectorAll('.t-dash-list__item') ?? [])].map(text)
    expect(amounts).toEqual(['€1,240', '$320'])
    expect(shown).toContain('total')
    expect(shown).toContain('of 9 things · 2 without a price')
    expect(shown).toContain('prices are never converted')
    expect(card('c1')?.querySelector('a[href="/lists/l1"]')).not.toBeNull()
  })
})

describe('the dashboard header', () => {
  it('has no search field: the Things page searches', async () => {
    await open()
    expect(
      document.querySelector('[role="search"], input[type="search"], [role="searchbox"]'),
    ).toBe(null)
  })

  for (const wide of [true, false]) {
    it(`names the icon-only Customize button and its tooltip (${wide ? 'desktop' : 'phone'})`, async () => {
      await open(undefined, { wide })
      const customize = button('Customize dashboard')
      expect(customize.getAttribute('title')).toBe('Customize dashboard')
      // The pencil alone: no words beside it.
      expect(text(customize)).toBe('')
    })
  }
})

describe('Customize', () => {
  it('says nothing above the cards; each card names its own controls', async () => {
    await open()
    button('Customize dashboard').click()
    await flushPromises()
    expect(text(document.body)).not.toContain('Drag a card')
    // No notice of its own over the cards (a card or a dialog may have one).
    const notices = [...document.querySelectorAll('.ik-notice')].filter(
      (notice) => !notice.closest('[data-card], dialog'),
    )
    expect(notices).toEqual([])
    for (const label of ['Move Places', 'Move Places up', 'Move Places down', 'Hide Places']) {
      button(label)
    }
  })

  it('names each card once, on its bar, and gives the card its own title back on Done', async () => {
    await open([...BUILTINS.map((key) => builtin(key)), sumCard])
    api.saveDashboardLayout.mockImplementation(async (body) => ({
      cards: [...BUILTINS.map((key) => builtin(key)), sumCard].filter((one) =>
        body.order.includes(one.key),
      ),
      can_edit: true,
    }))
    const times = (key: string, title: string) => text(card(key)).split(title).length - 1
    // Every card with a header of its own (Counts has none), and a list's card.
    const titles = {
      recently_added: 'Recently added',
      places: 'Places',
      paid: 'What it cost',
      warranties_ending: 'Warranties ending',
      maintenance_due: 'Maintenance due',
      needs_attention: 'Needs attention',
      classes: 'Classes',
      c1: 'Servers',
    }
    // A card with nothing to say (nothing due) is left out until Customize.
    for (const [key, title] of Object.entries(titles))
      if (card(key)) expect(times(key, title)).toBe(1)

    button('Customize dashboard').click()
    await flushPromises()
    for (const [key, title] of Object.entries(titles)) {
      expect(times(key, title)).toBe(1)
      expect(text(card(key)?.querySelector('.t-dash-slot__bar') ?? null)).toContain(title)
    }

    button('Done').click()
    await flushPromises()
    for (const [key, title] of Object.entries(titles)) {
      if (!card(key)) continue
      expect(card(key)?.querySelector('.t-dash-slot__bar')).toBeNull()
      expect(times(key, title)).toBe(1)
    }
  })

  it('moves a card down its column, hides one, and Done saves the order for everyone', async () => {
    await open()
    api.saveDashboardLayout.mockImplementation(async (body) => ({
      cards: body.order.map((key: (typeof BUILTINS)[number]) =>
        builtin(key, body.hidden.includes(key)),
      ),
      can_edit: true,
    }))
    button('Customize dashboard').click()
    await flushPromises()
    // In Customize the counts stay above both columns, as on the page.
    expect(arrangement().top).toEqual(['counts'])
    expect(arrangement().main).toEqual(['recently_added', 'places'])
    button('Move Recently added down').click()
    await flushPromises()
    // Among its column's cards: past Places, not into the side column.
    expect(arrangement().main).toEqual(['places', 'recently_added'])
    button('Hide Classes').click()
    await flushPromises()
    expect(arrangement().side).not.toContain('classes')
    button('Show Classes')
    button('Done').click()
    await flushPromises()

    expect(api.saveDashboardLayout).toHaveBeenCalledWith({
      order: [
        'counts',
        'places',
        'recently_added',
        'paid',
        'warranties_ending',
        'maintenance_due',
        'needs_attention',
        'classes',
      ],
      hidden: ['classes'],
    })
    expect(arrangement()).toEqual({
      top: ['counts'],
      main: ['places', 'recently_added'],
      side: ['paid', 'warranties_ending', 'needs_attention'],
    })
  })

  it('moves the counts down from the top row into the main column, and back up', async () => {
    await open()
    button('Customize dashboard').click()
    await flushPromises()
    expect(button('Move Counts up').disabled).toBe(true)
    const down = button('Move Counts down')
    down.focus()
    down.click()
    await flushPromises()
    expect(arrangement()).toMatchObject({ top: [], main: ['recently_added', 'counts', 'places'] })
    // The focus follows the card into its new place.
    expect(document.activeElement).toBe(button('Move Counts down'))
    const up = button('Move Counts up')
    up.focus()
    up.click()
    await flushPromises()
    expect(arrangement()).toMatchObject({ top: ['counts'], main: ['recently_added', 'places'] })
    // Back in the top row, where it cannot go further up: on its Move down.
    expect(document.activeElement).toBe(button('Move Counts down'))
  })

  it('moves the counts out of the top row in an empty workspace too', async () => {
    // The page shows only the counts; Customize lays out every card as it
    // will be once there are Things, and Move down moves the counts.
    await open(undefined, { summary: { ...board, things: 0, places: 0, top_level_places: 0 } })
    expect(arrangement().top).toEqual(['counts'])
    button('Customize dashboard').click()
    await flushPromises()
    expect(arrangement()).toMatchObject({ top: ['counts'], main: ['recently_added', 'places'] })
    button('Move Counts down').click()
    await flushPromises()
    expect(arrangement()).toMatchObject({ top: [], main: ['recently_added', 'counts', 'places'] })
  })

  it('keeps the counts in the top row when an empty card is saved before them', async () => {
    // Nothing is due: the page leaves Maintenance due out, Customize shows it.
    const order = [
      'maintenance_due',
      ...BUILTINS.filter((key) => key !== 'maintenance_due'),
    ] as (typeof BUILTINS)[number][]
    await open(order.map((key) => builtin(key)))
    expect(arrangement()).toMatchObject({ top: ['counts'], main: ['recently_added', 'places'] })
    button('Customize dashboard').click()
    await flushPromises()
    expect(arrangement()).toMatchObject({ top: ['counts'], main: ['recently_added', 'places'] })
    expect(arrangement().side[0]).toBe('maintenance_due')
  })

  it('moves a card past its column neighbour though the other column sits between them', async () => {
    // Saved on a phone: What it cost between the counts and Recently added.
    const order = [
      'counts',
      'paid',
      ...BUILTINS.filter((key) => key !== 'counts' && key !== 'paid'),
    ]
    await open(order.map((key) => builtin(key as (typeof BUILTINS)[number])))
    api.saveDashboardLayout.mockResolvedValue({ cards: [], can_edit: true })
    button('Customize dashboard').click()
    await flushPromises()
    // The last card of its column goes no further down: not into the other one.
    expect(button('Move Places down').disabled).toBe(true)
    button('Move Recently added up').click()
    await flushPromises()
    button('Done').click()
    await flushPromises()
    expect(api.saveDashboardLayout.mock.calls[0]?.[0].order).toEqual([
      'recently_added',
      'paid',
      'counts',
      'places',
      'warranties_ending',
      'maintenance_due',
      'needs_attention',
      'classes',
    ])
  })

  it('moves a card on a phone among its column only, so the desktop agrees', async () => {
    const order = [
      'counts',
      'paid',
      ...BUILTINS.filter((key) => key !== 'counts' && key !== 'paid'),
    ]
    await open(
      order.map((key) => builtin(key as (typeof BUILTINS)[number])),
      { wide: false },
    )
    api.saveDashboardLayout.mockResolvedValue({ cards: [], can_edit: true })
    button('Customize dashboard').click()
    await flushPromises()
    expect(onPage()).toEqual([
      'counts',
      'recently_added',
      'places',
      'paid',
      'warranties_ending',
      'maintenance_due',
      'needs_attention',
      'classes',
    ])
    // Places, last of the main cards, and What it cost, first of the side
    // ones, sit next to each other on a phone; neither passes the other.
    expect(button('Move Places down').disabled).toBe(true)
    expect(button('Move What it cost up').disabled).toBe(true)
    button('Move Warranties ending up').click()
    await flushPromises()
    button('Move Recently added up').click()
    await flushPromises()
    expect(onPage()).toEqual([
      'recently_added',
      'counts',
      'places',
      'warranties_ending',
      'paid',
      'maintenance_due',
      'needs_attention',
      'classes',
    ])
    button('Done').click()
    await flushPromises()
    expect(api.saveDashboardLayout.mock.calls[0]?.[0].order).toEqual([
      'recently_added',
      'warranties_ending',
      'counts',
      'places',
      'paid',
      'maintenance_due',
      'needs_attention',
      'classes',
    ])
  })

  it('puts the layout back and reads it again when another editor changed it meanwhile', async () => {
    await open()
    api.saveDashboardLayout.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 409 }),
        'The dashboard changed meanwhile',
        { detail: { code: 'dashboard.layout_stale' } },
        'PUT',
      ),
    )
    const theirs = [...BUILTINS.map((key) => builtin(key)), sumCard]
    button('Customize dashboard').click()
    await flushPromises()
    button('Move Places up').click()
    api.dashboardCards.mockResolvedValue({ cards: theirs, can_edit: true })
    button('Done').click()
    await flushPromises()

    expect(api.dashboardCards).toHaveBeenCalledTimes(2)
    expect(arrangement().main).toEqual(['recently_added', 'places'])
    expect(arrangement().side).toContain('c1')
  })

  it('adds a card from a list, its result previewed before Add', async () => {
    await open()
    api.lists.mockResolvedValue({
      items: [{ ...servers, item_count: 0 }],
    })
    api.classes.mockResolvedValue({
      items: [
        {
          id: 'k1',
          name: 'Server',
          fields: [{ id: 'f1', name: 'RAM', type: 'number', unit: 'GB' }],
        },
      ],
    })
    api.previewDashboardCard.mockResolvedValue({
      title: 'Servers',
      field_label: null,
      unit: null,
      result: { things: 9 },
    })
    api.createDashboardCard.mockResolvedValue({
      ...sumCard,
      key: 'c2',
      id: 'c2',
      aggregate: 'count',
      field: null,
      field_label: null,
      result: { things: 9 },
    })
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      button('Customize dashboard').click()
      await flushPromises()
      button('Add card').click()
      await flushPromises()
      await vi.advanceTimersByTimeAsync(300)
      await flushPromises()
    } finally {
      vi.useRealTimers()
    }
    expect(api.previewDashboardCard).toHaveBeenLastCalledWith(
      // The list's own name is no title of the card's: null follows a renamed list.
      { list_id: 'l1', aggregate: 'count', field: null, top_n: null, title: null },
      expect.anything(),
    )
    const dialog = document.querySelector('dialog[open], [role="dialog"]')
    expect(text(dialog)).toContain('Preview')
    expect(text(dialog)).toContain('9 things')

    button('Add').click()
    await flushPromises()
    expect(api.createDashboardCard).toHaveBeenCalledWith({
      list_id: 'l1',
      aggregate: 'count',
      field: null,
      top_n: null,
      title: null,
    })
    expect(arrangement().side).toContain('c2')
  })
})
