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

async function tree(matches: ThingListItem[]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(ThingTree, {
    attachTo: document.body,
    props: { slotNames: new Map(), slotOrder: new Map(), places: [], matches },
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
        limit: 20,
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

  it('opens all matches a hundred to a request, and closes them again', async () => {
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
    expect(drawn().slice(1, 3)).toEqual(['2 t000 false', '2 t001 false'])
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
