// A Thing's page mounted at /things/:id over a mocked API, for the specs of
// what the page offers and does.
import { Toaster } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import type { Mock } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import ThingView from '../../src/views/things/ThingView.vue'

export const LAMP = '019f0000-0000-7000-8000-0000000000e1'

export function thing(overrides: Record<string, unknown> = {}) {
  return {
    id: LAMP,
    parent_id: null,
    name: 'Lamp',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: 'IKEA',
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
    cover: null,
    photos_count: 0,
    documents_count: 0,
    contents_value: { inside: [], own: [], parts: [], total: [], unpriced: 0, with_self: [] },
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
    ...overrides,
  }
}

let pageRouter: ReturnType<typeof createRouter> | null = null
/** The router of the page last opened: to go to another Thing on the same page. */
export const thingPageRouter = () => {
  if (!pageRouter) throw new Error('no Thing page open')
  return pageRouter
}

export type PageApi = {
  getThing: Mock
  listThings: Mock
  thingEvents: Mock
  photos: Mock
  documents: Mock
  maintenance: Mock
}

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

/**
 * The page of `shown` (kept up to date by the caller's mocks), with a Toaster for its words.
 * `maintenance`: what the Maintenance card loads, none by default.
 */
export async function openThingPage(
  api: PageApi,
  shown: () => ReturnType<typeof thing>,
  maintenance: Record<string, unknown> = { items: [], spent: [], limit: 500 },
) {
  api.getThing.mockImplementation(async () => structuredClone(shown()))
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue(maintenance)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { render: () => h('p') } },
    ],
  })
  pageRouter = router
  await router.push(`/things/${shown().id}`)
  const wrapper = mount(
    { render: () => [h(Toaster), h('main', [h(RouterView)])] },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
  return wrapper
}

export const byLabel = (label: string) =>
  document.body.querySelector<HTMLElement>(`[aria-label="${label}"]`)
