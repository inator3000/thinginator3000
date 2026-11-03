// The Thing page opens in view mode: what is recorded and nothing else — no
// card pencils, no empty fields, no empty cards. The header's "Edit mode"
// switch brings them all back; a Thing with nothing but a name opens in edit
// mode, and the next Thing the page shows starts in view mode again.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const LAMP = '019f0000-0000-7000-8000-0000000000e1'
const BARE = '019f0000-0000-7000-8000-0000000000e2'

function thing(overrides: Record<string, unknown> = {}) {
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
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
    ...overrides,
  }
}

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingView from '../../src/views/things/ThingView.vue'

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(things: Record<string, ReturnType<typeof thing>>, id: string) {
  api.getThing.mockImplementation(async (thingId: string) => things[thingId])
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${id}`)
  wrapper = mount(
    {
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
}

const visible = (node: Element | null) =>
  node instanceof HTMLElement && !node.closest('[style*="display: none"]')
const cardTitles = () =>
  [...document.body.querySelectorAll<HTMLElement>('.inator-page-card')]
    .filter(visible)
    .map((node) => node.querySelector('.inator-section-header__title')?.textContent?.trim())
    .filter(Boolean)
const byLabel = (label: string) =>
  document.body.querySelector<HTMLElement>(`[aria-label="${label}"]`)

function modeSwitch(): HTMLElement {
  const toggle = document.body.querySelector<HTMLElement>('[role="switch"][aria-label="Edit mode"]')
  if (!toggle) throw new Error('no Edit mode switch')
  return toggle
}

describe('the Thing page in view mode', () => {
  it('shows what is recorded and no pencil, empty field or empty card', async () => {
    await open({ [LAMP]: thing() }, LAMP)
    expect(modeSwitch().getAttribute('aria-checked')).toBe('false')
    expect(cardTitles()).toEqual(['Details', 'History'])
    expect(document.body.textContent).toContain('IKEA')
    expect(document.body.textContent).not.toContain('empty field')
    expect(document.body.textContent).not.toContain('tap to set')
    expect(byLabel('Edit details')).toBeNull()
    expect(byLabel('Add photos')).toBeNull()
    // The page's own Edit and menu stay.
    expect(byLabel('Edit')).not.toBeNull()
    expect(byLabel('Thing actions')).not.toBeNull()
  })

  it('brings the pencils, the empty fields and the empty cards back in edit mode', async () => {
    await open({ [LAMP]: thing() }, LAMP)
    modeSwitch().click()
    await flushPromises()
    expect(cardTitles()).toEqual(
      expect.arrayContaining([
        'Details',
        'Purchase & warranty',
        'Notes & tags',
        'Documents',
        'Maintenance',
      ]),
    )
    // Model and serial number in Details; every purchase field.
    expect(document.body.textContent).toContain('2 empty fields')
    expect(document.body.textContent).toContain('4 empty fields')
    expect(byLabel('Edit details')).not.toBeNull()
    expect(byLabel('Add a document')).not.toBeNull()
  })

  it('opens a Thing with nothing but a name in edit mode, and the next one in view mode', async () => {
    const bare = thing({ id: BARE, name: 'New box', manufacturer: null })
    await open({ [LAMP]: thing(), [BARE]: bare }, BARE)
    expect(modeSwitch().getAttribute('aria-checked')).toBe('true')
    expect(byLabel('Edit details')).not.toBeNull()
    await router.push(`/things/${LAMP}`)
    await flushPromises()
    expect(document.body.textContent).toContain('IKEA')
    expect(modeSwitch().getAttribute('aria-checked')).toBe('false')
    expect(byLabel('Edit details')).toBeNull()
  })
})
