// The Thing page is reused from one Thing to the next (a child tile, a breadcrumb).
// The next Thing must never show the previous one's children or history, also
// while its own lists are still loading or after they failed (Rei #3 r2).
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const GARAGE = '019f0000-0000-7000-8000-0000000000a1'
const DRILL = '019f0000-0000-7000-8000-0000000000a2'
const LADDER = '019f0000-0000-7000-8000-0000000000a3'

function thing(id: string, name: string, extra: Record<string, unknown> = {}) {
  return {
    id,
    parent_id: null,
    name,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    serial_number: null,
    purchased_at: null,
    price: null,
    currency: null,
    vendor: null,
    warranty_until: null,
    tags: [],
    notes: null,
    path: [],
    children_count: 0,
    descendants_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    applied_classes: [],
    details_shown: true,
    hidden_fields: [],
    builtin_fields: { details: [], purchase: [] },
    purchase_shown: true,
    slot: null,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
    ...extra,
  }
}

const never = () => new Promise<never>(() => {})
const garage = thing(GARAGE, 'Garage', { is_place: true, children_count: 2, descendants_count: 2 })
const drill = thing(DRILL, 'Drill', {
  parent_id: GARAGE,
  path: [{ id: GARAGE, name: 'Garage', is_place: true }],
})
const ladder = thing(LADDER, 'Ladder', { parent_id: GARAGE })

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingView from '../../src/views/things/ThingView.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openGarageThenDrill(drillLists: () => Promise<never>) {
  api.getThing.mockImplementation(async (id: string) => (id === GARAGE ? garage : drill))
  api.listThings.mockImplementation(async (query: { parent_id?: string }) =>
    query.parent_id === GARAGE
      ? { items: [{ ...drill }, { ...ladder }], next_cursor: null, has_more: false, total: 2 }
      : drillLists(),
  )
  api.thingEvents.mockImplementation(async (id: string) =>
    id === GARAGE
      ? {
          items: [
            {
              id: 'e1',
              thing_id: GARAGE,
              event_type: 'created',
              payload: { parent: null },
              created_by_id: null,
              created_at: '2026-10-19T10:00:00Z',
            },
          ],
          next_cursor: null,
          has_more: false,
        }
      : drillLists(),
  )
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${GARAGE}`)
  wrapper = mount(
    {
      // AppScaffold gives the real page these: its confirms and toasts need them.
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  expect(document.body.textContent).toContain('Ladder')
  expect(document.body.textContent).toContain('Added')

  await router.push(`/things/${DRILL}`)
  await flushPromises()
  expect(document.body.textContent).toContain('Drill')
}

describe('opening another Thing from a Thing', () => {
  it('shows none of the previous Thing while its own lists load', async () => {
    await openGarageThenDrill(never)
    const text = document.body.textContent ?? ''
    expect(text).not.toContain('Ladder')
    expect(text).not.toContain('Added')
    expect(text).not.toContain('Inside')
  })

  it('shows none of the previous Thing when its own lists fail', async () => {
    await openGarageThenDrill(() => Promise.reject(new Error('503 Service Unavailable')))
    await flushPromises()
    const text = document.body.textContent ?? ''
    expect(text).not.toContain('Ladder')
    expect(text).not.toContain('Added')
    expect(text).not.toContain('Inside')
  })
})
