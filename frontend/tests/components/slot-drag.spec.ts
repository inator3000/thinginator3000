// A Thing dragged about the Thing page with a mouse: a slot with room takes
// it and its row says so, a full slot and the slot it is in now do not; the
// Inside card takes one out of a slot. A row drags only when its list says
// it can, so a photo nudged in a list elsewhere carries no Thing.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, type Ref, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useCursorPager } from '@inator/ui-kit/v2'
import type { AppliedClass, SlotState, Thing, ThingSummary } from '../../src/api/contracts'
import ClassBlock from '../../src/components/ClassBlock.vue'
import ThingInsideCard from '../../src/components/ThingInsideCard.vue'
import ThingRow from '../../src/components/ThingRow.vue'
import {
  type DraggedThing,
  provideThingDrag,
  THING_DRAG_TYPE,
  type ThingDrag,
} from '../../src/lib/thingDrag'
import { useStoredSort } from '../../src/lib/view'

const SERVER = '019f0000-0000-7000-8000-0000000000a1'
const CPU = '019f0000-0000-7000-8000-0000000000d2'
const RAM = '019f0000-0000-7000-8000-0000000000d3'
const MEMORY = { id: '019f0000-0000-7000-8000-0000000000c1', name: 'Memory module' }

const child = (name: string, n: number, slotFieldId: string | null = null): ThingSummary =>
  ({
    id: `019f0000-0000-7000-8000-${n.toString().padStart(12, '0')}`,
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
    path: [],
    children_count: 0,
    slot_field_id: slotFieldId,
    classes: [MEMORY],
    missing_required: [],
    hidden_fields: [],
    cover: null,
  }) as unknown as ThingSummary

function slot(overrides: Partial<SlotState>): SlotState {
  return {
    min: 0,
    max: null,
    class_min: 0,
    class_max: null,
    overridden: false,
    count: 0,
    missing: 0,
    free: null,
    accepts_classes: [],
    children: [],
    off_class_ids: [],
    ...overrides,
  }
}

const cpu = {
  id: CPU,
  name: 'CPU',
  type: 'item',
  unit: null,
  required: true,
  value: null,
  missing: false,
  slot: slot({ min: 1, max: 1, count: 1, free: 0, children: [child('Xeon', 1, CPU)] }),
} as const
const ram = {
  id: RAM,
  name: 'RAM',
  type: 'item',
  unit: null,
  required: false,
  value: null,
  missing: false,
  slot: slot({
    min: 0,
    max: 4,
    count: 1,
    free: 3,
    accepts_classes: [MEMORY],
    children: [child('Kingston', 3, RAM)],
  }),
} as const
// Empty and not required: a quiet "tap to add" tile, not a row.
const storage = {
  id: '019f0000-0000-7000-8000-0000000000d4',
  name: 'Storage',
  type: 'item',
  unit: null,
  required: false,
  value: null,
  missing: false,
  slot: slot({ min: 0, max: null, count: 0, free: null }),
} as const
const block = {
  id: '019f0000-0000-7000-8000-0000000000b1',
  name: 'Server',
  description: null,
  fields: [cpu, ram, storage],
} as unknown as AppliedClass

const loose: DraggedThing = { id: 'loose', name: 'Crucial', slotFieldId: null, classIds: [] }
const kingston: DraggedThing = {
  id: 'kingston',
  name: 'Kingston',
  slotFieldId: RAM,
  classIds: [MEMORY.id],
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  localStorage.clear()
})

function router() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
  })
}

/** Mounts `render` under a page that provides the drag; `drag` is the page's state. */
function mountWithDrag(render: () => ReturnType<typeof h>) {
  let drag!: ThingDrag
  const Host = defineComponent({
    setup() {
      drag = provideThingDrag()
      return render
    },
  })
  wrapper = mount(Host, { global: { plugins: [router()] } })
  return drag
}

/** A cancelable drag event, as the browser sends it; jsdom has no DragEvent. */
function dragEvent(type: string) {
  return new Event(type, { bubbles: true, cancelable: true })
}

describe('a slot as a drop target', () => {
  it('takes a loose thing while it has room and says what a drop does; a full slot says it is full', async () => {
    const drops = vi.fn()
    const drag = mountWithDrag(() =>
      h(ClassBlock, { block, view: 'rows', sort: useStoredSort('test.sort'), onDrop: drops }),
    )
    drag.dragging.value = loose
    await nextTick()
    const [cpuZone, ramZone] = wrapper!.findAll('.c-slot')
    expect(ramZone.classes()).toContain('c-slot--target')
    expect(ramZone.text()).toContain('drop here, flagged: not a Memory module')
    expect(cpuZone.classes()).not.toContain('c-slot--target')
    expect(cpuZone.text()).toContain('full')

    const over = dragEvent('dragover')
    ramZone.element.dispatchEvent(over)
    expect(over.defaultPrevented).toBe(true)
    await nextTick()
    expect(ramZone.classes()).toContain('c-slot--over')

    const refused = dragEvent('dragover')
    cpuZone.element.dispatchEvent(refused)
    expect(refused.defaultPrevented).toBe(false)
    cpuZone.element.dispatchEvent(dragEvent('drop'))
    expect(drops).not.toHaveBeenCalled()

    ramZone.element.dispatchEvent(dragEvent('drop'))
    expect(drops).toHaveBeenCalledWith(ram, loose)
    expect(drag.dragging.value).toBeNull()
  })

  it('outlines one box where the thing will land: the whole slot as rows, its tiles as cards', async () => {
    for (const view of ['rows', 'cards'] as const) {
      const drag = mountWithDrag(() =>
        h(ClassBlock, { block, view, sort: useStoredSort('test.sort') }),
      )
      drag.dragging.value = loose
      await nextTick()
      wrapper!.findAll('.c-slot')[1].element.dispatchEvent(dragEvent('dragover'))
      await nextTick()
      const boxes = wrapper!.findAll('.c-slot--landing')
      expect(boxes, view).toHaveLength(1)
      expect(boxes[0].text(), view).toContain('Kingston')
      expect(boxes[0].classes().includes('c-slot'), view).toBe(view === 'rows')
      wrapper!.unmount()
      wrapper = undefined
    }
  })

  it('does not take the thing back into the slot it is in now, and says so', async () => {
    const drops = vi.fn()
    const drag = mountWithDrag(() =>
      h(ClassBlock, { block, view: 'rows', sort: useStoredSort('test.sort'), onDrop: drops }),
    )
    drag.dragging.value = kingston
    await nextTick()
    const ramZone = wrapper!.findAll('.c-slot')[1]
    expect(ramZone.classes()).not.toContain('c-slot--target')
    expect(ramZone.text()).toContain('here now')
    expect(ramZone.text()).not.toContain('drop here')
    ramZone.element.dispatchEvent(dragEvent('drop'))
    expect(drops).not.toHaveBeenCalled()
  })

  it('takes it on an empty slot\'s tile too, which says so instead of "tap to add"', async () => {
    const drops = vi.fn()
    const drag = mountWithDrag(() =>
      h(ClassBlock, { block, view: 'rows', sort: useStoredSort('test.sort'), onDrop: drops }),
    )
    const tile = () =>
      wrapper!.findAll('button.t-spec').find((one) => one.text().includes('Storage'))!
    expect(tile().text()).toContain('tap to add')
    drag.dragging.value = loose
    await nextTick()
    expect(tile().classes()).toContain('c-quiet--target')
    expect(tile().text()).toContain('drop here')
    expect(tile().text()).not.toContain('tap to add')
    const over = dragEvent('dragover')
    tile().element.dispatchEvent(over)
    expect(over.defaultPrevented).toBe(true)
    await nextTick()
    expect(tile().classes()).toContain('c-quiet--over')
    tile().element.dispatchEvent(dragEvent('drop'))
    expect(drops).toHaveBeenCalledWith(storage, loose)
  })

  it('offers "+ Add" again once the drag is over', async () => {
    const drag = mountWithDrag(() =>
      h(ClassBlock, { block, view: 'rows', sort: useStoredSort('test.sort') }),
    )
    drag.dragging.value = loose
    await nextTick()
    expect(wrapper!.text()).not.toContain('+ Add')
    drag.end()
    await nextTick()
    expect(wrapper!.text()).toContain('+ Add')
  })
})

describe('the Inside card as a drop target', () => {
  const thing = {
    id: SERVER,
    name: 'eva-02',
    is_place: false,
    descendants_count: 2,
    applied_classes: [],
    children_count: 2,
  } as unknown as Thing

  function mountInside(drops: (dragged: DraggedThing) => void) {
    let drag!: ThingDrag
    const Host = defineComponent({
      setup() {
        drag = provideThingDrag()
        const pager = useCursorPager<ThingSummary>({
          fetchPage: async () => ({
            items: [child('Loose DIMM', 7)],
            next_cursor: null,
            has_more: false,
          }),
        })
        void pager.reset()
        const sort = useStoredSort('test.inside.sort')
        const view = ref('rows') as Ref<'rows' | 'cards'>
        const showGone = ref(false)
        return () =>
          h(ThingInsideCard, {
            thing,
            pager,
            sort,
            goneCount: 0,
            view: view.value,
            'onUpdate:view': (next: 'rows' | 'cards') => (view.value = next),
            showGone: showGone.value,
            'onUpdate:showGone': (next: boolean) => (showGone.value = next),
            onDrop: drops,
          })
      },
    })
    wrapper = mount(Host, { global: { plugins: [router()] } })
    return drag
  }

  it('takes a thing out of a slot, and says so in its heading', async () => {
    const drops = vi.fn()
    const drag = mountInside(drops)
    drag.dragging.value = kingston
    await nextTick()
    const card = wrapper!.find('.ik-card')
    expect(card.classes()).toContain('t-inside--target')
    expect(card.text()).toContain('drop here to take it out of its slot')
    const over = dragEvent('dragover')
    card.element.dispatchEvent(over)
    expect(over.defaultPrevented).toBe(true)
    card.element.dispatchEvent(dragEvent('drop'))
    expect(drops).toHaveBeenCalledWith(kingston)
  })

  it('leaves a loose thing alone: it is inside already', async () => {
    const drops = vi.fn()
    const drag = mountInside(drops)
    drag.dragging.value = loose
    await nextTick()
    const card = wrapper!.find('.ik-card')
    expect(card.classes()).not.toContain('t-inside--target')
    const over = dragEvent('dragover')
    card.element.dispatchEvent(over)
    expect(over.defaultPrevented).toBe(false)
    card.element.dispatchEvent(dragEvent('drop'))
    expect(drops).not.toHaveBeenCalled()
  })
})

describe('a row as a drag source', () => {
  function dragStart() {
    const event = dragEvent('dragstart')
    const dataTransfer = { setData: vi.fn(), effectAllowed: 'uninitialized' }
    Object.defineProperty(event, 'dataTransfer', { value: dataTransfer })
    return { event, dataTransfer }
  }

  it('carries the thing, its slot, its classes and how many once the list says it can be dragged', async () => {
    const drag = mountWithDrag(() =>
      h(ThingRow, { thing: child('Kingston', 3, RAM), draggable: true }),
    )
    const { event, dataTransfer } = dragStart()
    wrapper!.find('.t-thing-row').element.dispatchEvent(event)
    expect(drag.dragging.value).toEqual({
      id: child('Kingston', 3).id,
      name: 'Kingston',
      slotFieldId: RAM,
      classIds: [MEMORY.id],
      // A drop on a slot takes one of several.
      quantity: 1,
    })
    expect(dataTransfer.setData).toHaveBeenCalledWith(THING_DRAG_TYPE, child('Kingston', 3).id)
    expect(dataTransfer.effectAllowed).toBe('move')
    wrapper!.find('.t-thing-row').element.dispatchEvent(dragEvent('dragend'))
    expect(drag.dragging.value).toBeNull()
  })

  it('carries nothing from a row that is not draggable', () => {
    const drag = mountWithDrag(() => h(ThingRow, { thing: child('Kingston', 3, RAM) }))
    const { event } = dragStart()
    wrapper!.find('.t-thing-row').element.dispatchEvent(event)
    expect(drag.dragging.value).toBeNull()
    expect(wrapper!.find('.t-thing-row').attributes('draggable')).toBeUndefined()
  })
})
