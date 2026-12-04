// A workspace that holds places but no things yet: the dashboard counts the
// places as places (not as things) and shows them, not the "No things yet"
// welcome meant for an empty workspace.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingSummary } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const board = (things: number, places: number) => ({
  things,
  status_counts: { owned: things, wanted: 0, gone: 0 },
  places,
  top_level_places: places,
  added_last_7_days: things,
  recently_added: [],
  warranties_ending: [],
  maintenance_due: [],
  maintenance_due_count: 0,
  maintenance_overdue_count: 0,
  needs_attention_count: 0,
  needs_attention: [],
  classes: [],
  paid_by_currency: [],
})

const place = (id: string, name: string) => ({
  thing: {
    id: `019f0000-0000-7000-8000-0000000000${id}`,
    name,
    is_place: true,
    path: [],
    cover: null,
  } as unknown as ThingSummary,
  preview: [],
  descendants: 0,
})

/** Home's Counts, Recently added (of no thing) and Places, of these places. */
function home(places: ReturnType<typeof place>[]) {
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      countsGroup({ things: 0, places: places.length, wanted: 0, gone: 0, top: places.length }),
      builtin('recently_added'),
      builtin('places', false, { things: places.length, rows: places }),
    ]),
  )
}

let wrapper: ReturnType<typeof mount> | undefined

// The page's buttons, not those of a dialog it holds closed.
const buttons = (label: string) =>
  [...document.body.querySelectorAll('button')].filter(
    (one) => one.textContent?.trim() === label && !one.closest('dialog'),
  )
const openDialog = () => document.body.querySelector<HTMLElement>('dialog[open]')
async function press(button: HTMLButtonElement | undefined) {
  if (!button) throw new Error('no such button')
  button.click()
  await flushPromises()
}

afterEach(() => {
  workspaceStore.clear()
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function pageText() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    {
      template: '<router-view />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return document.body.textContent?.replace(/\s+/g, ' ') ?? ''
}

describe('dashboard with places only', () => {
  it('shows the places, not the empty-workspace welcome', async () => {
    api.dashboard.mockResolvedValue(board(0, 2))
    home([place('01', 'Garage'), place('02', 'Office')])

    const text = await pageText()

    expect(text).not.toContain('No things yet')
    expect(text).toContain('Its search finds nothing yet.')
    expect(text).toContain('Garage')
    // Beside its title, how many top-level places it lists.
    const places = document.querySelector('[data-card="places"] .ik-card__header')
    expect(places?.textContent?.replace(/\s+/g, ' ')).toContain('2 top level')
  })

  it('welcomes an empty workspace', async () => {
    api.dashboard.mockResolvedValue(board(0, 0))
    home([])

    expect(await pageText()).toContain('No things yet')
  })

  it("welcomes an owner's empty workspace with Add thing and the import, not a row of zeros", async () => {
    workspaceStore.sync({
      workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role: 'owner' }],
      default_workspace_id: 'w1',
    })
    api.dashboard.mockResolvedValue(board(0, 0))
    home([])

    expect(await pageText()).toContain('No things yet')
    // Nothing counted yet: no tiles of zeros over the welcome.
    expect(document.querySelectorAll('[data-card]')).toHaveLength(0)
    await press(buttons('Import from a file')[0])
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('What do you import?'))
    ;(document.querySelector('dialog[open]') as HTMLDialogElement).close()
    await flushPromises()
    await press(buttons('Add thing')[0])
    await vi.waitFor(() =>
      expect(openDialog()?.querySelector('[aria-label="Import from a file"]')).toBeTruthy(),
    )
  })

  it('gives a viewer of an empty workspace neither Add thing nor the import', async () => {
    workspaceStore.sync({
      workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role: 'viewer' }],
      default_workspace_id: 'w1',
    })
    api.dashboard.mockResolvedValue(board(0, 0))
    home([])

    expect(await pageText()).toContain('No things yet')
    expect(buttons('Add thing')).toHaveLength(0)
    expect(buttons('Import from a file')).toHaveLength(0)
  })
})
