// ⋮ → Duplicate on a Thing's page: one request, then the copy's page with the
// Edit form open on its name; a failure stays on the original and says so.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const DRILL = '019f0000-0000-7000-8000-0000000000a2'
const COPY = '019f0000-0000-7000-8000-0000000000b2'
const LADDER = '019f0000-0000-7000-8000-0000000000a3'

function thing(id: string, name: string) {
  return {
    id,
    parent_id: null,
    name,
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
  }
}

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  duplicateThing: vi.fn(),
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

import ThingFormModal from '../../src/components/ThingFormModal.vue'
import ThingHeader from '../../src/components/ThingHeader.vue'
import { describeEvent } from '../../src/lib/things'
import ThingView from '../../src/views/things/ThingView.vue'

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  api.getThing.mockImplementation(async (id: string) =>
    id === COPY
      ? thing(COPY, 'Drill (copy)')
      : id === LADDER
        ? thing(LADDER, 'Ladder')
        : thing(DRILL, 'Drill'),
  )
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

async function openDrill() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${DRILL}`)
  wrapper = mount(
    {
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return { router, view: wrapper }
}

function pick(view: NonNullable<typeof wrapper>, key: string) {
  view.findComponent(ThingHeader).vm.$emit('menu', key)
}

const editForm = (view: NonNullable<typeof wrapper>) =>
  view.findAllComponents(ThingFormModal).find((form) => form.props('thing'))

describe('duplicating a Thing', () => {
  it('opens the copy with the Edit form on its name', async () => {
    api.duplicateThing.mockResolvedValue(thing(COPY, 'Drill (copy)'))
    const { router, view } = await openDrill()
    expect(editForm(view)?.props('show')).toBe(false)

    pick(view, 'duplicate')
    await flushPromises()

    expect(api.duplicateThing).toHaveBeenCalledExactlyOnceWith(DRILL)
    expect(router.currentRoute.value.path).toBe(`/things/${COPY}`)
    const form = editForm(view)
    expect(form?.props('thing')).toMatchObject({ id: COPY, name: 'Drill (copy)' })
    expect(form?.props('show')).toBe(true)
    expect(form?.props('focus')).toBe('name')
    // Filled with the copy, not opened blank.
    const name = document.querySelector<HTMLInputElement>('[data-focus="name"] input')
    expect(name?.value).toBe('Drill (copy)')
  })

  it('makes one copy however often it is asked while the first is on its way', async () => {
    let answer: (value: unknown) => void = () => {}
    api.duplicateThing.mockReturnValue(new Promise((resolve) => (answer = resolve)))
    const { router, view } = await openDrill()

    pick(view, 'duplicate')
    pick(view, 'duplicate')
    answer(thing(COPY, 'Drill (copy)'))
    await flushPromises()

    expect(api.duplicateThing).toHaveBeenCalledTimes(1)
    expect(router.currentRoute.value.path).toBe(`/things/${COPY}`)
  })

  it('stays on the original and says why when the copy is not made', async () => {
    api.duplicateThing.mockRejectedValue(new Error('503 Service Unavailable'))
    const { router, view } = await openDrill()

    pick(view, 'duplicate')
    await flushPromises()

    expect(router.currentRoute.value.path).toBe(`/things/${DRILL}`)
    expect(view.text()).toContain('Couldn’t reach the service')
    expect(editForm(view)?.props('show')).toBe(false)
  })

  it('leaves the form shut on the original when the copy is visited later', async () => {
    api.duplicateThing.mockResolvedValue(thing(COPY, 'Drill (copy)'))
    const { router, view } = await openDrill()
    pick(view, 'duplicate')
    await flushPromises()
    editForm(view)?.vm.$emit('update:show', false)
    await flushPromises()

    await router.push(`/things/${DRILL}`)
    await flushPromises()
    await router.push(`/things/${COPY}`)
    await flushPromises()
    expect(editForm(view)?.props('show')).toBe(false)
  })
})

describe('an answer that arrives after the page moved on', () => {
  function later() {
    let settle: { resolve: (value: unknown) => void; reject: (error: unknown) => void } = {
      resolve: () => {},
      reject: () => {},
    }
    api.duplicateThing.mockReturnValueOnce(
      new Promise((resolve, reject) => (settle = { resolve, reject })),
    )
    return () => settle
  }

  it('does not take you to the copy from another Thing', async () => {
    const settle = later()
    const { router, view } = await openDrill()
    pick(view, 'duplicate')
    await router.push(`/things/${LADDER}`)
    await flushPromises()

    settle().resolve(thing(COPY, 'Drill (copy)'))
    await flushPromises()

    expect(router.currentRoute.value.path).toBe(`/things/${LADDER}`)
    expect(editForm(view)?.props('show')).toBe(false)
  })

  it('does not put its failure on another Thing', async () => {
    const settle = later()
    const { router, view } = await openDrill()
    pick(view, 'duplicate')
    await router.push(`/things/${LADDER}`)
    await flushPromises()

    settle().reject(new Error('503 Service Unavailable'))
    await flushPromises()

    expect(view.text()).toContain('Ladder')
    expect(view.text()).not.toContain('reach the service')
  })

  it('does not take you to the copy once you left the Thing pages', async () => {
    const settle = later()
    const { router, view } = await openDrill()
    pick(view, 'duplicate')
    await router.push('/things')
    await flushPromises()

    settle().resolve(thing(COPY, 'Drill (copy)'))
    await flushPromises()

    expect(router.currentRoute.value.path).toBe('/things')
  })

  it('does not hold up Duplicate on the next Thing', async () => {
    later()
    const { router, view } = await openDrill()
    pick(view, 'duplicate')
    await router.push(`/things/${LADDER}`)
    await flushPromises()
    api.duplicateThing.mockResolvedValue(thing(COPY, 'Ladder (copy)'))

    pick(view, 'duplicate')
    await flushPromises()

    expect(api.duplicateThing).toHaveBeenLastCalledWith(LADDER)
    expect(router.currentRoute.value.path).toBe(`/things/${COPY}`)
  })

  it('lets the next Thing make only one copy at a time, whenever the first answer lands', async () => {
    const drillAnswer = later()
    const { router, view } = await openDrill()
    pick(view, 'duplicate')
    await router.push(`/things/${LADDER}`)
    await flushPromises()
    later()
    pick(view, 'duplicate')
    await flushPromises()

    drillAnswer().resolve(thing(COPY, 'Drill (copy)'))
    await flushPromises()
    pick(view, 'duplicate')
    await flushPromises()

    expect(api.duplicateThing.mock.calls.filter(([id]) => id === LADDER)).toHaveLength(1)
  })

  it('clears an earlier failure when another Thing opens', async () => {
    api.duplicateThing.mockRejectedValue(new Error('503 Service Unavailable'))
    const { router, view } = await openDrill()
    pick(view, 'duplicate')
    await flushPromises()
    expect(view.text()).toContain('reach the service')

    await router.push(`/things/${LADDER}`)
    await flushPromises()
    expect(view.text()).not.toContain('reach the service')
  })
})

describe('the copy’s history', () => {
  it('says what it was duplicated from, its number and where it went', () => {
    expect(
      describeEvent({
        event_type: 'duplicated',
        payload: {
          from: { id: DRILL, name: 'Дриль', is_place: false },
          asset_id: 12,
          parent: { id: 'g', name: 'Гараж', is_place: true },
        },
      }),
    ).toEqual({ kind: 'created', title: 'Duplicated from Дриль', meta: 'as 000-012 · in Гараж' })
    expect(
      describeEvent({
        event_type: 'duplicated',
        payload: { from: null, asset_id: null, parent: null },
      }),
    ).toEqual({ kind: 'created', title: 'Duplicated from another thing', meta: '' })
  })
})
