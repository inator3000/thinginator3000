// The dashboard (v2): the workspace's "Home" and its cards in bands, a card
// across the row on its own and the others in a wide and a narrow column.
// Owners and editors put cards in order, between the columns and across the
// row, hide, duplicate and remove them and add cards from a search in
// Customize, each change saved for everyone at once; a viewer sees it.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator/ui-kit/api'
import { useDateTimePreferences } from '@inator/ui-kit/v2'
import type { DashboardCard } from '../../src/api/contracts'
import { BUILTIN_KEYS, builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'
import { asRole, type Role } from './workspace-role'

// The cards are read as of the browser's calendar day.
const TODAY = { query: { today: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) } }
const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  previewDashboardCard: vi.fn(),
  createDashboardCard: vi.fn(),
  duplicateDashboardCard: vi.fn(),
  deleteDashboardCard: vi.fn(),
  lists: vi.fn(),
  classes: vi.fn(),
  tags: vi.fn(),
  placeTree: vi.fn(),
  builtinClasses: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

type Key = (typeof BUILTIN_KEYS)[number]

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
  paid_by_currency: [{ currency: 'EUR', total: '120.00', things: 1 }],
}

const COUNTS = 'counts-id'
const counts = () => countsGroup({ things: 9, places: 1, wanted: 2, gone: 0, week: 3, top: 1 })
/** A workspace's Home as 0030 leaves one that never saved a layout. */
const home = () => [counts(), ...BUILTIN_KEYS.map((key) => builtin(key))]

const sumCard: DashboardCard = {
  key: 'c1',
  kind: 'query',
  id: 'c1',
  query: 'list:"Servers"',
  aggregate: 'sum',
  field: 'price',
  field_label: 'Price',
  title: 'Servers',
  column: 'narrow',
  span: 'column',
  click_through: true,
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
  vi.clearAllMocks()
})

async function mountPage() {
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

async function open(
  cards: DashboardCard[] = home(),
  { role = 'owner' as Role, summary = board } = {},
) {
  asRole(role)
  const canEdit = role !== 'viewer'
  api.dashboard.mockResolvedValue(summary)
  api.dashboards.mockResolvedValue(dashboardsBody(canEdit))
  api.dashboardCards.mockResolvedValue(cardsBody(cards, canEdit))
  await mountPage()
}

/** The bands top to bottom: a card across the row by its key, else each column's keys. */
function layout() {
  const keys = (el: Element | null) =>
    [...(el?.querySelectorAll<HTMLElement>(':scope > [data-card]') ?? [])].map(
      (one) => one.dataset.card,
    )
  const column = (band: Element, name: string) => {
    const el = band.querySelector<HTMLElement>(`[data-column="${name}"]`)
    return el && el.style.display !== 'none' ? keys(el) : []
  }
  return [...document.querySelectorAll('.t-dash-row, .t-cols')]
    .filter((el) => !el.closest('[data-card]'))
    .map((band) =>
      band.classList.contains('t-dash-row')
        ? keys(band)[0]
        : { wide: column(band, 'wide'), narrow: column(band, 'narrow') },
    )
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

/** Every card on the page, in the order a reader (and a phone) meets them. */
const onPage = () =>
  [...document.querySelectorAll<HTMLElement>('[data-card]')]
    .filter((el) => !el.closest('[data-column][style*="display: none"]'))
    .map((el) => el.dataset.card)

const card = (key: string) => document.querySelector<HTMLElement>(`[data-card="${key}"]`)
const text = (el: Element | null) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''

/** Chooses `item` in the menu the button `menu` opens (a card's ⋮). */
async function pick(menu: string, item: string) {
  const trigger = button(menu)
  trigger.click()
  await flushPromises()
  // The rows of the menu it opened: each card on the page has a menu of its own.
  const list = document.getElementById(trigger.getAttribute('aria-controls') ?? '') ?? document
  const found = [...list.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
    (el) => text(el) === item,
  )
  if (!found) throw new Error(`No ${item} in ${menu}`)
  found.click()
  await flushPromises()
}
const link = (el: Element | null, label: string) =>
  el?.querySelector<HTMLAnchorElement>(`a[aria-label="${label}"]`) ?? null
const dialog = () => document.querySelector('dialog[open], [role="dialog"]')

async function customize() {
  button('Customize dashboard').click()
  await flushPromises()
}

/** The server saving each layout it is sent, and answering with it. */
function serve(cards: DashboardCard[]) {
  api.saveDashboardLayout.mockImplementation(async (_id, body) => {
    const byKey = new Map(cards.map((one) => [one.key, one]))
    return cardsBody(
      body.cards.flatMap((place: Partial<DashboardCard> & { key: string }) => {
        const one = byKey.get(place.key)
        return one ? [{ ...one, ...place }] : []
      }),
    )
  })
}

async function done() {
  button('Done').click()
  await flushPromises()
}

/** The layout the server was sent last. */
const saved = () =>
  api.saveDashboardLayout.mock.lastCall?.[1].cards as {
    key: string
    column: string
    span: string
    hidden: boolean
  }[]

describe('the dashboard layout', () => {
  it('is the page it always was: Counts across the row, then the two columns', async () => {
    await open()
    expect(api.dashboardCards).toHaveBeenCalledWith('home', TODAY)
    expect(layout()).toEqual([
      COUNTS,
      {
        wide: ['recently_added', 'places'],
        // Maintenance due has nothing due: left out, as before.
        narrow: ['paid', 'warranties_ending', 'needs_attention', 'classes'],
      },
    ])
  })

  it('shows a phone each band, its wide column then its narrow one', async () => {
    // Saved with the columns interleaved: What it cost before Counts,
    // Warranties ending between Recently added and Places.
    const order: Key[] = ['recently_added', 'warranties_ending', 'places']
    await open([
      builtin('paid'),
      counts(),
      ...order.map((key) => builtin(key)),
      builtin('needs_attention'),
    ])
    expect(onPage()).toEqual([
      'paid',
      COUNTS,
      'recently_added',
      'places',
      'warranties_ending',
      'needs_attention',
    ])
  })

  it('shows a viewer the shared layout, hidden cards left out, its cards not customizable', async () => {
    await open([counts(), sumCard, ...BUILTIN_KEYS.map((key) => builtin(key, key === 'places'))], {
      role: 'viewer',
    })
    expect(layout()[1]).toMatchObject({ wide: ['recently_added'] })
    expect((layout()[1] as { narrow: string[] }).narrow[0]).toBe('c1')
    // Customize is there for pages of their own; the shared page's cards stay put.
    button('Customize dashboard').click()
    await flushPromises()
    expect(document.querySelector('.t-dash-slot__bar')).toBeNull()
    expect(() => button('Add card')).toThrow()
  })

  it('is the built-in one with the board’s counts, without Customize, when the cards cannot be read', async () => {
    asRole('owner')
    api.dashboard.mockResolvedValue(board)
    api.dashboards.mockRejectedValue(new Error('offline'))
    await mountPage()
    // The built-in cards of the board's figures; Places is not on the board.
    expect(layout()).toEqual([
      'counts',
      {
        wide: ['preset:added'],
        narrow: ['preset:paid', 'preset:warranties', 'preset:attention', 'preset:classes'],
      },
    ])
    // The tiles say the board's own figures, each opening its search.
    const tiles = text(card('counts'))
    expect(tiles).toMatch(/Things ?9 ?\+3 this week/)
    expect(tiles).toMatch(/Wanted ?2 ?to get later/)
    expect(card('counts')?.querySelector('a[href="/things?q=status:wanted+-is:place"]')).not.toBe(
      null,
    )
    expect(() => button('Customize dashboard')).toThrow()
    button('Add thing')
  })

  it('says an average of a number field with its unit, and the top N by it', async () => {
    const avg: DashboardCard = {
      ...sumCard,
      key: 'c3',
      id: 'c3',
      query: 'class:Server',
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
      column: 'wide',
      result: {
        things: 9,
        rows: [
          { thing: { ...thingSummary, id: 't1', name: 'Hulk' }, value: '128', currency: null },
          { thing: { ...thingSummary, id: 't2', name: 'Atom' }, value: '64.5', currency: null },
        ],
      },
    }
    await open([...home(), avg, top])
    expect(text(card('c3'))).toContain('avg RAM 64 GB')
    expect(text(card('c3'))).toContain('7 of 9 with a value')
    expect(card('c4')?.querySelector('.ik-card__hint')?.textContent?.trim()).toBe('by RAM')
    expect(text(card('c4'))).toMatch(/Hulk.*128 GB.*Atom.*64\.5 GB/)
    expect(layout()[1]).toMatchObject({ wide: ['recently_added', 'places', 'c4'] })
  })

  it('says a price sum per currency, with how many have no price, and opens its search', async () => {
    await open([...home(), sumCard])
    const shown = text(card('c1'))
    // One amount per currency, the default first, never added together.
    const amounts = [...(card('c1')?.querySelectorAll('.t-dash-list__item') ?? [])].map(text)
    expect(amounts).toEqual(['€1,240', '$320'])
    expect(shown).toContain('total')
    expect(shown).toContain('of 9 things · 2 without a price')
    expect(shown).toContain('prices are never converted')
    const open_ = link(card('c1'), 'Open Servers')
    expect(decodeURIComponent(open_?.getAttribute('href') ?? '')).toBe('/things?q=list:"Servers"')
  })

  it('opens nothing from a card whose click-through is off', async () => {
    await open([...home(), { ...sumCard, click_through: false }])
    expect(card('c1')).not.toBe(null)
    expect(link(card('c1'), 'Open Servers')).toBe(null)
  })

  it('says a list named in a card’s search is gone, and offers an editor Edit', async () => {
    const gone: DashboardCard = {
      ...sumCard,
      result: { error: 'query', message: 'There is no list "Servers"', start: 0, end: 14 },
    }
    api.lists.mockResolvedValue({ items: [] })
    api.classes.mockResolvedValue({ items: [] })
    api.tags.mockResolvedValue([])
    api.placeTree.mockResolvedValue({ items: [] })
    api.builtinClasses.mockResolvedValue({ items: [] })
    api.previewDashboardCard.mockResolvedValue({ title: 'Servers', result: sumCard.result })
    await open([...home(), gone])
    expect(text(card('c1'))).toContain('There is no list "Servers"')
    button('Edit card').click()
    await flushPromises()
    expect(text(dialog())).toContain('Edit card')
    expect(dialog()?.querySelector<HTMLInputElement>('input[aria-label="Search"]')?.value).toBe(
      'list:"Servers"',
    )
  })

  it('offers a viewer no Edit on a shared card whose list is gone', async () => {
    const gone: DashboardCard = {
      ...sumCard,
      result: { error: 'query', message: 'There is no list "Servers"', start: 0, end: 14 },
    }
    await open([...home(), gone], { role: 'viewer' })
    expect(text(card('c1'))).toContain('There is no list "Servers"')
    expect(() => button('Edit card')).toThrow()
  })
})

describe('the dashboard header', () => {
  it('has no search field: the Things page searches', async () => {
    await open()
    // (The Add card dialog, closed, has one of its own.)
    const fields = [
      ...document.querySelectorAll('[role="search"], input[type="search"], [role="searchbox"]'),
    ].filter((el) => !el.closest('dialog, [role="dialog"]'))
    expect(fields).toEqual([])
  })

  it('names the icon-only Customize button and its tooltip', async () => {
    await open()
    const customize = button('Customize dashboard')
    expect(customize.getAttribute('title')).toBe('Customize dashboard')
    // The pencil alone: no words beside it.
    expect(text(customize)).toBe('')
  })
})

describe('Customize', () => {
  it('says nothing above the cards; each card names its own controls', async () => {
    await open()
    await customize()
    expect(text(document.body)).not.toContain('Drag a card')
    // No notice of its own over the cards (a card or a dialog may have one).
    const notices = [...document.querySelectorAll('.ik-notice')].filter(
      (notice) => !notice.closest('[data-card], dialog'),
    )
    expect(notices).toEqual([])
    for (const label of [
      'Move Places',
      'Move Places up',
      'Move Places down',
      'Move Places to the narrow column',
      'Places across the row',
      'More for Places',
    ]) {
      button(label)
    }
  })

  it('names each card once, on its bar, and gives the card its own title back on Done', async () => {
    const cards = [...home(), sumCard]
    await open(cards)
    const times = (key: string, title: string) => text(card(key)).split(title).length - 1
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

    await customize()
    for (const [key, title] of Object.entries(titles)) {
      expect(times(key, title)).toBe(1)
      expect(text(card(key)?.querySelector('.t-dash-slot__bar') ?? null)).toContain(title)
    }
    // Counts has no title: its bar names its tiles.
    expect(text(card(COUNTS)?.querySelector('.t-dash-slot__bar') ?? null)).toContain(
      'Things · Places · Wanted · Gone',
    )

    await done()
    for (const [key, title] of Object.entries(titles)) {
      if (!card(key)) continue
      expect(card(key)?.querySelector('.t-dash-slot__bar')).toBeNull()
      expect(times(key, title)).toBe(1)
    }
  })

  it('saves every card’s place at once as a card moves down its column and one is hidden', async () => {
    const cards = home()
    await open(cards)
    serve(cards)
    await customize()
    button('Move Recently added down').click()
    await flushPromises()
    // Among its column's cards: past Places, not into the narrow column.
    expect(layout()[1]).toMatchObject({ wide: ['places', 'recently_added'] })
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    await pick('More for Classes', 'Hide')
    expect((layout()[1] as { narrow: string[] }).narrow).not.toContain('classes')
    button('Show Classes')
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(2)
    // Done only leaves Customize: everything is saved already.
    await done()
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(2)

    expect(api.saveDashboardLayout.mock.lastCall?.[0]).toBe('home')
    expect(saved().map((one) => one.key)).toEqual([
      COUNTS,
      'places',
      'recently_added',
      'paid',
      'warranties_ending',
      'maintenance_due',
      'needs_attention',
      'classes',
    ])
    expect(
      saved()
        .filter((one) => one.hidden)
        .map((one) => one.key),
    ).toEqual(['classes'])
    expect(saved()[0]).toEqual({ key: COUNTS, column: 'wide', span: 'row', hidden: false })
    expect(layout()).toEqual([
      COUNTS,
      {
        wide: ['places', 'recently_added'],
        narrow: ['paid', 'warranties_ending', 'needs_attention'],
      },
    ])
  })

  it('moves Counts below the columns and back up, the focus on the button pressed', async () => {
    await open()
    await customize()
    const name = 'Things · Places · Wanted · Gone'
    expect(button(`Move ${name} up`).disabled).toBe(true)
    const down = button(`Move ${name} down`)
    down.focus()
    down.click()
    await flushPromises()
    expect(layout()[0]).toMatchObject({ wide: ['recently_added', 'places'] })
    expect(layout()[1]).toBe(COUNTS)
    // The focus follows the card; at the bottom, it is on the way back up.
    expect(button(`Move ${name} down`).disabled).toBe(true)
    expect(document.activeElement).toBe(button(`Move ${name} up`))
    button(`Move ${name} up`).click()
    await flushPromises()
    expect(layout()[0]).toBe(COUNTS)
  })

  it('moves a card to the other column with its button and with the arrow keys on its handle', async () => {
    const cards = home()
    await open(cards)
    serve(cards)
    await customize()
    button('Move Places to the narrow column').click()
    await flushPromises()
    expect(layout()[1]).toEqual({
      wide: ['recently_added'],
      narrow: [
        'places',
        'paid',
        'warranties_ending',
        'maintenance_due',
        'needs_attention',
        'classes',
      ],
    })
    // The focus stays on the card's column button, now pointing back.
    expect(document.activeElement).toBe(button('Move Places to the wide column'))
    button('Move What it cost').dispatchEvent(
      new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }),
    )
    await flushPromises()
    expect(layout()[1]).toMatchObject({ wide: ['recently_added', 'paid'] })
    const place = (key: string) => saved().find((one) => one.key === key)
    expect(place('places')).toMatchObject({ column: 'narrow', span: 'column' })
    expect(place('paid')).toMatchObject({ column: 'wide', span: 'column' })
  })

  it('lays a card across the row, which closes the columns above it and opens new ones below', async () => {
    const cards = home()
    await open(cards)
    serve(cards)
    await customize()
    const across = button('What it cost across the row')
    expect(across.getAttribute('aria-pressed')).toBe('false')
    across.click()
    await flushPromises()
    expect(layout()).toEqual([
      COUNTS,
      { wide: ['recently_added', 'places'], narrow: [] },
      'paid',
      {
        wide: [],
        narrow: ['warranties_ending', 'maintenance_due', 'needs_attention', 'classes'],
      },
    ])
    expect(button('What it cost across the row').getAttribute('aria-pressed')).toBe('true')
    // Across the row it is in neither column.
    expect(() => button('Move What it cost to the wide column')).toThrow()
    expect(saved().find((one) => one.key === 'paid')).toMatchObject({ span: 'row' })
  })

  it('moves a card past its column neighbour though the other column sits between them', async () => {
    // Saved on a phone: What it cost between Counts and Recently added.
    const order: Key[] = ['paid', ...BUILTIN_KEYS.filter((key) => key !== 'paid')]
    const cards = [counts(), ...order.map((key) => builtin(key))]
    await open(cards)
    serve(cards)
    await customize()
    // The last card of its column goes no further down: not into the other one.
    expect(button('Move Places down').disabled).toBe(true)
    button('Move Recently added down').click()
    await flushPromises()
    expect(saved().map((one) => one.key)).toEqual([
      COUNTS,
      'paid',
      'places',
      'recently_added',
      'warranties_ending',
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
    await customize()
    api.dashboardCards.mockResolvedValue(cardsBody([...home(), sumCard]))
    button('Move Places up').click()
    await flushPromises()

    expect(api.dashboardCards).toHaveBeenCalledTimes(2)
    expect(layout()[1]).toMatchObject({ wide: ['recently_added', 'places'] })
    expect((layout()[1] as { narrow: string[] }).narrow).toContain('c1')
  })

  it('duplicates a card right after it, and removes one', async () => {
    // Servers first in the narrow column: its copy goes between it and What it cost.
    const all = [counts(), sumCard, ...BUILTIN_KEYS.map((key) => builtin(key))]
    await open(all)
    const copy = { ...sumCard, key: 'c9', id: 'c9' }
    api.duplicateDashboardCard.mockResolvedValue(copy)
    api.deleteDashboardCard.mockResolvedValue(undefined)
    const narrow = () => (layout()[1] as { narrow: string[] }).narrow.slice(0, 3)
    await customize()
    await pick('More for Servers', 'Duplicate')
    expect(api.duplicateDashboardCard).toHaveBeenCalledWith('c1')
    expect(narrow()).toEqual(['c1', 'c9', 'paid'])
    // It is on the dashboard already: Done leaves it there, in that place, saving nothing.
    await done()
    expect(narrow()).toEqual(['c1', 'c9', 'paid'])
    expect(api.saveDashboardLayout).not.toHaveBeenCalled()

    await customize()
    // Asked first (no ConfirmHost here: the browser's confirm()), and answered yes.
    const asked = vi.fn(() => true)
    vi.stubGlobal('confirm', asked)
    await pick('More for Servers', 'Remove')
    vi.unstubAllGlobals()
    expect(asked).toHaveBeenCalledTimes(1)
    expect(api.deleteDashboardCard).toHaveBeenCalledWith('c1')
    expect(card('c1')).toBe(null)
    expect(card('c9')).not.toBe(null)
  })

  it('adds a card from a search, its result previewed before Add', async () => {
    await open()
    api.lists.mockResolvedValue({ items: [] })
    api.classes.mockResolvedValue({ items: [] })
    api.tags.mockResolvedValue([])
    api.placeTree.mockResolvedValue({ items: [] })
    api.builtinClasses.mockResolvedValue({ items: [] })
    api.previewDashboardCard.mockResolvedValue({
      title: 'Things',
      field_label: null,
      unit: null,
      result: { things: 4 },
    })
    api.createDashboardCard.mockResolvedValue({
      ...sumCard,
      key: 'c2',
      id: 'c2',
      query: 'tag:server',
      aggregate: 'count',
      field: null,
      field_label: null,
      title: null,
      result: { things: 4 },
    })
    const body = {
      kind: 'query',
      query: 'tag:server',
      aggregate: 'count',
      field: null,
      top_n: null,
      title: null,
      icon: null,
      click_through: true,
      column: 'narrow',
    }
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      await customize()
      button('Add card').click()
      await flushPromises()
      const search = dialog()?.querySelector<HTMLInputElement>('input[aria-label="Search"]')
      if (!search) throw new Error('No search')
      search.value = 'tag:server'
      search.dispatchEvent(new Event('input', { bubbles: true }))
      await flushPromises()
      await vi.advanceTimersByTimeAsync(300)
      await flushPromises()
    } finally {
      vi.useRealTimers()
    }
    expect(api.previewDashboardCard).toHaveBeenLastCalledWith(body, expect.anything())
    expect(text(dialog())).toContain('Preview')
    expect(text(dialog())).toContain('4 things')

    button('Add').click()
    await flushPromises()
    expect(api.createDashboardCard).toHaveBeenCalledWith('home', body)
    expect((layout()[1] as { narrow: string[] }).narrow).toContain('c2')
  })
  it("previews a card as of the day that is today on the account's zone's clock", async () => {
    await open()
    api.lists.mockResolvedValue({ items: [] })
    api.classes.mockResolvedValue({ items: [] })
    api.tags.mockResolvedValue([])
    api.placeTree.mockResolvedValue({ items: [] })
    api.builtinClasses.mockResolvedValue({ items: [] })
    api.previewDashboardCard.mockResolvedValue({
      title: 'Things',
      field_label: null,
      unit: null,
      result: { things: 4 },
    })
    const prefs = useDateTimePreferences()
    // 00:30 on 21 Nov in Kyiv, the tests' zone; still 20 Nov in UTC, the account's.
    prefs.timeZone.value = 'UTC'
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] })
    vi.setSystemTime(new Date('2026-11-20T22:30:00Z'))
    try {
      await customize()
      button('Add card').click()
      await flushPromises()
      const search = dialog()?.querySelector<HTMLInputElement>('input[aria-label="Search"]')
      if (!search) throw new Error('No search')
      search.value = 'tag:server'
      search.dispatchEvent(new Event('input', { bubbles: true }))
      await flushPromises()
      await vi.advanceTimersByTimeAsync(300)
      await flushPromises()
    } finally {
      vi.useRealTimers()
      prefs.timeZone.value = null
    }
    expect(api.previewDashboardCard).toHaveBeenLastCalledWith(
      expect.objectContaining({ query: 'tag:server' }),
      expect.objectContaining({ query: { today: '2026-11-20' } }),
    )
  })

  it('sets the whole card from a preset, whatever the dialog held before', async () => {
    const top: DashboardCard = {
      ...sumCard,
      key: 'c4',
      id: 'c4',
      aggregate: 'top',
      field: 'server.ram',
      field_label: 'RAM',
      top_n: 3,
      title: 'Most RAM',
      column: 'wide',
      click_through: false,
      result: { things: 9, rows: [] },
    }
    await open([...home(), top])
    api.lists.mockResolvedValue({ items: [] })
    api.classes.mockResolvedValue({ items: [] })
    api.tags.mockResolvedValue([])
    api.placeTree.mockResolvedValue({ items: [] })
    api.builtinClasses.mockResolvedValue({ items: [] })
    api.previewDashboardCard.mockResolvedValue({
      title: 'x',
      field_label: null,
      unit: null,
      result: { things: 4 },
    })
    const last = () => api.previewDashboardCard.mock.lastCall?.[0]
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      await customize()
      button('Edit Most RAM').click()
      await flushPromises()
      const start = dialog()?.querySelector<HTMLSelectElement>('select[aria-label="Start from"]')
      if (!start) throw new Error('No Start from')
      const pick = async (label: string) => {
        const preset = [...start.options].find((one) => one.text === label)
        if (!preset) throw new Error(`No ${label} to start from`)
        start.value = preset.value
        start.dispatchEvent(new Event('change', { bubbles: true }))
        await flushPromises()
        await vi.advanceTimersByTimeAsync(300)
        await flushPromises()
      }
      // The RAM the card was ranked by is not what it cost, and it opens its search.
      await pick('What it cost')
      expect(last()).toMatchObject({
        aggregate: 'sum',
        field: 'price',
        top_n: null,
        click_through: true,
      })
      // The card's own 3 is not Recently changed's N.
      await pick('Recently changed')
      expect(last()).toMatchObject({ aggregate: 'rows', field: null, top_n: 10 })
    } finally {
      vi.useRealTimers()
    }
  })

  it('previews the card with its open link exactly while “Opens its search” is ticked', async () => {
    const ending: DashboardCard = {
      ...sumCard,
      key: 'c5',
      id: 'c5',
      query: 'status:owned sort:warranty',
      aggregate: 'warranty',
      field: null,
      top_n: 8,
      title: 'Ending',
      result: { things: 0, rows: [] },
    }
    await open([...home(), sumCard, ending])
    api.lists.mockResolvedValue({ items: [] })
    api.classes.mockResolvedValue({ items: [] })
    api.tags.mockResolvedValue([])
    api.placeTree.mockResolvedValue({ items: [] })
    api.builtinClasses.mockResolvedValue({ items: [] })
    const preview = () => dialog()?.querySelector('section[aria-label="Preview"]') ?? null
    const opens = () =>
      [...(dialog()?.querySelectorAll<HTMLInputElement>('input[type="checkbox"]') ?? [])].find(
        (box) => text(box.closest('label')) === 'Opens its search on the Things page',
      )
    // The saved cards' links, before Customize puts each title on its bar.
    const onPage = new Map(
      ['Open Servers', 'Open Ending'].map((label, index) => [
        label,
        link(card(index ? 'c5' : 'c1'), label)?.getAttribute('href'),
      ]),
    )
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      await customize()
      // A sum and a format card: each previews its link as the saved card shows it.
      for (const [edit, label, saved] of [
        ['Edit Servers', 'Open Servers', sumCard],
        ['Edit Ending', 'Open Ending', ending],
      ] as const) {
        api.previewDashboardCard.mockResolvedValue({
          title: saved.title,
          field_label: null,
          unit: null,
          result: saved.result,
        })
        button(edit).click()
        await flushPromises()
        await vi.advanceTimersByTimeAsync(300)
        await flushPromises()
        const onCard = onPage.get(label)
        expect(onCard, label).toBeTruthy()
        expect(link(preview(), label)?.getAttribute('href'), label).toBe(onCard)
        // Previewed, not followed: the dialog stays with its edits.
        expect(link(preview(), label)?.closest('[inert]'), label).not.toBe(null)

        const box = opens()
        if (!box) throw new Error('No Opens its search')
        box.click()
        await flushPromises()
        expect(box.checked).toBe(false)
        expect(link(preview(), label), label).toBe(null)
        box.click()
        await flushPromises()
        expect(link(preview(), label)?.getAttribute('href'), label).toBe(onCard)

        button('Cancel').click()
        await flushPromises()
      }
    } finally {
      vi.useRealTimers()
    }
  })

  /** Add card, then each step on the dialog, the preview's request after it. */
  async function addCard(steps: ((dialog: Element) => void)[]) {
    await open()
    api.lists.mockResolvedValue({ items: [] })
    api.classes.mockResolvedValue({ items: [] })
    api.tags.mockResolvedValue([])
    api.placeTree.mockResolvedValue({ items: [] })
    api.builtinClasses.mockResolvedValue({ items: [] })
    api.previewDashboardCard.mockResolvedValue({
      title: 'Things',
      field_label: null,
      unit: null,
      result: { things: 4, rows: [] },
    })
    const sent: unknown[] = []
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    try {
      await customize()
      button('Add card').click()
      await flushPromises()
      for (const step of steps) {
        api.previewDashboardCard.mockClear()
        step(dialog()!)
        await flushPromises()
        await vi.advanceTimersByTimeAsync(300)
        await flushPromises()
        sent.push(api.previewDashboardCard.mock.lastCall?.[0] ?? null)
      }
    } finally {
      vi.useRealTimers()
    }
    return sent
  }
  const showAs = (label: string) => (at: Element) => {
    const select = at.querySelector<HTMLSelectElement>('select[aria-label="Show"]')!
    select.value = [...select.options].find((one) => one.text === label)!.value
    select.dispatchEvent(new Event('change', { bubbles: true }))
  }
  const howMany = (n: number) => (at: Element) => {
    const input = at.querySelector<HTMLInputElement>('input[aria-label="How many"]')!
    input.value = String(n)
    input.dispatchEvent(new Event('input', { bubbles: true }))
    input.dispatchEvent(new Event('blur'))
  }

  it('starts How many at what the format shows on a new Home, and keeps a number the user set', async () => {
    const sent = await addCard([
      showAs('Photo tiles'),
      showAs('Places'),
      showAs('Rows'),
      howMany(15),
      showAs('Photo tiles'),
    ])
    expect(sent.map((body) => (body as { top_n: number }).top_n)).toEqual([10, 20, 10, 15, 15])
  })

  it('says a card shows 20 at most, and neither previews nor adds more, nor cuts it to 20', async () => {
    const sent = await addCard([showAs('Photo tiles'), howMany(25)])
    expect(sent).toEqual([expect.objectContaining({ aggregate: 'tiles', top_n: 10 }), null])
    expect(text(dialog())).toContain('A card shows 20 at most')
    expect(dialog()?.querySelector<HTMLInputElement>('input[aria-label="How many"]')?.value).toBe(
      '25',
    )
    expect(button('Add').disabled).toBe(true)
  })

  // Every built-in card, picked on any page: its search, its format and its
  // icon filled in as a new Home has it.
  it.each([
    ['Recently added', '-is:place sort:added:desc', 'tiles', null, 10, 'wide', null],
    ['Places', 'is:place !place sort:name', 'places', null, 20, 'wide', 'storage'],
    ['What it cost', 'status:owned', 'sum', 'price', null, 'narrow', 'price'],
    ['Warranties ending', 'status:owned sort:warranty', 'warranty', null, 8, 'narrow', null],
    ['Maintenance due', 'status:owned', 'due', null, 8, 'narrow', null],
    ['Needs attention', 'status:owned', 'missing', null, 5, 'narrow', 'warning'],
    ['Classes', '', 'classes', null, 6, 'narrow', 'categories'],
  ])(
    'starts a card from the %s preset',
    async (label, query, aggregate, field, topN, column, icon) => {
      await open()
      api.lists.mockResolvedValue({ items: [] })
      api.classes.mockResolvedValue({ items: [] })
      api.tags.mockResolvedValue([])
      api.placeTree.mockResolvedValue({ items: [] })
      api.builtinClasses.mockResolvedValue({ items: [] })
      api.previewDashboardCard.mockResolvedValue({
        title: label,
        field_label: null,
        unit: null,
        result: { things: 4 },
      })
      vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
      try {
        await customize()
        button('Add card').click()
        await flushPromises()
        const start = dialog()?.querySelector<HTMLSelectElement>('select[aria-label="Start from"]')
        const preset = [...(start?.options ?? [])].find((one) => one.text === label)
        if (!start || !preset) throw new Error(`No ${label} to start from`)
        start.value = preset.value
        start.dispatchEvent(new Event('change', { bubbles: true }))
        await flushPromises()
        await vi.advanceTimersByTimeAsync(300)
        await flushPromises()
      } finally {
        vi.useRealTimers()
      }
      expect(api.previewDashboardCard).toHaveBeenLastCalledWith(
        {
          kind: 'query',
          query,
          aggregate,
          field,
          top_n: topN,
          title: label,
          icon,
          click_through: true,
          column,
        },
        expect.anything(),
      )
    },
  )
})
