// A Thing dragged over a slot on the Thing page, in Chromium with the kit's
// and the app's styles: the slot shows one dashed box where the Thing will
// land, the whole slot when its Things are rows, its tiles when they are
// cards; never two.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { AppliedClass, ThingSummary } from '../../src/api/contracts'
import ClassBlock from '../../src/components/ClassBlock.vue'
import { provideThingDrag, type ThingDrag } from '../../src/lib/thingDrag'
import { useStoredSort } from '../../src/lib/view'

const RAM = '019f0000-0000-7000-8000-0000000000d3'
const MEMORY = { id: '019f0000-0000-7000-8000-0000000000c1', name: 'Memory module' }
const kingston = {
  id: '019f0000-0000-7000-8000-000000000003',
  parent_id: '019f0000-0000-7000-8000-0000000000a1',
  name: 'Kingston',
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
  slot_field_id: RAM,
  classes: [MEMORY],
  missing_required: [],
  hidden_fields: [],
  cover: null,
} as unknown as ThingSummary
const block = {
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
        class_max: null,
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
} as unknown as AppliedClass

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  localStorage.clear()
})

function mountOver(view: 'rows' | 'cards') {
  let drag!: ThingDrag
  const Host = defineComponent({
    setup() {
      drag = provideThingDrag()
      return () => h(ClassBlock, { block, view, sort: useStoredSort('test.sort') })
    },
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
  })
  wrapper = mount(Host, { global: { plugins: [router] }, attachTo: document.body })
  return drag
}

/** The elements on the page drawn with a dashed outline. */
const dashed = () =>
  [...document.querySelectorAll('*')].filter(
    (element) => getComputedStyle(element).outlineStyle === 'dashed',
  )

describe('the slot a Thing is dragged over', () => {
  for (const view of ['rows', 'cards'] as const) {
    it(`is one dashed box around where it lands (${view})`, async () => {
      const drag = mountOver(view)
      drag.dragging.value = { id: 'loose', name: 'Crucial', slotFieldId: null, classIds: [] }
      await nextTick()
      expect(dashed()).toHaveLength(0)
      document
        .querySelector('.c-slot')!
        .dispatchEvent(new Event('dragover', { bubbles: true, cancelable: true }))
      await nextTick()
      const boxes = dashed()
      expect(boxes).toHaveLength(1)
      expect(boxes[0].textContent).toContain('Kingston')
      // As rows the box takes the slot's own row in; as cards only the tiles.
      expect(boxes[0].textContent?.includes('RAM')).toBe(view === 'rows')
    })
  }
})
