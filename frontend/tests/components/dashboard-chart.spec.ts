// Chart cards on the dashboard: a search's Things per week, month or year,
// counted or added up. Money shows one currency at a time, the default first,
// switched with the chip in the card's corner; a bar opens the search
// narrowed to its period. Added from "Add card" → Chart (a preset fills it
// in), previewed while edited, saved at once.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { DashboardCard } from '../../src/api/contracts'
import DashboardChartCard from '../../src/components/dashboard/DashboardChartCard.vue'
import { chartPeriodQuery } from '../../src/lib/dashboard'
import { builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'
import { pressSaveKey } from './save-key'
import { asRole } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  previewDashboardChart: vi.fn(),
  createDashboardChart: vi.fn(),
  saveDashboardChart: vi.fn(),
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

const PERIODS = ['2026-09-01', '2026-10-01', '2026-11-01']

function spend(overrides: Partial<DashboardCard> = {}): DashboardCard {
  return {
    key: 'chart1',
    id: 'chart1',
    kind: 'chart',
    query: 'tag:tools',
    aggregate: 'sum',
    field: 'price',
    field_label: 'Price',
    title: 'Spend',
    column: 'wide',
    span: 'column',
    click_through: true,
    hidden: false,
    chart_by: 'bought',
    chart_step: 'month',
    chart_steps: 3,
    chart: {
      periods: PERIODS,
      things: 4,
      series: [
        { currency: 'EUR', values: ['30.00', '0.00', '135.00'], total: '165.00', things: 3 },
        { currency: 'UAH', values: ['900.00', '0.00', '0.00'], total: '900.00', things: 1 },
      ],
    },
    ...overrides,
  }
}

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
  vi.useRealTimers()
})

async function open(cards: DashboardCard[]) {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(dashboardsBody(true))
  api.dashboardCards.mockResolvedValue(cardsBody(cards, true))
  api.lists.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.placeTree.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  router = createRouter({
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

const dialog = () => document.querySelector('dialog[open], [role="dialog"]')
const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
const chartCard = () => document.querySelector('[data-card="chart1"]')

function button(label: string, within: ParentNode = document) {
  const found = [...within.querySelectorAll<HTMLButtonElement>('button, [role="radio"]')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}

/** Lets the preview's 300 ms pass and its answer arrive. */
async function settle() {
  await flushPromises()
  await vi.advanceTimersByTimeAsync(300)
  await flushPromises()
}

describe('a chart card', () => {
  it('shows the default currency first and another one picked on its chip', async () => {
    await open([spend()])
    expect(text(chartCard())).toContain('€165')
    expect(text(chartCard())).not.toContain('900')
    const chip = chartCard()?.querySelector<HTMLButtonElement>('button[aria-label^="Currency"]')
    if (!chip) throw new Error('No currency chip')
    chip.click()
    await flushPromises()
    const uah = [
      ...document.querySelectorAll<HTMLElement>('[role="option"], [role="menuitemradio"]'),
    ].find((el) => el.textContent?.trim() === 'UAH')
    if (!uah) throw new Error('No UAH option')
    uah.click()
    await flushPromises()
    expect(text(chartCard())).toContain('900')
    expect(text(chartCard())).not.toContain('€165')
  })

  it('opens its search narrowed to a bar’s period', async () => {
    await open([spend()])
    const bars = [...(chartCard()?.querySelectorAll<HTMLAnchorElement>('ol a') ?? [])]
    expect(bars).toHaveLength(3)
    bars[2]?.click()
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/things')
    expect(router.currentRoute.value.query.q).toBe('tag:tools bought:2026-11')
  })

  it('draws no links and no chip for a count without click-through', async () => {
    const count = spend({
      aggregate: 'count',
      field: null,
      field_label: null,
      click_through: false,
      chart: {
        periods: PERIODS,
        things: 2,
        series: [{ currency: null, values: ['0', '2', '0'], total: '2', things: 2 }],
      },
    })
    await open([count])
    expect(chartCard()?.querySelectorAll('a')).toHaveLength(0)
    // Each bar still reads as its period and value.
    const bars = [...(chartCard()?.querySelectorAll('ol [role="img"]') ?? [])]
    expect(bars.map((bar) => bar.getAttribute('aria-label'))).toEqual([
      'Sep 2026: 0',
      'Oct 2026: 2',
      'Nov 2026: 0',
    ])
    expect(chartCard()?.querySelector('button[aria-label^="Currency"]')).toBeNull()
    expect(text(chartCard()?.querySelector('strong'))).toBe('2')
    expect(text(chartCard())).toContain('bought in 3 months')
  })

  it('says its search no longer reads instead of drawing bars', async () => {
    await open([
      spend({ chart: { error: 'query', message: 'No list "Tools"', start: 0, end: 12 } }),
    ])
    expect(text(chartCard())).toContain('Its search no longer reads (No list "Tools")')
    expect(chartCard()?.querySelector('ol')).toBeNull()
  })

  it('says it took too long instead of drawing empty bars', async () => {
    await open([spend({ chart: { error: 'slow' } })])
    expect(text(chartCard())).toContain('took too long')
    expect(chartCard()?.querySelector('ol')).toBeNull()
  })
})

describe('a week bar', () => {
  it('reads as its seven days, across the end of a month', () => {
    expect(chartPeriodQuery('2026-09-28', 'week')).toBe('2026-09-28..2026-10-04')
    expect(chartPeriodQuery('2026-11-01', 'year')).toBe('2026')
  })
})

describe('the chart dialog', () => {
  it('adds a chart from the Spend per month preset, previewed first', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await open([countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }), builtin('places')])
    api.previewDashboardChart.mockResolvedValue({
      title: 'Spend per month',
      field_label: 'Price',
      unit: null,
      chart: spend().chart,
    })
    api.createDashboardChart.mockResolvedValue(spend({ title: 'Spend per month' }))
    button('Customize dashboard').click()
    await flushPromises()
    button('Add card').click()
    await flushPromises()
    button('Chart', dialog() ?? document).click()
    await settle()
    const start = dialog()?.querySelector<HTMLSelectElement>('select[aria-label="Start from"]')
    const preset = [...(start?.options ?? [])].find((one) => one.text === 'Spend per month')
    if (!start || !preset) throw new Error('No Spend per month to start from')
    start.value = preset.value
    start.dispatchEvent(new Event('change', { bubbles: true }))
    await settle()
    const body = {
      query: '',
      aggregate: 'sum',
      field: 'price',
      by: 'bought',
      step: 'month',
      steps: 12,
      title: 'Spend per month',
      icon: null,
      click_through: true,
    }
    expect(api.previewDashboardChart).toHaveBeenLastCalledWith(body, expect.anything())
    expect(text(dialog())).toContain('€165')

    button('Add', dialog() ?? document).click()
    await flushPromises()
    expect(api.createDashboardChart).toHaveBeenCalledWith('home', { kind: 'chart', ...body })
    expect(document.querySelector('[data-card="chart1"]')).not.toBeNull()
  })

  it('edits a chart in place: its pencil opens it, Save sends it whole', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await open([spend()])
    api.previewDashboardChart.mockResolvedValue({ title: 'Spend', chart: spend().chart })
    api.saveDashboardChart.mockResolvedValue(spend({ chart_step: 'year' }))
    button('Customize dashboard').click()
    await flushPromises()
    button('Edit Spend').click()
    await settle()
    // Month → Year, as the keyboard moves along the picker (a click inside its
    // field's label goes to the label's first control in happy-dom).
    dialog()
      ?.querySelector('[aria-label="Per"] [aria-checked="true"]')
      ?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
    await settle()
    button('Save', dialog() ?? document).click()
    await flushPromises()
    expect(api.saveDashboardChart).toHaveBeenCalledWith('chart1', {
      query: 'tag:tools',
      aggregate: 'sum',
      field: 'price',
      by: 'bought',
      step: 'year',
      steps: 3,
      title: 'Spend',
      icon: null,
      click_through: true,
    })
  })

  it('Ctrl+S saves an edited chart as Save does, and nothing while it is unchanged', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await open([spend()])
    api.previewDashboardChart.mockResolvedValue({ title: 'Spend', chart: spend().chart })
    api.saveDashboardChart.mockResolvedValue(spend({ chart_step: 'year' }))
    button('Customize dashboard').click()
    await flushPromises()
    button('Edit Spend').click()
    await settle()
    const per = dialog()?.querySelector('[aria-label="Per"] [aria-checked="true"]')
    expect(await pressSaveKey(per)).toBe(true)
    expect(api.saveDashboardChart).not.toHaveBeenCalled()
    per?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
    await settle()
    await pressSaveKey(dialog()?.querySelector('[aria-label="Per"] [aria-checked="true"]'))
    expect(api.saveDashboardChart).toHaveBeenCalledOnce()
    expect(api.saveDashboardChart.mock.calls[0]?.[1]).toMatchObject({ step: 'year' })
  })

  it('previews the chart with its open link exactly while “A bar opens its search” is ticked', async () => {
    await open([spend()])
    const link = (el: Element | null | undefined) =>
      el?.querySelector<HTMLAnchorElement>('a[aria-label="Open Spend"]') ?? null
    // The saved card's link, before Customize puts its title on its bar.
    const onCard = link(chartCard())?.getAttribute('href')
    expect(onCard).toBeTruthy()
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    api.previewDashboardChart.mockResolvedValue({ title: 'Spend', chart: spend().chart })
    button('Customize dashboard').click()
    await flushPromises()
    button('Edit Spend').click()
    await settle()
    const preview = () => dialog()?.querySelector('section[aria-label="Preview"]')
    const box = [
      ...(dialog()?.querySelectorAll<HTMLInputElement>('input[type="checkbox"]') ?? []),
    ].find((one) => text(one.closest('label')) === 'A bar opens its search for its period')
    if (!box) throw new Error('No A bar opens its search')
    expect(link(preview())?.getAttribute('href')).toBe(onCard)
    // Previewed, not followed: the dialog stays with its edits, and each bar
    // still reads as its period and value.
    expect(link(preview())?.closest('[inert]')).not.toBe(null)
    expect(preview()?.querySelectorAll('ol a')).toHaveLength(0)
    expect(preview()?.querySelectorAll('ol [role="img"]')).toHaveLength(3)

    box.click()
    await settle()
    expect(box.checked).toBe(false)
    expect(link(preview())).toBe(null)
    box.click()
    await settle()
    expect(link(preview())?.getAttribute('href')).toBe(onCard)
  })
})

describe('a chart card on its own', () => {
  const card = (chart: DashboardCard['chart'], step: 'month' | 'year' = 'month') => ({
    title: 'Spend',
    query: 'tag:tools',
    by: 'bought' as const,
    step,
    chart: chart ?? {},
    field: 'price',
    clickThrough: false,
  })
  function mountCard(props: ReturnType<typeof card>) {
    const local = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:p(.*)*', component: { template: '<i />' } }],
    })
    return mount(DashboardChartCard, {
      props,
      attachTo: document.body,
      global: { plugins: [local] },
    })
  }
  const bars = (root: Element) => [...root.querySelectorAll<HTMLElement>('ol [role="img"]')]

  it('keeps the currency picked when its cards are read again, and falls back when it is gone', async () => {
    const one = mountCard(card(spend().chart))
    one.element.querySelector<HTMLButtonElement>('button[aria-label^="Currency"]')?.click()
    await flushPromises()
    ;[...document.querySelectorAll<HTMLElement>('[role="option"], [role="menuitemradio"]')]
      .find((el) => el.textContent?.trim() === 'UAH')
      ?.click()
    await flushPromises()
    expect(text(one.element)).toContain('900')
    const again = spend().chart
    if (!again?.series?.[1]) throw new Error('No UAH series')
    again.series[1] = { ...again.series[1], total: '950.00', values: ['950.00', '0.00', '0.00'] }
    await one.setProps({ chart: again })
    expect(text(one.element)).toContain('950')
    await one.setProps({ chart: { ...again, series: again.series.slice(0, 1) } })
    expect(text(one.element)).toContain('€165')
    one.unmount()
  })

  it('names a yearly bar by its year once', () => {
    const one = mountCard(
      card(
        {
          periods: ['2025-01-01', '2026-01-01'],
          things: 1,
          series: [{ currency: 'EUR', values: ['0.00', '40.00'], total: '40.00', things: 1 }],
        },
        'year',
      ),
    )
    expect(bars(one.element).map((bar) => bar.getAttribute('aria-label'))).toEqual([
      '2025: €0',
      '2026: €40',
    ])
    one.unmount()
  })

  it('draws no bar for a period below zero and marks it', () => {
    const one = mountCard({
      ...card({
        periods: PERIODS,
        things: 3,
        series: [{ currency: null, unit: '°C', values: ['-5', '10', '0'], total: '5', things: 3 }],
      }),
      field: 'lab.temp',
    })
    const drawn = bars(one.element).map((bar) => bar.querySelector<HTMLElement>('.t-chart__bar'))
    expect(drawn.map((bar) => bar?.style.height)).toEqual(['0px', '100%', '0px'])
    expect(drawn[0]?.classList.contains('t-chart__bar--below')).toBe(true)
    expect(bars(one.element)[0]?.getAttribute('aria-label')).toBe('Sep 2026: -5 °C')
    one.unmount()
  })
})
