// Asset ids as Homebox prints them (`000-001`): what the form sends for the number typed,
// and where a printed label's link (`/a/000-001`) takes the user.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator/ui-kit/api'
import { assetLabel, parseAssetId } from '../../src/lib/assetIds'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => []),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
  nextAssetId: vi.fn(async () => ({ asset_id: 42, asset_label: '000-042' })),
  createThing: vi.fn(async (body: Record<string, unknown>) => ({ id: 't-new', ...body })),
  updateThing: vi.fn(async (id: string, body: Record<string, unknown>) => ({ id, ...body })),
  thingByAsset: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'
import AssetView from '../../src/views/things/AssetView.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => setActivePinia(createPinia()))

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

const lamp = {
  id: 't-lamp',
  parent_id: null,
  name: 'Lamp',
  asset_id: 5,
  asset_label: '000-005',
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
}

function inputNear(label: string): HTMLInputElement | null | undefined {
  const field = [...document.body.querySelectorAll('.inator-form-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  return field?.querySelector('input')
}

async function type(label: string, value: string) {
  const input = inputNear(label)
  if (!input) throw new Error(`no ${label} input`)
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function click(label: string) {
  const button = [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === label,
  )
  if (!button) throw new Error(`no ${label} button`)
  button.click()
  await flushPromises()
}

async function openForm(props: Record<string, unknown> = {}) {
  wrapper = mount(ThingFormModal, { props: { show: false, ...props }, attachTo: document.body })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

describe('labels', () => {
  it('reads and writes them as Homebox does', () => {
    expect(assetLabel(1)).toBe('000-001')
    expect(assetLabel(1234567)).toBe('123-4567')
    expect(assetLabel(null)).toBe('')
    for (const written of ['000-001', '000001', '1', ' 1 ', '0-0-1', '"000-001"']) {
      expect(parseAssetId(written)).toBe(1)
    }
    for (const written of ['', '0', '000-000', 'abc', '1.5', '１', '99999999999']) {
      expect(parseAssetId(written)).toBeNull()
    }
  })
})

describe('the add form', () => {
  it('shows the next free number and leaves it to the server when left empty', async () => {
    await openForm()
    expect(inputNear('Asset ID')?.placeholder).toBe('000-042')
    await type('Name', 'Drill')
    await click('Add thing')
    expect(api.createThing.mock.calls[0]?.[0]).not.toHaveProperty('asset_id')
  })

  it('sends the number typed in any of Homebox spellings', async () => {
    await openForm()
    await type('Name', 'Drill')
    await type('Asset ID', '000-123')
    await click('Add thing')
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({ name: 'Drill', asset_id: 123 })
  })

  it('refuses what is not a number before sending', async () => {
    await openForm()
    await type('Name', 'Drill')
    await type('Asset ID', 'abc')
    await click('Add thing')
    expect(api.createThing).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('A number like 000-042')
  })
})

describe('the edit form', () => {
  it('sends the number only when it changed, and null to take it off', async () => {
    await openForm({ thing: lamp })
    expect(inputNear('Asset ID')?.value).toBe('000-005')
    await type('Name', 'Desk lamp')
    await click('Save')
    expect(api.updateThing.mock.calls[0]?.[1]).toEqual({ name: 'Desk lamp' })

    await wrapper?.setProps({ thing: { ...lamp, name: 'Desk lamp' } })
    await type('Asset ID', '')
    await click('Save')
    expect(api.updateThing.mock.calls[1]?.[1]).toEqual({ asset_id: null })
  })
})

describe('a printed label', () => {
  async function visit(path: string) {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/a/:asset', component: AssetView },
        { path: '/things/:id', component: { template: '<p class="thing-page" />' } },
        { path: '/:rest(.*)*', component: { template: '<p />' } },
      ],
    })
    await router.push(path)
    wrapper = mount(
      { template: '<router-view />' },
      { attachTo: document.body, global: { plugins: [router, createPinia()] } },
    )
    await flushPromises()
    return router
  }

  it('goes straight on to its Thing, the label gone from history', async () => {
    api.thingByAsset.mockResolvedValue(lamp)
    const router = await visit('/a/000-005')
    expect(api.thingByAsset).toHaveBeenCalledWith('5')
    expect(router.currentRoute.value.fullPath).toBe('/things/t-lamp')
  })

  it('offers to create a Thing with a number nothing has yet', async () => {
    api.thingByAsset.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 404 }),
        'Thing not found',
        { detail: { code: 'thing.not_found' } },
        'GET',
      ),
    )
    const router = await visit('/a/123')
    expect(document.body.textContent).toContain('No thing has 000-123 yet')
    await click('Create a thing with this number')
    expect(inputNear('Asset ID')?.value).toBe('000-123')
    await type('Name', 'Camera')
    await click('Add thing')
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({ name: 'Camera', asset_id: 123 })
    expect(router.currentRoute.value.fullPath).toBe('/things/t-new')
  })

  it('says so when the link names no number at all', async () => {
    await visit('/a/garage')
    expect(api.thingByAsset).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('garage is not an asset number')
  })
})
