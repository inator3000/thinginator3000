// The Things page says each thing once: the count at the head of the
// results (not under the title), one "Add thing" (a button in the row on a desktop, a floating one on a
// phone, never both), and no rows-or-cards toggle of its own: the toolbar
// holds the one toggle on every width.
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
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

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
// The page's controls: the closed Add thing form (a <dialog>) has an "Add thing" of its own.
const named = (root: ParentNode, name: string) =>
  [...root.querySelectorAll('button, a')].filter(
    (control) =>
      !control.closest('dialog') &&
      (control.getAttribute('aria-label') === name || control.textContent?.trim() === name),
  )

describe('the Things header', () => {
  it('on a desktop: the count once, one Add thing in the row, the toggle left to the toolbar', async () => {
    await open()
    expect(document.body.querySelector('h1')?.textContent?.trim()).toBe('Things')
    expect(header().textContent).not.toContain('2 things')
    expect(document.querySelector('.t-results__head')?.textContent).toContain('2 things')
    expect(document.body.textContent?.split('2 things').length).toBe(2)
    expect(named(document.body, 'Add thing')).toHaveLength(1)
    expect(header().contains(named(document.body, 'Add thing')[0] ?? null)).toBe(true)
    expect(header().querySelector('[aria-label="Rows or cards"]')).toBeNull()
  })

  it('on a phone: one Add thing, floating outside the header, the toggle left to the toolbar', async () => {
    phone()
    await open()
    const add = named(document.body, 'Add thing')
    expect(add).toHaveLength(1)
    expect(header().contains(add[0] ?? null)).toBe(false)
    expect(header().querySelector('[aria-label="Rows or cards"]')).toBeNull()
  })
})
