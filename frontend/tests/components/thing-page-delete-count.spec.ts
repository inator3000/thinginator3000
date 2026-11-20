// Delete on a Thing's page after the server refused a count that had changed:
// the dialog read the new one, and it is still the one asked about (and sent)
// after Cancel and ⋮ → Delete again, not the number the page first loaded.
import { ApiError } from '@inator/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const BOX = '019f0000-0000-7000-8000-0000000000c0'
const SHELF = '019f0000-0000-7000-8000-0000000000c1'

function box(children: number, descendants: number) {
  return {
    id: BOX,
    parent_id: SHELF,
    name: 'Коробка',
    asset_id: null,
    asset_label: null,
    is_place: true,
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
    path: [{ id: SHELF, name: 'Shelf' }],
    children_count: children,
    descendants_count: descendants,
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
  }
}

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  deleteThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  tags: vi.fn(),
  classes: vi.fn(),
  placeTree: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingHeader from '../../src/components/ThingHeader.vue'
import ThingView from '../../src/views/things/ThingView.vue'

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  api.getThing.mockResolvedValue(box(2, 3))
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.tags.mockResolvedValue([])
  api.classes.mockResolvedValue({ items: [] })
  api.placeTree.mockResolvedValue({ items: [] })
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 20 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openBox() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${BOX}`)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return wrapper
}

// The open dialog: the page keeps its other dialogs (with their own Delete) shut in the DOM.
const asked = () => document.body.querySelector<HTMLElement>('dialog[open]')?.textContent ?? ''

function button(label: string): HTMLButtonElement {
  const found = [...document.body.querySelectorAll<HTMLButtonElement>('dialog[open] button')].find(
    (node) => node.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no ${label} button`)
  return found
}

async function askToDeleteTheSubtree(view: NonNullable<typeof wrapper>) {
  view.findComponent(ThingHeader).vm.$emit('menu', 'delete')
  await flushPromises()
  const radio = [...document.body.querySelectorAll<HTMLElement>('dialog[open] .ik-radio')].find(
    (node) => node.textContent?.includes('Delete them too'),
  )
  const input = radio?.querySelector('input')
  if (!input) throw new Error('no "Delete them too" choice')
  input.checked = true
  input.dispatchEvent(new Event('change', { bubbles: true }))
  await flushPromises()
}

// Reads of the page's "Inside" list (not the count of the gone ones it holds).
const insideReads = () =>
  api.listThings.mock.calls.filter(
    ([query]) => query.parent_id === BOX && query.status?.[0] !== 'gone',
  ).length

const changed = () =>
  new ApiError(
    new Response(null, { status: 409 }),
    'What it holds changed',
    { detail: { code: 'thing.subtree_changed', message: 'What it holds changed' } },
    'DELETE',
  )

describe('Delete on a Thing page after a count changed', () => {
  it('asks about the new count after Cancel and reopen, and sends it', async () => {
    api.deleteThing.mockRejectedValueOnce(changed()).mockResolvedValue(undefined)
    const view = await openBox()
    await askToDeleteTheSubtree(view)
    expect(asked()).toContain('It holds 3 things')

    // Two more things went into it meanwhile, elsewhere.
    api.getThing.mockResolvedValue(box(3, 5))
    const readsBefore = insideReads()
    button('Delete').click()
    await flushPromises()
    expect(asked()).toContain('It holds 5 things')
    // What is inside changed too: "Inside" is read again.
    expect(insideReads()).toBeGreaterThan(readsBefore)

    button('Cancel').click()
    await flushPromises()
    // The page says it too, not only the dialog.
    expect(view.text()).toContain('3 · 5 incl. nested')
    await askToDeleteTheSubtree(view)

    expect(asked()).toContain('It holds 5 things')
    button('Delete').click()
    await flushPromises()
    expect(api.deleteThing).toHaveBeenCalledTimes(2)
    expect(api.deleteThing).toHaveBeenLastCalledWith(BOX, 'delete_subtree', 5)
  })
})
