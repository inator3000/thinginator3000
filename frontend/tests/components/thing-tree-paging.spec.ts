// The Things tree as pages of matches come:
// a page more moves no row already drawn (its parent, level, fold, order
// and whether it is open stay), what it brought is drawn where it belongs
// after what was there; a new search draws the tree anew.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { toRaw } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({ listThings: vi.fn(), listChildren: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { ThingListItem } from '../../src/api/contracts'
import ThingTree from '../../src/components/ThingTree.vue'

const step = (id: string, _holds = true) => ({ id, name: id, status: 'owned' })
function thing(id: string, path: ReturnType<typeof step>[], inside = 0, _holds = false) {
  return {
    id,
    name: id,
    status: 'owned',
    path,
    parent_id: path.at(-1)?.id ?? null,
    children_count: inside,
    inside_count: inside,
    slot_field_id: null,
    manufacturer: null,
    model: null,
    cover: null,
    classes: [],
  } as unknown as ThingListItem
}
let wrapper: ReturnType<typeof mount> | undefined
// The lists a page more made, as the page's pager marks them.
const paged = new WeakSet<readonly ThingListItem[]>()
const more = (list: ThingListItem[]) => {
  paged.add(list)
  return list
}
// What a node holds: nothing here. Every level is open at first, so the
// matches that hold something ask for it.
const nothing = { items: [], total: 0, next_cursor: null, has_more: false }
beforeEach(() => {
  api.listThings.mockReset()
  api.listChildren.mockReset()
  api.listThings.mockResolvedValue(nothing)
  api.listChildren.mockImplementation(async ({ parent_id }: { parent_id: string[] }) => ({
    parents: parent_id.map((id) => ({ parent_id: id, ...nothing })),
  }))
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function tree(matches: ThingListItem[]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(ThingTree, {
    attachTo: document.body,
    props: {
      slotNames: new Map(),
      slotOrder: new Map(),
      places: [],
      matches,
      appended: (list: readonly ThingListItem[]) => paged.has(toRaw(list)),
    },
    global: { plugins: [router] },
  })
  await flushPromises()
}
const items = () => [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')]
// Each row: its level, its name as a folded row says it whole, and whether it is open.
const rowsOf = (rows: HTMLElement[]) =>
  rows.map((one) =>
    [
      one.getAttribute('aria-level'),
      one.querySelector('.t-tree__name')?.getAttribute('title') ??
        one.querySelector('.t-tree__more')?.textContent?.trim(),
      one.getAttribute('aria-expanded') ?? '',
    ].join(' '),
  )
// The Things drawn, the rows for more left out.
const drawn = () => rowsOf(items().filter((one) => one.querySelector('.t-tree__name')))
// More matches in a place of their own.
const attic = Array.from({ length: 20 }, (_, n) =>
  thing(`f${String(n).padStart(2, '0')}`, [step('Attic')]),
)

describe('the Things tree, a page more', () => {
  it('moves no row drawn: folds, levels, order and open nodes stay', async () => {
    const office = step('Office')
    const rack = step('Rack')
    const chassis = step('chassis', false)
    const first = [
      thing('blade-a', [office, rack, chassis]),
      thing('hulk', [office, rack], 3),
      ...attic,
    ]
    await tree(first)
    // Closed by hand: a page more keeps it so.
    items()
      .find((one) => one.dataset.key === 'hulk')
      ?.querySelector<HTMLElement>('.t-tree__chevron')
      ?.click()
    await flushPromises()
    const before = drawn()
    expect(before.slice(0, 5)).toEqual([
      '1 Office › Rack true',
      '2 chassis true',
      '3 blade-a ',
      '2 hulk false',
      '1 Attic true',
    ])

    // Page 2: the chassis is a match too, a lamp sits in Office beside the
    // Rack, and a server in a Basement no page had.
    await wrapper?.setProps({
      matches: more([
        ...first,
        thing('chassis', [office, rack], 1),
        thing('lamp', [office]),
        thing('edge-1', [step('Basement')]),
      ]),
    })
    await flushPromises()
    const after = drawn()
    // Every row drawn before is there as it was, in the same order.
    expect(after.filter((row) => before.includes(row))).toEqual(before)
    expect(after.slice(0, 6)).toEqual([
      '1 Office › Rack true',
      '2 chassis true',
      '3 blade-a ',
      '2 hulk false',
      // In Office, after the fold drawn, named from its top.
      '1 Office › lamp ',
      '1 Attic true',
    ])
    expect(after.slice(-2)).toEqual(['1 Basement true', '2 edge-1 '])
  })

  it('keeps a sibling drawn before ahead of one a page more brings, slot or not', async () => {
    const rack = step('Rack')
    const first = [thing('nas', [rack]), ...attic]
    await tree(first)
    const slotted = { ...thing('psu', [rack]), slot_field_id: 'psu-slot' } as ThingListItem
    await wrapper?.setProps({
      slotOrder: new Map([['psu-slot', 0]]),
      matches: more([...first, slotted]),
    })
    await flushPromises()
    expect(drawn().slice(0, 3)).toEqual(['1 Rack true', '2 nas ', '2 psu '])
  })

  it('draws a new search anew', async () => {
    const office = step('Office')
    const rack = step('Rack')
    const first = [thing('hulk', [office, rack]), ...attic]
    await tree(first)
    await wrapper?.setProps({ matches: more([...first, thing('edge-1', [step('Basement')])]) })
    await flushPromises()
    expect(drawn()[0]).toBe('1 Office › Rack true')
    await wrapper?.setProps({ matches: [thing('lamp', [office]), thing('hulk', [office, rack])] })
    await flushPromises()
    // In the order the search found them: the lamp, then the rack holding hulk.
    expect(drawn().slice(0, 4)).toEqual(['1 Office true', '2 lamp ', '2 Rack true', '3 hulk '])
  })

  it('draws a new search anew even when it starts with the one before', async () => {
    const office = step('Office')
    const rack = step('Rack')
    const first = [thing('hulk', [office, rack]), ...attic]
    await tree(first)
    const paged = more([...first, thing('edge-1', [step('Basement')])])
    await wrapper?.setProps({ matches: paged })
    await flushPromises()
    expect(drawn()[0]).toBe('1 Office › Rack true')
    // A wider search, its first page the list before and more after it.
    await wrapper?.setProps({ matches: [...paged, thing('lamp', [office])] })
    await flushPromises()
    expect(drawn().slice(0, 4)).toEqual(['1 Office true', '2 Rack true', '3 hulk ', '2 lamp '])
  })
})
