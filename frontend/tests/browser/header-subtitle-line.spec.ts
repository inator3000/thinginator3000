// A page's subtitle line under its title keeps its height whether it has
// words or not, so what stands under the header never moves. On
// /maintenance, History says "₴2,454 spent" and Upcoming said nothing:
// switching between them made the search and its toolbar jump by that line
// (Misaka). Held blank, it looked odd: Upcoming now says what it lists,
// "3 scheduled · 1 overdue". The same line held while it was loading, failed,
// had no spend or was filtered to nothing; and on Lists, Places and Classes, whose line
// is a count ("1 place", not "1 places"), before the count arrived and
// with nothing to count. An empty line is only room: a screen reader reads
// nothing in it. In Chromium with the kit's and the app's styles, at 1280
// and 390.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import type { Component } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import type { WorkspaceMaintenance } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  workspaceMaintenance: vi.fn(),
  maintenanceSummary: vi.fn(),
  places: vi.fn(),
  tags: vi.fn(),
  settings: vi.fn(),
  lists: vi.fn(),
  placeTree: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ClassesView from '../../src/views/classes/ClassesView.vue'
import ListsView from '../../src/views/lists/ListsView.vue'
import MaintenanceView from '../../src/views/maintenance/MaintenanceView.vue'
import PlacesView from '../../src/views/places/PlacesView.vue'

const id = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
const ENTRY = {
  id: id(101),
  thing_id: id(1),
  title: 'Oil change',
  notes: null,
  cost: '2454.00',
  currency: 'UAH',
  scheduled_on: '2026-11-25',
  done_on: null,
  skipped_on: null,
  state: 'planned',
  series_id: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  days_left: 7,
  series: null,
  thing: { id: id(1), name: 'Car', is_place: false, cover: null },
} as unknown as WorkspaceMaintenance
const SPENT = [{ currency: 'UAH', total: '2454.00' }]
const never = () => new Promise<never>(() => {})

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-18' })
  api.places.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
})

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
  await page.viewport(800, 600)
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function openAt(path: string, address: string, view: Component) {
  wrapper?.unmount()
  document.body.innerHTML = ''
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path, component: view },
      { path: '/:rest(.*)', component: { render: () => null } },
    ],
  })
  await router.push(address)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(RouterView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await document.fonts.load('14px Inter')
  await settle()
}

/** How tall the header stands: what is under it starts there. */
function headerHeight() {
  const header = document.querySelector('.ik-page-header')
  if (!header) throw new Error('no header')
  return header.getBoundingClientRect().height
}

/** The top of the maintenance toolbar's search. */
function toolbarTop() {
  const input = document.querySelector('input[aria-label="Search"]')
  if (!input) throw new Error('no search')
  return input.getBoundingClientRect().top
}

/** The subtitle's words as a screen reader has them: nothing under aria-hidden. */
function spokenSubtitle() {
  const line = document.querySelector('.ik-page-header__description')
  if (!line) return ''
  const copy = line.cloneNode(true) as Element
  for (const hidden of copy.querySelectorAll('[aria-hidden="true"]')) hidden.remove()
  // A no-break space is a character to a screen reader: keep it, trim the rest.
  return (copy.textContent ?? '').replace(/[ \t\r\n]+/g, ' ').replace(/^ | $/g, '')
}

for (const [width, height] of [
  [1280, 800],
  [390, 844],
] as const) {
  describe(`at ${width}`, () => {
    beforeEach(async () => {
      await page.viewport(width, height)
    })

    it('/maintenance keeps its toolbar where it is in every tab and state', async () => {
      const at = async (address: string, answer: () => Promise<unknown>) => {
        api.workspaceMaintenance.mockImplementation(answer)
        await openAt('/maintenance', address, MaintenanceView)
        return { top: toolbarTop(), header: headerHeight(), spoken: spokenSubtitle() }
      }
      const page1 =
        (items: WorkspaceMaintenance[], spent: unknown, scheduled: unknown = null) =>
        async () => ({ items, next_cursor: null, has_more: false, spent, scheduled })
      const counts = (matching: number, overdue: number, total: number) => ({
        matching,
        overdue,
        total,
      })

      const history = await at('/maintenance?view=history', page1([ENTRY], SPENT))
      expect(history.spoken).toBe('₴2,454 spent')

      const states = {
        'Upcoming, nothing due': await at('/maintenance', page1([], null, counts(0, 0, 0))),
        'Upcoming, an entry': await at('/maintenance', page1([ENTRY], null, counts(3, 1, 3))),
        'Upcoming, none overdue': await at('/maintenance', page1([ENTRY], null, counts(1, 0, 1))),
        'Upcoming, filtered to nothing': await at(
          '/maintenance?q=zzz',
          page1([], null, counts(0, 0, 5)),
        ),
        'Upcoming, filtered': await at(
          '/maintenance?due=overdue',
          page1([ENTRY], null, counts(2, 2, 5)),
        ),
        'History, nothing spent': await at('/maintenance?view=history', page1([ENTRY], null)),
        'History, empty': await at('/maintenance?view=history', page1([], [])),
        loading: await at('/maintenance', never),
        failed: await at('/maintenance?view=history', async () => {
          throw new Error('down')
        }),
      }
      const said: Record<keyof typeof states, string> = {
        'Upcoming, nothing due': 'Nothing scheduled',
        'Upcoming, an entry': '3 scheduled · 1 overdue',
        'Upcoming, none overdue': '1 scheduled',
        'Upcoming, filtered to nothing': '0 of 5 scheduled',
        'Upcoming, filtered': '2 of 5 scheduled · 2 overdue',
        'History, nothing spent': '',
        'History, empty': '',
        loading: '',
        failed: '',
      }
      for (const [state, seen] of Object.entries(states)) {
        expect(seen.top, `${state}: toolbar top`).toBe(history.top)
        expect(seen.header, `${state}: header height`).toBe(history.header)
        expect(seen.spoken, `${state}: read aloud`).toBe(said[state as keyof typeof states])
      }

      // Switched in place, as Misaka did: Upcoming, then History; both say something.
      api.workspaceMaintenance.mockImplementation(async (query: { view: string }) =>
        query.view === 'history'
          ? { items: [ENTRY], next_cursor: null, has_more: false, spent: SPENT, scheduled: null }
          : {
              items: [ENTRY],
              next_cursor: null,
              has_more: false,
              spent: null,
              scheduled: counts(3, 1, 3),
            },
      )
      await openAt('/maintenance', '/maintenance', MaintenanceView)
      const upcoming = toolbarTop()
      expect(spokenSubtitle()).toBe('3 scheduled · 1 overdue')
      const tab = [...document.querySelectorAll<HTMLElement>('[role="radio"]')].find(
        (node) => node.textContent?.trim() === 'History',
      )
      tab?.click()
      await settle()
      expect(spokenSubtitle()).toBe('₴2,454 spent')
      expect(toolbarTop(), 'Upcoming → History').toBe(upcoming)
    })

    for (const [name, path, view, mockLoad, filled, said] of [
      [
        'Lists',
        '/lists',
        ListsView,
        (answer: () => Promise<unknown>) => api.lists.mockImplementation(answer),
        { items: [{ id: id(301), kind: 'static', name: 'Garage', item_count: 2, shared: false }] },
        '1 list',
      ],
      [
        'Places',
        '/places',
        PlacesView,
        (answer: () => Promise<unknown>) => api.placeTree.mockImplementation(answer),
        {
          items: [
            {
              id: id(401),
              name: 'Home',
              parent_id: null,
              children_count: 0,
              descendants_count: 0,
              cover: null,
              contents_value: {
                inside: [],
                own: [],
                parts: [],
                total: [],
                unpriced: 0,
                with_self: [],
              },
            },
          ],
        },
        '1 place · 1 top level',
      ],
      [
        'Classes',
        '/classes',
        ClassesView,
        (answer: () => Promise<unknown>) => {
          api.builtinClasses.mockResolvedValue({ items: [] })
          api.classes.mockImplementation(answer)
        },
        { items: [{ id: id(501), name: 'Bike', fields: [], things_count: 1 }] },
        '1 custom class',
      ],
    ] as const) {
      it(`${name} keeps its header's height loading, empty and counted`, async () => {
        mockLoad(async () => filled)
        await openAt(path, path, view)
        const counted = headerHeight()
        expect(spokenSubtitle()).toBe(said)

        for (const [state, answer] of [
          ['loading', never],
          ['empty', async () => ({ items: [] })],
          [
            'failed',
            async () => {
              throw new Error('down')
            },
          ],
        ] as const) {
          mockLoad(answer)
          await openAt(path, path, view)
          expect(headerHeight(), `${name} ${state}`).toBe(counted)
          expect(spokenSubtitle(), `${name} ${state}: read aloud`).toBe('')
        }
      })
    }
  })
}
