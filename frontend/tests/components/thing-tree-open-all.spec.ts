// The Things tree opening many nodes at once (Open all, `*`): their
// contents load in one request per hundred.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({ listThings: vi.fn(), listChildren: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { ThingListItem } from '../../src/api/contracts'
import ThingTree from '../../src/components/ThingTree.vue'

const step = (id: string, is_place = true) => ({ id, name: id, is_place, status: 'owned' })
function thing(id: string, path: ReturnType<typeof step>[], inside = 0, is_place = false) {
  return {
    id,
    name: id,
    is_place,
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
const page = (parent: string, names: string[]) => ({
  parent_id: parent,
  items: names.map((name) => thing(name, [step(parent, false)])),
  total: names.length,
  next_cursor: null,
  has_more: false,
})

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  api.listThings.mockReset()
  api.listChildren.mockReset()
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function tree(matches: ThingListItem[], more: Record<string, unknown> = {}) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(ThingTree, {
    attachTo: document.body,
    props: { slotNames: new Map(), slotOrder: new Map(), places: [], matches, ...more },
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
// The server over a made-up inventory: what each Thing holds by its id
// (`holds`), its first `limit` by `GET /things/children`, the rest by
// `GET /things?parent_id=…` from a cursor that is where it stopped.
function serve(holds: (id: string) => string[]) {
  const listed = (id: string, from: number, limit: number) => {
    const all = holds(id)
    const names = all.slice(from, from + limit)
    const more = from + limit < all.length
    return {
      parent_id: id,
      items: names.map((name) => thing(name, [step(id, false)], holds(name).length)),
      total: all.length,
      next_cursor: more ? `${from + limit}` : null,
      has_more: more,
    }
  }
  api.listChildren.mockImplementation(
    async ({ parent_id, limit }: { parent_id: string[]; limit: number }) => ({
      parents: parent_id.map((id) => listed(id, 0, limit)),
    }),
  )
  api.listThings.mockImplementation(
    async ({ parent_id, cursor, limit }: { parent_id: string; cursor?: string; limit: number }) =>
      listed(parent_id, Number(cursor ?? 0), limit),
  )
}
async function settled() {
  for (let round = 0; round < 10; round++) await flushPromises()
}
const key = (name: string) =>
  document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true }))
describe('the Things tree, many opened at once', () => {
  it('opens every sibling with `*`, their contents in one request', async () => {
    const rack = step('Rack', false)
    api.listChildren.mockResolvedValue({
      parents: [page('hulk', ['CPU', 'RAM']), page('nas', ['Disk'])],
    })
    await tree([thing('hulk', [rack], 2), thing('nas', [rack], 1), thing('switch', [rack])])
    items()[1]?.focus()
    key('*')
    await flushPromises()
    expect(api.listChildren).toHaveBeenCalledTimes(1)
    expect(api.listChildren).toHaveBeenCalledWith(
      expect.objectContaining({
        parent_id: ['hulk', 'nas'],
        status: ['owned', 'wanted'],
      }),
    )
    expect(api.listThings).not.toHaveBeenCalled()
    expect(drawn()).toEqual([
      '1 Rack true',
      '2 hulk true',
      '3 CPU ',
      '3 RAM ',
      '2 nas true',
      '3 Disk ',
      '2 switch ',
    ])
  })

  it('opens all matches a hundred to a request, and Close all closes every level', async () => {
    const shelf = step('Shelf')
    const many = Array.from({ length: 150 }, (_, n) =>
      thing(`t${String(n).padStart(3, '0')}`, [shelf], 1),
    )
    api.listChildren.mockImplementation(async ({ parent_id }: { parent_id: string[] }) => ({
      parents: parent_id.map((id) => page(id, [`${id}-part`])),
    }))
    await tree(many)
    const vm = wrapper?.vm as unknown as {
      openAll: () => void
      closeAll: () => void
      allOpen: boolean
    }
    expect(vm.allOpen).toBe(false)
    vm.openAll()
    await flushPromises()
    expect(api.listChildren.mock.calls.map(([query]) => query.parent_id.length)).toEqual([100, 50])
    expect(vm.allOpen).toBe(true)
    expect(drawn().slice(1, 3)).toEqual(['2 t000 true', '3 t000-part '])
    vm.closeAll()
    await flushPromises()
    expect(drawn()).toEqual(['1 Shelf false'])
    expect(vm.allOpen).toBe(false)
  })

  it('opens two thousand Things four levels deep a request or two a level', async () => {
    // 20 racks of 10 servers, each a motherboard holding 8 parts.
    const count = (prefix: string, n: number) =>
      Array.from({ length: n }, (_, at) => `${prefix}-${at}`)
    serve((id) =>
      id.startsWith('rack')
        ? count(`srv${id.slice(4)}`, 10)
        : id.startsWith('srv')
          ? [`mb${id.slice(3)}`]
          : id.startsWith('mb')
            ? count(`part${id.slice(2)}`, 8)
            : [],
    )
    const racks = Array.from({ length: 20 }, (_, n) => thing(`rack${n}`, [], 10))
    await tree(racks)
    const vm = wrapper?.vm as unknown as { openAll: () => void; allOpen: boolean }
    vm.openAll()
    await settled()
    // The racks in one, the 200 servers in two, the 200 motherboards in two.
    expect(api.listChildren.mock.calls.map(([query]) => query.parent_id.length)).toEqual([
      20, 100, 100, 100, 100,
    ])
    expect(api.listThings).not.toHaveBeenCalled()
    expect(drawn()).toHaveLength(20 + 200 + 200 + 1600)
    expect(items().filter((one) => !one.querySelector('.t-tree__name'))).toHaveLength(0)
    expect(vm.allOpen).toBe(true)
  })

  it("with no search shows all a node holds, past a request's share and past a page", async () => {
    // 100 boxes on a shelf: most hold 3, nine hold 30, one holds 450.
    const sizes = (id: string) => (id === 'box0' ? 450 : /^box[1-9]$/.test(id) ? 30 : 3)
    serve((id) =>
      /^box\d+$/.test(id) ? Array.from({ length: sizes(id) }, (_, n) => `${id}:${n}`) : [],
    )
    const shelf = step('Shelf')
    const boxes = Array.from({ length: 100 }, (_, n) => thing(`box${n}`, [shelf], sizes(`box${n}`)))
    await tree(boxes, { browse: true })
    const vm = wrapper?.vm as unknown as { openAll: () => void }
    vm.openAll()
    await settled()
    // All a hundred, a few each; the ten holding more, again, more each;
    // what the biggest holds past a page, a page at a time.
    expect(
      api.listChildren.mock.calls.map(([query]) => [query.parent_id.length, query.limit]),
    ).toEqual([
      [100, 20],
      [10, 200],
    ])
    // (The shelf, open from the start, loaded alone as the tree was drawn.)
    expect(api.listThings.mock.calls.map(([query]) => [query.parent_id, query.cursor])).toEqual([
      ['Shelf', undefined],
      ['box0', '200'],
      ['box0', '400'],
    ])
    expect(drawn()).toHaveLength(1 + 100 + 90 * 3 + 9 * 30 + 450)
    expect(items().filter((one) => !one.querySelector('.t-tree__name'))).toHaveLength(0)
  })

  it('stops at a page that brings nothing new, whatever the answer says', async () => {
    const rack = step('Rack')
    // An answer that always says there is more, from the same place.
    api.listThings.mockImplementation(async ({ parent_id }: { parent_id: string }) => {
      const { items } = page(parent_id, parent_id === 'hulk' ? ['CPU', 'RAM'] : ['hulk'])
      return { items, total: 9, has_more: true, next_cursor: 'again' }
    })
    await tree([thing('hulk', [rack], 9)], { browse: true })
    items()[1]?.querySelector<HTMLElement>('.t-tree__chevron')?.click()
    await settled()
    expect(api.listThings.mock.calls.filter(([query]) => query.parent_id === 'hulk')).toHaveLength(
      2,
    )
    expect(rowsOf(items()).slice(2)).toEqual([
      '3 CPU ',
      '3 RAM ',
      '3 7 more · open it to see all ',
      '2 8 more · open it to see all ',
    ])
  })

  it('says each could not be loaded when the request fails', async () => {
    const rack = step('Rack', false)
    api.listChildren.mockRejectedValue(new Error('offline'))
    await tree([thing('hulk', [rack], 2), thing('nas', [rack], 1)])
    items()[1]?.focus()
    key('*')
    await flushPromises()
    expect(rowsOf(items()).filter((row) => row.includes('Could not'))).toEqual([
      '3 Could not be loaded · Try again ',
      '3 Could not be loaded · Try again ',
    ])
  })
})
