// The Thing page header: the name first, then where it lives as links back up
// the path, and no thumbnail (the Photos card right below shows the photo).
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const KITCHEN = '019f0000-0000-7000-8000-0000000000c1'
const SHELF = '019f0000-0000-7000-8000-0000000000c2'
const JACKET = '019f0000-0000-7000-8000-0000000000c3'

type Path = { id: string; name: string; is_place: boolean }[]

function thing(path: Path, overrides: Record<string, unknown> = {}) {
  return {
    id: JACKET,
    parent_id: path.at(-1)?.id ?? null,
    name: 'Winter jacket',
    asset_id: null,
    asset_label: null,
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
    path,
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

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(path: Path, overrides: Record<string, unknown> = {}) {
  api.getThing.mockResolvedValue(thing(path, overrides))
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${JACKET}`)
  wrapper = mount(
    {
      components: { NDialogProvider },
      template: '<n-dialog-provider><router-view /></n-dialog-provider>',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  const header = document.body.querySelector('header')
  if (!header) throw new Error('no page header')
  return header
}

const where = (header: Element) => header.querySelector('nav[aria-label="Where it lives"]')

describe('the Thing page header', () => {
  it('shows the asset label as a chip that copies it, with no naive provider on the page', async () => {
    const header = await open([{ id: KITCHEN, name: 'Kitchen', is_place: true }], {
      asset_label: '000-005',
    })
    const chip = header.querySelector<HTMLButtonElement>(
      'button[aria-label="Copy Asset ID: 000-005"]',
    )
    expect(chip?.textContent?.trim()).toBe('000-005')
  })

  it('reads the name first, then where it lives as links up the path', async () => {
    const header = await open([
      { id: KITCHEN, name: 'Kitchen', is_place: true },
      { id: SHELF, name: 'Server Shelf', is_place: true },
    ])
    const title = header.querySelector('h1')
    const path = where(header)
    expect(title?.textContent).toBe('Winter jacket')
    expect(path).not.toBeNull()
    // Under the title in reading order, so a screen reader hears the name first.
    expect(title?.compareDocumentPosition(path as Node)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
    const links = [...(path as Element).querySelectorAll('a')].map((a) => [
      a.textContent?.trim(),
      a.getAttribute('href'),
    ])
    expect(links).toEqual([
      ['Kitchen', `/things/${KITCHEN}`],
      ['Server Shelf', `/things/${SHELF}`],
    ])
  })

  it('shows no path for a top-level Thing', async () => {
    const header = await open([])
    expect(where(header)).toBeNull()
  })

  it('shows no thumbnail or initials badge beside the name', async () => {
    const header = await open([{ id: KITCHEN, name: 'Kitchen', is_place: true }])
    expect(header.querySelector('img')).toBeNull()
    // Nothing before the name: the old badge read "WJ" in front of it.
    expect(header.textContent?.trim()).toMatch(/^Winter jacket/)
  })

  it('leaves the quantity to Details and drops an empty subtitle line', async () => {
    const header = await open([], { name: 'PSU Chieftronic', quantity: 3 })
    expect(header.textContent).not.toContain('×3')
    expect(document.body.textContent).toMatch(/Quantity\s*×3/)
  })

  it('leaves maker and model to Details', async () => {
    const header = await open([], { manufacturer: 'Supermicro', model: 'SYS-5019C', quantity: 2 })
    expect(header.textContent).not.toContain('Supermicro')
    expect(header.textContent).not.toContain('SYS-5019C')
    expect(header.textContent).not.toContain('×2')
    expect(document.body.textContent).toMatch(/Manufacturer\s*Supermicro/)
    expect(document.body.textContent).toMatch(/Model\s*SYS-5019C/)
  })
})

describe('the Inside card count', () => {
  it('reads the nested total as "incl. nested"', async () => {
    await open([], { is_place: true, children_count: 8, descendants_count: 101 })
    expect(document.body.textContent).toContain('8 · 101 incl. nested')
    expect(document.body.textContent).not.toContain('in all')
  })
})
