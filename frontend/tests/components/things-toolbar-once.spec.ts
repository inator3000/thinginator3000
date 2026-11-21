// The Things page's toolbar says each control once, whatever the width: one
// Sort (its field chip and direction picker) and one tree-or-cards toggle,
// both in the toolbar. The page used to draw a second Sort under the toolbar
// and a second toggle in the header for a phone, whose toolbar hid its
// trailing part; a screen reader and a keyboard met both copies.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  lists: vi.fn(),
  // The workspace's default search, as a workspace starts with it.
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingsView from '../../src/views/things/ThingsView.vue'

const thing = (name: string) => ({
  id: `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`,
  parent_id: null,
  name,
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
})

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  api.listThings.mockResolvedValue({
    items: [thing('batteries'), thing('box')],
    next_cursor: null,
    has_more: false,
    total: 2,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
})

afterEach(() => {
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** A phone: every `max-width` query matches. */
function phone() {
  const real = window.matchMedia.bind(window)
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) =>
    query.includes('max-width')
      ? Object.create(real(query), {
          matches: { value: true },
          addEventListener: { value: () => {} },
          removeEventListener: { value: () => {} },
        })
      : real(query),
  )
}

async function open() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: ThingsView }],
  })
  await router.push('/things')
  wrapper = mount(
    {
      template: '<router-view />',
    },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const header = () => document.body.querySelector('header') as HTMLElement
const toolbar = () =>
  document.body.querySelector('[aria-label="Search things"]')?.closest('.ik-filter-toolbar') ?? null
const all = (selector: string) => [...document.body.querySelectorAll(selector)]

/** The page's Sort and toggle, once each and in the toolbar, not in the header. */
function expectOnceEach() {
  const sortChips = all('button[aria-label^="Sort by"]')
  // One arrow, named by the direction it shows.
  const directions = all('.ik-sort-direction')
  const toggles = all('[aria-label="Tree, cards or table"]')
  expect(sortChips, 'Sort by').toHaveLength(1)
  expect(directions, 'Sort direction').toHaveLength(1)
  expect(toggles, 'Tree, cards or table').toHaveLength(1)
  expect(header().contains(toggles[0] ?? null), 'the toggle is not in the header').toBe(false)
  const bar = toolbar()
  expect(bar, 'one toolbar around the search').not.toBeNull()
  for (const control of [...sortChips, ...directions, ...toggles]) {
    expect(bar?.contains(control), 'in the toolbar').toBe(true)
  }
}

describe('the Things toolbar', () => {
  it('on a phone: Sort once and the tree-or-cards toggle once, both in the toolbar', async () => {
    phone()
    await open()
    expectOnceEach()
  })

  it('on a desktop: the same, once each', async () => {
    await open()
    expectOnceEach()
  })
})
