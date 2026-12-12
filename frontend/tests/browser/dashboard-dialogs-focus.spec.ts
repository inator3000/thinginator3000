// The dashboard's dialogs open with the focus inside them, on their first
// control, so Tab and a screen reader start in the dialog: Add card, Edit
// card, a group of tiles, a chart, Edit as text and Import, each opened a second time
// as the page opens them (mounted all along, the form from the last time
// swapped for a Loading while it reads again), and Mark done from
// Maintenance due. They once opened with the focus on the page's `<body>`
// behind the dialog. Mark done's Done also stays where the focus goes back
// to: it read the entry as a spinner that could not hold the focus, and
// after Escape the focus was at the top of the page, not on the row.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { type Component, defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import type { DashboardCard } from '../../src/api/contracts'
import { builtin, cardsBody, dashboardsBody } from '../components/dashboard-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  lists: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  placeTree: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  previewDashboardCard: vi.fn(async () => ({
    title: 'Things',
    field_label: null,
    unit: null,
    result: { things: 3 },
  })),
  previewDashboardGroup: vi.fn(async () => ({ title: null, tiles: [] })),
  previewDashboardChart: vi.fn(async () => ({
    title: 'Things',
    chart: { buckets: [], lines: [] },
  })),
  dashboardDefinition: vi.fn(async () => ({ name: 'Home', cards: [] })),
  editDashboardDefinition: vi.fn(async () => ({
    definition: { name: 'Home', cards: [] },
    digest: 'read-digest',
    maxBytes: 1e6,
  })),
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  maintenanceSummary: vi.fn(),
  maintenance: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardCardDialog from '../../src/components/dashboard/DashboardCardDialog.vue'
import DashboardChartDialog from '../../src/components/dashboard/DashboardChartDialog.vue'
import DashboardGroupDialog from '../../src/components/dashboard/DashboardGroupDialog.vue'
import DashboardImportDialog from '../../src/components/dashboard/DashboardImportDialog.vue'
import DashboardJsonDialog from '../../src/components/dashboard/DashboardJsonDialog.vue'
import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const edited = {
  key: 'c1',
  id: 'c1',
  kind: 'query',
  title: 'GPUs',
  query: 'class:GPU',
  aggregate: 'count',
  column: 'narrow',
  click_through: true,
  hidden: false,
  result: { things: 3 },
} as DashboardCard

const home = { id: 'home', name: 'Home', scope: 'shared' }

const DIALOGS: [string, Component, Record<string, unknown>][] = [
  ['Add card', DashboardCardDialog, { card: null, dashboardId: 'home' }],
  ['Edit card', DashboardCardDialog, { card: edited, dashboardId: 'home' }],
  ['Group of tiles', DashboardGroupDialog, { card: null, dashboardId: 'home' }],
  ['Chart', DashboardChartDialog, { card: null, dashboardId: 'home' }],
  ['Edit as text', DashboardJsonDialog, { page: home, canAddShared: true }],
  ['Import', DashboardImportDialog, { canAddShared: true }],
]

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
}

/** Where the focus is: in the open dialog (and on what), or outside it. */
function focus() {
  const active = document.activeElement as HTMLElement | null
  const dialog = document.querySelector('dialog.ik-modal[open]')
  return {
    inDialog: !!(dialog && active && dialog.contains(active) && active !== dialog),
    tag: active?.tagName ?? null,
  }
}

describe('the dashboard dialogs, opened again', () => {
  for (const [name, dialog, props] of DIALOGS) {
    it(`${name}: opens with the focus on a control inside it`, async () => {
      await page.viewport(1280, 900)
      const show = ref(false)
      const Host = defineComponent({
        setup: () => () =>
          h(dialog, {
            ...props,
            show: show.value,
            'onUpdate:show': (v: boolean) => (show.value = v),
          }),
      })
      // The app's router: a card's preview draws its open link.
      const router = createRouter({
        history: createMemoryHistory(),
        routes: [{ path: '/:rest(.*)*', component: {} }],
      })
      wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
      await settle()
      for (const time of ['first', 'second']) {
        show.value = true
        await settle()
        expect(focus(), `${time} open`).toEqual({
          inDialog: true,
          tag: expect.not.stringMatching(/^DIALOG$/),
        })
        show.value = false
        await settle()
      }
    })
  }
})

const today = () => {
  const date = new Date()
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
}
const due = {
  id: 'e1',
  title: 'Dust filters',
  scheduled_on: today(),
  days_left: 0,
  cost: null,
  currency: null,
  thing: { id: 'a', name: 'eva-02', cover: null },
}
const entry = {
  id: 'e1',
  thing_id: 'a',
  series_id: null,
  title: 'Dust filters',
  state: 'planned',
  scheduled_on: today(),
  done_on: null,
  notes: '',
  cost: null,
  currency: null,
}

async function openBoard() {
  asRole('owner')
  api.dashboard.mockResolvedValue({
    things: 1,
    status_counts: { owned: 1, wanted: 0, gone: 0 },
    places: 0,
    top_level_places: 0,
    added_last_7_days: 0,
    recently_added: [],
    warranties_ending: [],
    warranty_soon_days: 30,
    maintenance_due: [],
    maintenance_due_count: 1,
    maintenance_overdue_count: 0,
    needs_attention_count: 0,
    needs_attention: [],
    classes: [],
    paid_by_currency: [],
  })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 1 })
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      builtin('maintenance_due', false, { things: 1, due: 1, overdue: 0, entries: [due] } as never),
    ]),
  )
  // Read slowly enough that Done shows its spinner.
  api.maintenance.mockImplementation(
    () => new Promise((resolve) => setTimeout(() => resolve({ items: [entry], series: [] }), 150)),
  )
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await settle()
}

describe('Mark done from Maintenance due', () => {
  for (const width of [1280, 390]) {
    it(`opens with the focus inside, and gives it back to Done, at ${width}`, async () => {
      await page.viewport(width, 900)
      await openBoard()
      const done = document.querySelector<HTMLButtonElement>(
        '[data-card="maintenance_due"] .ik-row__actions button',
      )!
      done.focus()
      expect(document.activeElement).toBe(done)
      await userEvent.keyboard('{Enter}')
      await settle()
      expect(document.querySelector('dialog.ik-modal[open]')?.textContent).toContain('Mark done')
      expect(focus(), 'open').toEqual({
        inDialog: true,
        tag: expect.not.stringMatching(/^DIALOG$/),
      })
      await userEvent.keyboard('{Escape}')
      await settle()
      expect(document.querySelector('dialog.ik-modal[open]')).toBeNull()
      const back = document.querySelector('[data-card="maintenance_due"] .ik-row__actions button')
      expect(document.activeElement, 'after Escape').toBe(back)
    })
  }

  // The entry cannot be read: no dialog, and the focus is still on Done.
  it('keeps the focus on Done when the entry cannot be read', async () => {
    await page.viewport(1280, 900)
    await openBoard()
    api.maintenance.mockImplementation(
      () => new Promise((_, reject) => setTimeout(() => reject(new Error('offline')), 150)),
    )
    const done = document.querySelector<HTMLButtonElement>(
      '[data-card="maintenance_due"] .ik-row__actions button',
    )!
    done.focus()
    await userEvent.keyboard('{Enter}')
    await settle()
    expect(document.querySelector('dialog.ik-modal[open]')).toBeNull()
    expect(document.activeElement).toBe(done)
  })
})
