// The built-in cards are query cards of a format: Recently added's photo
// tiles and Needs attention's "what is missing" rows show what the server
// found for the card's search, and every one of them opens the Edit card
// dialog, where its search, format and N change and the card follows.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { DashboardCard, ThingSummary } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'
import { pressSaveKey } from './save-key'
import { asRole } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  previewDashboardCard: vi.fn(),
  updateDashboardCard: vi.fn(),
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

const thing = (name: string, extra: Partial<ThingSummary> = {}) =>
  ({
    id: `019f0000-0000-7000-8000-${name.replace(/\W/g, '').padStart(12, '0').slice(-12)}`,
    name,
    status: 'owned',
    is_place: false,
    path: [],
    cover: null,
    tags: [],
    classes: [],
    missing_required: [],
    created_at: new Date().toISOString(),
    ...extra,
  }) as unknown as ThingSummary

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function open(cards: DashboardCard[]) {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }), ...cards]),
  )
  api.lists.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.placeTree.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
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

const card = (key: string) => document.querySelector<HTMLElement>(`[data-card="${key}"]`)
const text = (el: Element | null) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
const dialog = () => document.querySelector('dialog[open], [role="dialog"]')
function button(label: string) {
  const found = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}
function select(label: string): HTMLSelectElement {
  const found = dialog()?.querySelector<HTMLSelectElement>(`select[aria-label="${label}"]`)
  if (!found) throw new Error(`No ${label}`)
  return found
}
const picked = (el: HTMLSelectElement) => el.options[el.selectedIndex]?.text
/** Lets the dialog's preview (300 ms after the last change) be asked for. */
async function settle(change: () => void = () => undefined) {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  try {
    change()
    await flushPromises()
    await vi.advanceTimersByTimeAsync(300)
    await flushPromises()
  } finally {
    vi.useRealTimers()
  }
}

describe('the built-in formats', () => {
  it('shows Recently added as photo tiles, an owned thing added today saying so', async () => {
    await open([
      builtin('recently_added', false, {
        things: 2,
        rows: [{ thing: thing('Drill') }, { thing: thing('Lens', { status: 'wanted' }) }],
      }),
    ])
    const tiles = card('recently_added')
    expect(text(tiles)).toContain('Recently added')
    expect(text(tiles)).toContain('Drill')
    expect(text(tiles)).toContain('Lens')
    // Only the owned one's tile says the day it came.
    expect(text(tiles).match(/Today/g)).toHaveLength(1)
    const link = tiles?.querySelector<HTMLAnchorElement>('a[aria-label="Open Recently added"]')
    expect(link?.getAttribute('href')).toBe('/things?q=-is:place+sort:added:desc')
  })

  it('opens Places as the Things tree with every place', async () => {
    await open([
      builtin('places', false, {
        things: 1,
        rows: [{ thing: thing('Garage', { is_place: true }) }],
      }),
    ])
    const link = card('places')?.querySelector<HTMLAnchorElement>('a[aria-label="Open Places"]')
    // By the search terms, not an older ?view=, searched by alone as every
    // card's search is: the wanted and gone places too, as the Counts group
    // counts them.
    expect(link?.getAttribute('href')).toBe('/things?q=is:place+layout:tree')
  })

  it('says what each thing of Needs attention misses, and how many miss something', async () => {
    await open([
      builtin('needs_attention', false, {
        things: 3,
        rows: [
          { thing: thing('Hulk', { missing_required: ['Serial', 'PSU'] }) },
          { thing: thing('Bolt', { missing_required: ['CPU'] }) },
        ],
        has_classes: true,
      }),
    ])
    const shown = text(card('needs_attention'))
    expect(shown).toMatch(/Needs attention ?3/)
    expect(shown).toContain('Hulk · Serial +1 missing')
    expect(shown).toContain('Bolt · CPU missing')
  })

  it('opens Needs attention as the search of what it counts: its own with is:incomplete', async () => {
    await open([builtin('needs_attention', false, { things: 3, has_classes: true })])
    const link = card('needs_attention')?.querySelector<HTMLAnchorElement>(
      'a[aria-label="Open Needs attention"]',
    )
    const href = new URL(link?.getAttribute('href') ?? '', 'http://x')
    expect(href.pathname).toBe('/things')
    expect(href.searchParams.get('q')).toBe('status:owned is:incomplete')
  })

  it('tells an empty Needs attention apart from a workspace without classes', async () => {
    await open([builtin('needs_attention', false, { has_classes: true })])
    expect(text(card('needs_attention'))).toContain(
      'Each of its things has what its classes require.',
    )
    wrapper?.unmount()
    await open([builtin('needs_attention')])
    expect(text(card('needs_attention'))).toContain(
      'Classes say what a thing needs (a Server needs a PSU).',
    )
  })
})

describe('Edit card on a built-in card', () => {
  const due = (entries: { title: string; thing: ThingSummary }[]) =>
    entries.map((one, index) => ({
      id: `019f0000-0000-7000-8000-00000000e00${index}`,
      title: one.title,
      scheduled_on: '2026-11-20',
      cost: null,
      currency: null,
      thing: one.thing,
    }))

  it('changes its search, and the card shows what the new one finds', async () => {
    const boiler = thing('Boiler')
    const car = thing('Car')
    const before = builtin('maintenance_due', false, {
      things: 2,
      due: 2,
      entries: due([
        { title: 'Oil', thing: car },
        { title: 'Burner', thing: boiler },
      ]),
    })
    await open([before])
    button('Customize dashboard').click()
    await flushPromises()
    api.previewDashboardCard.mockResolvedValue({
      title: 'Maintenance due',
      field_label: null,
      unit: null,
      result: { things: 1, due: 1, overdue: 0, entries: due([{ title: 'Burner', thing: boiler }]) },
    })
    await settle(() => button('Edit Maintenance due').click())
    expect(picked(select('Show'))).toBe('Maintenance due')
    const search = dialog()?.querySelector<HTMLInputElement>('input[aria-label="Search"]')
    expect(search?.value).toBe('status:owned')

    await settle(() => {
      if (!search) throw new Error('No search')
      search.value = 'boiler'
      search.dispatchEvent(new Event('input', { bubbles: true }))
    })
    expect(api.previewDashboardCard).toHaveBeenLastCalledWith(
      {
        kind: 'query',
        query: 'boiler',
        aggregate: 'due',
        field: null,
        top_n: 8,
        title: 'Maintenance due',
        icon: null,
        click_through: true,
        column: 'narrow',
      },
      expect.anything(),
    )
    expect(text(dialog())).toContain('Burner')
    expect(text(dialog())).not.toContain('Oil')

    api.updateDashboardCard.mockResolvedValue({
      ...before,
      query: 'boiler',
      result: { things: 1, due: 1, overdue: 0, entries: due([{ title: 'Burner', thing: boiler }]) },
    })
    button('Save').click()
    await flushPromises()
    expect(api.updateDashboardCard).toHaveBeenCalledWith('maintenance_due', {
      query: 'boiler',
      aggregate: 'due',
      field: null,
      top_n: 8,
      title: 'Maintenance due',
      icon: null,
      click_through: true,
    })
    button('Done').click()
    await flushPromises()
    expect(text(card('maintenance_due'))).toContain('Burner')
    expect(text(card('maintenance_due'))).not.toContain('Oil')
  })

  it('Edit card: Ctrl+S saves the changed search as Save does, and nothing while unchanged', async () => {
    const before = builtin('maintenance_due', false, { things: 0, due: 0, entries: [] })
    await open([before])
    button('Customize dashboard').click()
    await flushPromises()
    api.previewDashboardCard.mockResolvedValue({
      title: 'Maintenance due',
      field_label: null,
      unit: null,
      result: { things: 0, due: 0, overdue: 0, entries: [] },
    })
    await settle(() => button('Edit Maintenance due').click())
    const search = dialog()?.querySelector<HTMLInputElement>('input[aria-label="Search"]')
    expect(await pressSaveKey(search)).toBe(true)
    expect(api.updateDashboardCard).not.toHaveBeenCalled()
    await settle(() => {
      search!.value = 'boiler'
      search!.dispatchEvent(new Event('input', { bubbles: true }))
    })
    api.updateDashboardCard.mockResolvedValue({ ...before, query: 'boiler' })
    await pressSaveKey(search)
    expect(api.updateDashboardCard).toHaveBeenCalledOnce()
    expect(api.updateDashboardCard.mock.calls[0]?.[1]).toMatchObject({ query: 'boiler' })
  })

  it('offers every format, which shows so many by no field', async () => {
    await open([builtin('classes', false, { classes: [], class_count: 0 })])
    button('Customize dashboard').click()
    await flushPromises()
    api.previewDashboardCard.mockResolvedValue({
      title: 'Classes',
      field_label: null,
      unit: null,
      result: { things: 0, rows: [] },
    })
    await settle(() => button('Edit Classes').click())
    const show = select('Show')
    expect([...show.options].map((one) => one.text)).toEqual([
      'Count',
      'Sum',
      'Average',
      'Top N',
      'Rows',
      'Photo tiles',
      'Places',
      'Warranty ends',
      'Maintenance due',
      'Missing fields',
      'Classes',
    ])
    await settle(() => {
      show.value = [...show.options].find((one) => one.text === 'Places')?.value ?? ''
      show.dispatchEvent(new Event('change', { bubbles: true }))
    })
    expect(dialog()?.querySelector('select[aria-label="Field"]')).toBeNull()
    expect(dialog()?.querySelector('[aria-label="How many"]')).not.toBeNull()
    expect(api.previewDashboardCard).toHaveBeenLastCalledWith(
      expect.objectContaining({ aggregate: 'places', field: null, top_n: 6, column: 'wide' }),
      expect.anything(),
    )
  })
})
