// Saving from the Thing page keeps the page: the saved Thing shows at once,
// photos and documents are not fetched again, and a reload that fails after a
// good save keeps the Thing on screen (audit C1). A late answer for a Thing the
// page has left never replaces the one it shows (audit C8).
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const GARAGE = '019f0000-0000-7000-8000-0000000000a1'
const DRILL = '019f0000-0000-7000-8000-0000000000a2'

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
const garage = thing(GARAGE, 'Garage', { is_place: true })
const drill = thing(DRILL, 'Drill', {
  parent_id: GARAGE,
  path: [{ id: GARAGE, name: 'Garage', is_place: true }],
})
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  updateThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import AddClassModal from '../../src/components/AddClassModal.vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'
import ThingView from '../../src/views/things/ThingView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(id: string) {
  api.getThing.mockImplementation(async (wanted: string) => (wanted === GARAGE ? garage : drill))
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 20 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${id}`)
  wrapper = mount(
    {
      template: '<router-view />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return router
}

function editForm() {
  const forms = wrapper!.findAllComponents(ThingFormModal)
  const form = forms.find((candidate) => candidate.props('thing'))
  if (!form) throw new Error('no edit form')
  return form
}

const text = () => document.body.textContent ?? ''

describe('saving on the Thing page', () => {
  it('shows the saved Thing at once and keeps the page while it reloads', async () => {
    await open(DRILL)
    expect(text()).toContain('Drill')
    const photoLoads = api.photos.mock.calls.length
    api.getThing.mockImplementation(never)

    editForm().vm.$emit('saved', { ...drill, name: 'Drill 18V' })
    await flushPromises()

    expect(text()).toContain('Drill 18V')
    expect(text()).not.toContain('Loading…')
    expect(api.photos.mock.calls.length).toBe(photoLoads)
  })

  it('reloads the photos when the form took some off or added some', async () => {
    await open(DRILL)
    const photoLoads = api.photos.mock.calls.length
    editForm().vm.$emit('saved', { ...drill, name: 'Drill 18V' })
    editForm().vm.$emit('photos-changed')
    await flushPromises()
    expect(api.photos.mock.calls.length).toBe(photoLoads + 1)
  })

  it('keeps the saved Thing when the reload after it fails', async () => {
    await open(DRILL)
    api.getThing.mockRejectedValue(new Error('503 Service Unavailable'))

    editForm().vm.$emit('saved', { ...drill, name: 'Drill 18V' })
    await flushPromises()

    expect(text()).toContain('Drill 18V')
    expect(text()).not.toContain('Something went wrong')
    expect(text()).toContain('Saved, but the page could not be refreshed')
  })

  it('keeps a status set while the reload after a save is on its way', async () => {
    await open(DRILL)
    let reload: (value: unknown) => void = () => {}
    api.getThing.mockImplementationOnce(() => new Promise((resolve) => (reload = resolve)))
    editForm().vm.$emit('saved', { ...drill, name: 'Drill 18V' })
    await flushPromises()
    api.updateThing.mockResolvedValue({ ...drill, name: 'Drill 18V', status: 'gone' })
    api.getThing.mockResolvedValue({ ...drill, name: 'Drill 18V', status: 'gone' })
    wrapper!.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'status:gone')
    await flushPromises()
    // "Mark as gone" asks why; no note.
    wrapper!.findComponent({ name: 'StatusNoteModal' }).vm.$emit('confirm', '')
    await flushPromises()

    reload({ ...drill, name: 'Drill 18V' })
    await flushPromises()

    expect(text()).toContain('Gone')
    expect(text()).not.toContain('Owned')
  })

  it('does not show a Thing added inside as the page', async () => {
    await open(GARAGE)
    const addInside = wrapper!
      .findAllComponents(ThingFormModal)
      .find((candidate) => candidate.props('parent'))
    addInside!.vm.$emit('saved', thing('019f0000-0000-7000-8000-0000000000a9', 'Ladder'))
    await flushPromises()

    expect(wrapper!.find('h1').text()).toContain('Garage')
  })
})

describe('a class change while the reload after a save is on its way', () => {
  it('keeps what the class dialog applied', async () => {
    await open(DRILL)
    let reload: (value: unknown) => void = () => {}
    api.getThing.mockImplementationOnce(() => new Promise((resolve) => (reload = resolve)))
    editForm().vm.$emit('saved', { ...drill, name: 'Drill 18V' })
    await flushPromises()
    const withValues = { ...drill, name: 'Drill 18V', notes: 'Torque 60 Nm' }
    api.getThing.mockResolvedValue(withValues)
    wrapper!.findComponent(AddClassModal).vm.$emit('applied', withValues)
    await flushPromises()

    reload({ ...drill, name: 'Drill 18V' })
    await flushPromises()

    expect(text()).toContain('Torque 60 Nm')
  })
})

describe('a late answer for a Thing the page has left', () => {
  it('a status change of the previous Thing does not replace the next one', async () => {
    const router = await open(DRILL)
    let answer: (value: unknown) => void = () => {}
    api.updateThing.mockImplementation(() => new Promise((resolve) => (answer = resolve)))
    const menu = wrapper!.findComponent({ name: 'ActionMenu' })
    menu.vm.$emit('select', 'status:gone')
    await router.push(`/things/${GARAGE}`)
    await flushPromises()

    answer({ ...drill, status: 'gone' })
    await flushPromises()

    expect(router.currentRoute.value.params.id).toBe(GARAGE)
    expect(wrapper!.find('h1').text()).toContain('Garage')
  })
})
