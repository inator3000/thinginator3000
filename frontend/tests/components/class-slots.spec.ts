// A class card's slots as rows: what a slot's row says about how full it is,
// when it offers "+ Add", and where the things in it and the "required"
// placeholders go, in the list view and in the cards view.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { AppliedClass, SlotState, ThingSummary } from '../../src/api/contracts'
import { useStoredSort } from '../../src/lib/view'
import ClassBlock from '../../src/components/ClassBlock.vue'

const child = (name: string, n: number): ThingSummary =>
  ({
    id: `019f0000-0000-7000-8000-${n.toString().padStart(12, '0')}`,
    parent_id: '019f0000-0000-7000-8000-0000000000a1',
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
    slot_field_id: null,
    classes: [],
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
  id: '019f0000-0000-7000-8000-0000000000d2',
  name: 'CPU',
  type: 'item',
  unit: null,
  required: true,
  value: null,
  missing: false,
  slot: slot({ min: 2, max: 2, count: 2, free: 0, children: [child('Xeon', 1), child('Epyc', 2)] }),
} as const
const ram = {
  id: '019f0000-0000-7000-8000-0000000000d3',
  name: 'RAM',
  type: 'item',
  unit: null,
  required: true,
  value: null,
  missing: true,
  slot: slot({ min: 2, max: 4, count: 1, missing: 1, free: 3, children: [child('Kingston', 3)] }),
} as const
// Short by more than the placeholders shown: three of them, then a count of the rest.
const psu = {
  id: '019f0000-0000-7000-8000-0000000000d4',
  name: 'PSU',
  type: 'item',
  unit: null,
  required: true,
  value: null,
  missing: true,
  slot: slot({ min: 5, max: 6, count: 0, missing: 5, free: 6 }),
} as const
const server: AppliedClass = {
  id: '019f0000-0000-7000-8000-0000000000d1',
  name: 'Server',
  description: null,
  fields: [cpu, ram],
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

async function open(view: 'list' | 'cards', block: AppliedClass = server) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
  })
  await router.push('/')
  wrapper = mount(ClassBlock, {
    props: { block, view, sort: useStoredSort('test.sort') },
    global: { plugins: [router] },
  })
  return wrapper
}

describe("a slot's row", () => {
  it('offers no "+ Add" on a full slot, and says what a short one still needs', async () => {
    const w = await open('list')
    const [full, short] = w.findAll('.c-slot')
    expect(full.find('.c-slot__row').text()).toContain('2 of 2')
    expect(full.find('.c-slot__add').exists()).toBe(false)
    // Short of a required thing: the row says so, and the placeholder row
    // stands for it instead of an add button.
    expect(short.find('.c-slot__row').text()).toContain('1 required missing')
    expect(short.find('.c-slot__add').exists()).toBe(false)
    expect(w.findAll('.c-slot__placeholder')).toHaveLength(1)
    expect(w.find('.c-slot__placeholder').text()).toContain('RAM')
  })

  it('offers "+ Add" with the free count on a slot with room and nothing missing', async () => {
    const w = await open('list', {
      ...server,
      fields: [{ ...ram, missing: false, slot: slot({ max: 4, count: 1, free: 3 }) }],
    })
    expect(w.find('.c-slot__add').text()).toContain('3 free')
    expect(w.find('.c-slot__add').text()).toContain('+ Add')
  })

  it('indents the things in it under the slot in the list view', async () => {
    const w = await open('list')
    const things = w.findAll('.c-slot .t-thing-row')
    // Each slot's in the page's order, by name at first: Epyc before Xeon.
    expect(things.map((row) => row.text())).toEqual([
      expect.stringContaining('Epyc'),
      expect.stringContaining('Xeon'),
      expect.stringContaining('Kingston'),
    ])
    for (const row of things) expect(row.attributes('style')).toContain('--ik-row-indent: 22px')
    expect(w.find('.t-tiles').exists()).toBe(false)
  })

  it('draws the things as tiles under the slot row, before the placeholders, in the cards view', async () => {
    const w = await open('cards', { ...server, fields: [cpu, ram, psu] })
    expect(w.findAll('.t-thing-row')).toHaveLength(0)
    // The card's parts in order: a slot's row, its tiles, its placeholders
    // (three at most), then how many more it still needs.
    const parts = [...w.element.children]
    const kind = (node: Element) =>
      node.classList.contains('c-slot__placeholders')
        ? `${node.querySelectorAll('.c-slot__placeholder').length} placeholders`
        : node.classList.contains('c-slot__more')
          ? node.textContent?.trim().replace(/\s+/g, ' ')
          : node.classList.contains('c-slot')
            ? `slot ${node.querySelector('.t-strong')?.textContent?.trim()}`
            : `${node.querySelectorAll('.t-tiles a').length} tiles`
    const cpuRow = parts.findIndex((node) => node.classList.contains('c-slot'))
    expect(parts.slice(cpuRow).map(kind)).toEqual([
      'slot CPU',
      '2 tiles',
      'slot RAM',
      '1 tiles',
      '1 placeholders',
      'slot PSU',
      '3 placeholders',
      '2 more required',
    ])
  })
})
