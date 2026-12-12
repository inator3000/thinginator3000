// A Thing page lists Things in a class's slots and in Inside. One control
// sets the view (rows or cards) and the sort of every list: it sits on the
// first card that lists Things (the first class whose slots hold some), and
// on Inside only when no slot holds any. A slot's Things follow the sort as
// Inside's do, in the order the server sorts Inside by, and show the same
// figure beside each.
import { SelectChip } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const PC = '019f0000-0000-7000-8000-0000000000a1'
const RAM = '019f0000-0000-7000-8000-0000000000d3'
const COMPUTER = { id: '019f0000-0000-7000-8000-0000000000b1', name: 'Computer' }

function summary(n: number, name: string, extra: Record<string, unknown> = {}) {
  return {
    id: `019f0000-0000-7000-8000-0000000001${String(n).padStart(2, '0')}`,
    parent_id: PC,
    name,
    asset_id: null,
    asset_label: null,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    purchased_at: null,
    price: null,
    currency: null,
    warranty_until: null,
    tags: [],
    path: [{ id: PC, name: 'Desk PC' }],
    children_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    created_at: '2026-10-01T10:00:00Z',
    updated_at: '2026-10-01T10:00:00Z',
    ...extra,
  }
}

// Each sort orders them differently; a lower-case name sorts among the others.
const ram = [
  summary(10, 'Kingston 8GB', { slot_field_id: RAM, price: '30.00', currency: 'EUR' }),
  summary(11, 'adata 16GB', {
    slot_field_id: RAM,
    price: '27.50',
    quantity: 2,
    currency: 'EUR',
    warranty_until: '2027-01-10',
  }),
  summary(12, 'Corsair 32GB', { slot_field_id: RAM, price: null }),
]
const loose = [summary(20, 'USB cable'), summary(21, 'Allen key')]

function pc(children: typeof ram) {
  return {
    ...summary(0, 'Desk PC'),
    parent_id: null,
    path: [],
    children_count: children.length + loose.length,
    descendants_count: children.length + loose.length,
    serial_number: null,
    vendor: null,
    link: null,
    notes: null,
    classes: [COMPUTER],
    applied_classes: [
      {
        ...COMPUTER,
        description: null,
        fields: [
          {
            id: RAM,
            name: 'RAM',
            type: 'item',
            unit: null,
            required: false,
            value: null,
            missing: false,
            slot: {
              min: 0,
              max: 4,
              class_min: 0,
              class_max: 4,
              overridden: false,
              count: children.length,
              missing: 0,
              free: 4 - children.length,
              accepts_classes: [],
              children,
              off_class_ids: [],
            },
          },
        ],
      },
    ],
    details_shown: true,
    purchase_shown: true,
    builtin_fields: { details: [], purchase: [] },
    contents_value: { inside: [], own: [], parts: [], total: [], unpriced: 0, with_self: [] },
    slot: null,
    photos_count: 0,
    documents_count: 0,
  }
}

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  builtinClasses: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { ThingSummary } from '../../src/api/contracts'
import { sortThings } from '../../src/lib/view'
import ThingView from '../../src/views/things/ThingView.vue'
import ViewToggle from '../../src/components/ViewToggle.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

async function open(children = ram) {
  api.getThing.mockResolvedValue(pc(children))
  api.listThings.mockImplementation(async (params: { status?: string[] }) =>
    params.status?.includes('gone')
      ? empty
      : { items: loose, next_cursor: null, has_more: false, total: loose.length },
  )
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 20 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  api.builtinClasses.mockResolvedValue({ items: [] })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${PC}`)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

/** The page's cards by their heading. */
const card = (title: string) => {
  const found = wrapper!
    .findAll('.ik-card')
    .find((one) => one.find('.ik-card__header').text().startsWith(title))
  if (!found) throw new Error(`no card ${title}`)
  return found
}
/** The names a card lists, rows or tiles, in order. */
const names = (title: string) =>
  card(title)
    .findAll('.t-thing-row, .t-tile')
    .map((one) => one.text())
    .map((text) => [...ram, ...loose].find((thing) => text.includes(thing.name))?.name)
/** The cards with a view control (one in the heading's row, or under it where that is too narrow). */
const withControl = () =>
  wrapper!
    .findAll('.ik-card')
    .filter((one) => one.findComponent(ViewToggle).exists())
    .map((one) => one.find('.ik-card__title, .ik-card__header h2, .ik-card__header h3').text())
const lastInside = () =>
  api.listThings.mock.calls
    .map(([params]) => params)
    .filter((params) => !params.status?.includes('gone'))
    .at(-1)

describe("a Thing page's lists", () => {
  it('has one view and sort control, on the first class that lists Things', async () => {
    await open()
    expect(withControl()).toEqual(['Computer'])
    expect(card('Computer').findComponent(ViewToggle).exists()).toBe(true)
    expect(card('Computer').findComponent(SelectChip).exists()).toBe(true)
    expect(card('Inside').findComponent(ViewToggle).exists()).toBe(false)
    expect(card('Inside').findComponent(SelectChip).exists()).toBe(false)
  })

  it("keeps the control on Inside when no class's slot holds a Thing", async () => {
    await open([])
    expect(withControl()).toEqual(['Inside'])
    expect(card('Inside').findComponent(ViewToggle).exists()).toBe(true)
    expect(card('Inside').findComponent(SelectChip).exists()).toBe(true)
  })

  it("sorts a slot's Things as Inside's, and shows what they are sorted by", async () => {
    await open()
    // By name at first, a lower-case name among the rest.
    expect(names('Computer')).toEqual(['adata 16GB', 'Corsair 32GB', 'Kingston 8GB'])
    expect(lastInside()).toMatchObject({ sort: 'name', direction: 'asc' })

    card('Computer').findComponent(SelectChip).vm.$emit('update:modelValue', 'price')
    await flushPromises()
    // The dearest first by the line's total (2 × 27.50), no price last; Inside follows.
    expect(names('Computer')).toEqual(['adata 16GB', 'Kingston 8GB', 'Corsair 32GB'])
    expect(card('Computer').text()).toContain('€55')
    expect(card('Computer').text()).toContain('€30')
    expect(lastInside()).toMatchObject({ sort: 'price', direction: 'desc' })

    card('Computer').findComponent(SelectChip).vm.$emit('update:modelValue', 'warranty')
    await flushPromises()
    // The one ending soonest first; none after it, whichever way.
    expect(names('Computer')[0]).toBe('adata 16GB')
    expect(card('Computer').text()).toContain('10 Jan 2027')
    expect(lastInside()).toMatchObject({ sort: 'warranty', direction: 'asc' })
  })

  it('shows every list as cards once the control says so', async () => {
    await open()
    expect(card('Computer').findAll('.t-tile')).toHaveLength(0)
    card('Computer').findComponent(ViewToggle).vm.$emit('update:modelValue', 'cards')
    await flushPromises()
    expect(card('Computer').findAll('.t-tile')).toHaveLength(3)
    expect(card('Inside').findAll('.t-tile')).toHaveLength(2)
    expect(card('Computer').findAll('.t-thing-row')).toHaveLength(0)
  })
})

describe('a list sorted in the page', () => {
  it('orders names as the server does: accents, punctuation, і and ґ in place', () => {
    const named = [
      'ящик',
      'інструмент',
      'Кабель',
      'ґудзик',
      'дриль',
      'éclair',
      'eclair',
      'zz',
      '(spare) fan',
      'Fan',
    ].map((name, n) => summary(30 + n, name)) as unknown as ThingSummary[]
    // What PostgreSQL gives under en_US.UTF-8 for the same names.
    expect(sortThings(named, 'name', 'asc').map((thing) => thing.name)).toEqual([
      'eclair',
      'éclair',
      'Fan',
      '(spare) fan',
      'zz',
      'ґудзик',
      'дриль',
      'інструмент',
      'Кабель',
      'ящик',
    ])
  })

  const order = (field: 'price' | 'warranty', direction: 'asc' | 'desc') =>
    sortThings(ram as unknown as ThingSummary[], field, direction).map((thing) => thing.name)
  it('puts a Thing with no price or no warranty after the others, whichever way', () => {
    expect(order('price', 'asc')).toEqual(['Kingston 8GB', 'adata 16GB', 'Corsair 32GB'])
    expect(order('price', 'desc')).toEqual(['adata 16GB', 'Kingston 8GB', 'Corsair 32GB'])
    expect(order('warranty', 'desc').at(0)).toBe('adata 16GB')
  })

  it('sorts by the day bought as the server does: none last either way, a tie by name', () => {
    const bought = [
      summary(40, 'zeta', { purchased_at: '2025-05-01' }),
      summary(41, 'never'),
      summary(42, 'Alpha', { purchased_at: '2025-05-01' }),
      summary(43, 'old', { purchased_at: '2019-01-02' }),
    ] as unknown as ThingSummary[]
    const names = (direction: 'asc' | 'desc') =>
      sortThings(bought, 'bought', direction).map((thing) => thing.name)
    expect(names('desc')).toEqual(['Alpha', 'zeta', 'old', 'never'])
    expect(names('asc')).toEqual(['old', 'Alpha', 'zeta', 'never'])
  })

  it('sorts by the last edit as the server does, not by when each was added', () => {
    const edited = [
      summary(50, 'first', { updated_at: '2026-12-09T10:00:00Z' }),
      summary(51, 'second', { updated_at: '2026-12-01T10:00:00Z' }),
      summary(52, 'third', { updated_at: '2026-12-05T10:00:00Z' }),
    ] as unknown as ThingSummary[]
    const names = (direction: 'asc' | 'desc') =>
      sortThings(edited, 'changed', direction).map((thing) => thing.name)
    expect(names('desc')).toEqual(['first', 'third', 'second'])
    expect(names('asc')).toEqual(['second', 'third', 'first'])
  })
})
