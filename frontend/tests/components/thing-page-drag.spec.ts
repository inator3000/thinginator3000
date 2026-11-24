// The Thing page wires the drag end to end: a row dragged from Inside and
// dropped on a slot moves the Thing into it; a slot's row dropped on the
// Inside card takes it out of its slot. The rows drag only in edit mode.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { THING_DRAG_TYPE } from '../../src/lib/thingDrag'

const SERVER = '019f0000-0000-7000-8000-0000000000a1'
const KINGSTON = '019f0000-0000-7000-8000-0000000000a2'
const CRUCIAL = '019f0000-0000-7000-8000-0000000000a3'
const RAM = '019f0000-0000-7000-8000-0000000000d3'
const MEMORY = { id: '019f0000-0000-7000-8000-0000000000c1', name: 'Memory module' }

function summary(id: string, name: string, slotFieldId: string | null) {
  return {
    id,
    parent_id: SERVER,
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
    path: [{ id: SERVER, name: 'eva-02', is_place: false }],
    children_count: 0,
    slot_field_id: slotFieldId,
    classes: [MEMORY],
    missing_required: [],
    hidden_fields: [],
    cover: null,
  }
}

const kingston = summary(KINGSTON, 'Kingston', RAM)
const crucial = summary(CRUCIAL, 'Crucial', null)

const server = {
  id: SERVER,
  parent_id: null,
  name: 'eva-02',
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
  children_count: 2,
  descendants_count: 2,
  slot_field_id: null,
  classes: [{ id: '019f0000-0000-7000-8000-0000000000b1', name: 'Server' }],
  missing_required: [],
  applied_classes: [
    {
      id: '019f0000-0000-7000-8000-0000000000b1',
      name: 'Server',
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
            count: 1,
            missing: 0,
            free: 3,
            accepts_classes: [MEMORY],
            children: [kingston],
            off_class_ids: [],
          },
        },
      ],
    },
  ],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: true,
  slot: null,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  moveThing: vi.fn(),
  setSlot: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingHeader from '../../src/components/ThingHeader.vue'
import ThingView from '../../src/views/things/ThingView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined
/** The pane the page scrolls in, as the app shell's content pane does. */
let pane: HTMLElement | undefined

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  pane = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

async function open(view: 'rows' | 'cards' = 'rows', loose = crucial) {
  api.getThing.mockResolvedValue(server)
  // Inside lists the loose Thing; the count of gone ones is none.
  api.listThings.mockImplementation(async (params: { status?: string[] }) =>
    params.status?.includes('gone')
      ? empty
      : { items: [loose], next_cursor: null, has_more: false, total: 1 },
  )
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 20 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  api.moveThing.mockResolvedValue({ ...kingston, id: CRUCIAL, name: 'Crucial' })
  api.setSlot.mockResolvedValue({ ...kingston, slot_field_id: null })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(view === 'cards' ? `/things/${SERVER}?view=cards` : `/things/${SERVER}`)
  // jsdom lays nothing out: the pane says it overflows and where it is.
  pane = document.createElement('div')
  pane.style.overflowY = 'auto'
  let scrollTop = 0
  Object.defineProperties(pane, {
    scrollHeight: { value: 2000 },
    clientHeight: { value: 600 },
    scrollTop: { get: () => scrollTop, set: (value: number) => (scrollTop = value) },
    getBoundingClientRect: { value: () => ({ top: 0, bottom: 600, left: 0, right: 800 }) },
  })
  document.body.append(pane)
  wrapper = mount(
    {
      template: '<router-view />',
    },
    { attachTo: pane, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

async function enterEditMode() {
  wrapper!.findComponent(ThingHeader).vm.$emit('update:edit', true)
  await flushPromises()
}

/** The row (or, in cards view, the tile) of a Thing by name. */
function row(name: string, selector = '.t-thing-row') {
  const found = wrapper!.findAll(selector).find((candidate) => candidate.text().includes(name))
  if (!found) throw new Error(`no ${selector} for ${name}`)
  return found
}
const tile = (name: string) => row(name, '.t-tile')

/** jsdom has no DragEvent, so plain events carry the drag. */
function dragStart(from: ReturnType<typeof row>) {
  const event = new MouseEvent('dragstart', {
    bubbles: true,
    cancelable: true,
    clientX: 30,
    clientY: 20,
  })
  const dataTransfer = { setData: vi.fn(), setDragImage: vi.fn(), effectAllowed: 'uninitialized' }
  Object.defineProperty(event, 'dataTransfer', { value: dataTransfer })
  from.element.dispatchEvent(event)
  return dataTransfer
}

/** The text of the lifted copy the pointer was given to carry (none: the browser's own picture). */
function carried(dataTransfer: ReturnType<typeof dragStart>) {
  const [picture] = dataTransfer.setDragImage.mock.calls[0] ?? []
  return (picture as Element | undefined)?.querySelector('.ik-reorder-lifted')?.textContent ?? null
}

/** The pointer, with the Thing, at `clientY` over the page. */
async function dragOver(clientY: number) {
  document.dispatchEvent(new MouseEvent('dragover', { bubbles: true, cancelable: true, clientY }))
  // The scroll is the frame loop's, not the event's.
  await new Promise((resolve) => setTimeout(resolve, 60))
}

function drop(onto: Element) {
  onto.dispatchEvent(new Event('drop', { bubbles: true, cancelable: true }))
}

const ramSlot = () => {
  const found = wrapper!.findAll('.c-slot').find((slot) => slot.text().includes('RAM'))
  if (!found) throw new Error('no RAM slot')
  return found
}

describe('dragging on the Thing page', () => {
  it('moves a Thing from Inside into the slot it is dropped on, and reloads', async () => {
    await open()
    await enterEditMode()
    expect(row('Crucial').attributes('draggable')).toBe('true')
    const loads = api.getThing.mock.calls.length

    const dataTransfer = dragStart(row('Crucial'))
    expect(dataTransfer.setData).toHaveBeenCalledWith(THING_DRAG_TYPE, CRUCIAL)
    // A row is carried lifted, as the kit's reorder lifts a list's row.
    expect(carried(dataTransfer)).toContain('Crucial')
    await flushPromises()
    expect(ramSlot().classes()).toContain('c-slot--target')
    drop(ramSlot().element)
    await flushPromises()

    expect(api.moveThing).toHaveBeenCalledWith(CRUCIAL, SERVER, RAM)
    expect(api.setSlot).not.toHaveBeenCalled()
    expect(api.getThing.mock.calls.length).toBeGreaterThan(loads)
  })

  it('puts one of a Thing of several into the slot; the rest stay inside', async () => {
    await open('rows', { ...crucial, quantity: 3 })
    await enterEditMode()

    dragStart(row('Crucial'))
    await flushPromises()
    drop(ramSlot().element)
    await flushPromises()

    expect(api.moveThing).toHaveBeenCalledWith(CRUCIAL, SERVER, RAM, 1)
  })

  it('takes a Thing out of its slot when its row is dropped on the Inside card', async () => {
    await open()
    await enterEditMode()
    expect(row('Kingston').attributes('draggable')).toBe('true')

    dragStart(row('Kingston'))
    await flushPromises()
    const inside = wrapper!.find('.t-inside--target')
    expect(inside.exists()).toBe(true)
    drop(inside.element)
    await flushPromises()

    expect(api.setSlot).toHaveBeenCalledWith(KINGSTON, null)
    expect(api.moveThing).not.toHaveBeenCalled()
  })

  it('drags the tiles the same way in cards view', async () => {
    await open('cards')
    await enterEditMode()
    // A tile is a link, dragged by the browser on its own; only one that may carries the Thing.
    expect(wrapper!.findAll('.t-thing-row')).toHaveLength(0)

    const dataTransfer = dragStart(tile('Crucial'))
    // The pointer carries the tile lifted, not the link's address or the photo.
    expect(carried(dataTransfer)).toContain('Crucial')
    await flushPromises()
    expect(ramSlot().classes()).toContain('c-slot--target')
    drop(ramSlot().element)
    await flushPromises()
    expect(api.moveThing).toHaveBeenCalledWith(CRUCIAL, SERVER, RAM)

    dragStart(tile('Kingston'))
    await flushPromises()
    const inside = wrapper!.find('.t-inside--target')
    expect(inside.exists()).toBe(true)
    drop(inside.element)
    await flushPromises()
    expect(api.setSlot).toHaveBeenCalledWith(KINGSTON, null)
  })

  it('scrolls the page while the Thing is held near the edge of its pane, until it is let go', async () => {
    await open()
    await enterEditMode()
    dragStart(row('Crucial'))
    await flushPromises()

    await dragOver(300)
    expect(pane!.scrollTop).toBe(0)
    await dragOver(595)
    const down = pane!.scrollTop
    expect(down).toBeGreaterThan(0)
    await dragOver(5)
    expect(pane!.scrollTop).toBeLessThan(down)

    drop(ramSlot().element)
    await flushPromises()
    // The frame loop ends with the drag: once the frame in flight has run,
    // no other is asked for, so a later drag does not stack a second loop on
    // a first that never stopped.
    await new Promise((resolve) => setTimeout(resolve, 60))
    const frames = vi.spyOn(window, 'requestAnimationFrame')
    const after = pane!.scrollTop
    await dragOver(595)
    expect(pane!.scrollTop).toBe(after)
    expect(frames).not.toHaveBeenCalled()
    frames.mockRestore()
  })

  it('drags nothing outside edit mode', async () => {
    await open()
    expect(row('Crucial').attributes('draggable')).toBeUndefined()
    dragStart(row('Crucial'))
    await flushPromises()
    expect(wrapper!.find('.c-slot--target').exists()).toBe(false)
    drop(ramSlot().element)
    await flushPromises()
    expect(api.moveThing).not.toHaveBeenCalled()
  })
})
