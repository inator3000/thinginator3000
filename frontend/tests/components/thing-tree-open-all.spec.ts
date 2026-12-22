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
// The tree after a Close all, before any of `matches` came, so nothing is
// asked for until a node is opened by hand.
async function closedTree(matches: ThingListItem[], more: Record<string, unknown> = {}) {
  await tree([], more)
  ;(wrapper?.vm as unknown as { closeAll: () => void }).closeAll()
  await wrapper?.setProps({ matches })
  await flushPromises()
}
const chevron = (key: string) =>
  items()
    .find((one) => one.dataset.key === key)
    ?.querySelector<HTMLElement>('.t-tree__chevron')
    ?.click()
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
    await closedTree([thing('hulk', [rack], 2), thing('nas', [rack], 1), thing('switch', [rack])])
    chevron('Rack')
    await flushPromises()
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
    // Every level open as the tree first shows: the matches' contents together.
    await tree(many)
    const vm = wrapper?.vm as unknown as {
      openAll: () => void
      closeAll: () => void
      allOpen: boolean
    }
    expect(api.listChildren.mock.calls.map(([query]) => query.parent_id.length)).toEqual([100, 50])
    expect(vm.allOpen).toBe(true)
    expect(drawn().slice(1, 3)).toEqual(['2 t000 true', '3 t000-part '])
    vm.closeAll()
    await flushPromises()
    expect(drawn()).toEqual(['1 Shelf false'])
    expect(vm.allOpen).toBe(false)
    // Open all again: what came shows with no request.
    vm.openAll()
    await flushPromises()
    expect(vm.allOpen).toBe(true)
    expect(api.listChildren).toHaveBeenCalledTimes(2)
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
    await closedTree(racks)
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

  it("with no search shows all a node holds, past a request's share, and the rest a page at a time", async () => {
    // 100 boxes on a shelf: most hold 3, nine hold 30, one holds 450.
    const sizes = (id: string) => (id === 'box0' ? 450 : /^box[1-9]$/.test(id) ? 30 : 3)
    serve((id) =>
      /^box\d+$/.test(id) ? Array.from({ length: sizes(id) }, (_, n) => `${id}:${n}`) : [],
    )
    // The ten asked for again wait until let through.
    const children = api.listChildren.getMockImplementation()!
    let release: () => void = () => {}
    const held = new Promise<void>((resolve) => (release = resolve))
    api.listChildren.mockImplementation(async (query: { parent_id: string[]; limit: number }) => {
      if (api.listChildren.mock.calls.length > 1) await held
      return children(query)
    })
    const shelf = step('Shelf')
    const boxes = Array.from({ length: 100 }, (_, n) => thing(`box${n}`, [shelf], sizes(`box${n}`)))
    await closedTree(boxes, { browse: true })
    // The shelf opened first, by hand: what it holds comes alone.
    chevron('Shelf')
    await settled()
    const vm = wrapper?.vm as unknown as { openAll: () => void }
    vm.openAll()
    await settled()
    // All a hundred, a few each; the ten holding more, again, a page each.
    expect(
      api.listChildren.mock.calls.map(([query]) => [query.parent_id.length, query.limit]),
    ).toEqual([
      [100, 20],
      [10, 200],
    ])
    const more = () => rowsOf(items().filter((one) => !one.querySelector('.t-tree__name')))
    expect(more()).toEqual(Array.from({ length: 10 }, () => '3 Loading… '))
    release()
    await settled()
    // What the biggest holds past a page waits for its end to near the
    // screen, or a click on it (happy-dom sees no screen).
    expect(more()).toEqual(['3 Show 250 more '])
    // (The shelf, opened first, loaded alone.)
    expect(api.listThings.mock.calls.map(([query]) => query.parent_id)).toEqual(['Shelf'])
    let answer: () => void = () => {}
    const page2 = api.listThings.getMockImplementation()!
    api.listThings.mockImplementationOnce(
      (query) => new Promise((resolve) => (answer = () => resolve(page2(query)))),
    )
    items()
      .find((one) => one.textContent?.includes('Show 250 more'))
      ?.click()
    await settled()
    expect(more()).toEqual(['3 Loading… '])
    answer()
    await settled()
    expect(more()).toEqual(['3 Show 50 more '])
    items()
      .find((one) => one.textContent?.includes('Show 50 more'))
      ?.click()
    await settled()
    expect(api.listThings.mock.calls.map(([query]) => [query.parent_id, query.cursor])).toEqual([
      ['Shelf', undefined],
      ['box0', '200'],
      ['box0', '400'],
    ])
    expect(drawn()).toHaveLength(1 + 100 + 90 * 3 + 9 * 30 + 450)
    expect(more()).toEqual([])
  })

  it('says a next page could not be loaded, and loads it on a click', async () => {
    serve((id) => (id === 'box' ? Array.from({ length: 250 }, (_, n) => `part${n}`) : []))
    const listed = api.listThings.getMockImplementation()!
    api.listThings.mockImplementation(async (query: { cursor?: string }) => {
      if (query.cursor && api.listThings.mock.calls.length === 2) throw new Error('offline')
      return listed(query)
    })
    await closedTree([thing('box', [], 250)], { browse: true })
    chevron('box')
    await settled()
    const last = () => rowsOf(items()).at(-1)
    expect(last()).toBe('2 Show 50 more ')
    items().at(-1)?.click()
    await settled()
    expect(last()).toBe('2 Could not be loaded · Try again ')
    items().at(-1)?.click()
    await settled()
    expect(drawn()).toHaveLength(251)
    expect(
      rowsOf(items()).filter((row) => !row.startsWith('1 box') && !row.includes('part')),
    ).toEqual([])
  })

  it('asks for a next page once however often its row is pressed while it loads', async () => {
    serve((id) => (id === 'box' ? Array.from({ length: 250 }, (_, n) => `part${n}`) : []))
    await closedTree([thing('box', [], 250)], { browse: true })
    chevron('box')
    await settled()
    const listed = api.listThings.getMockImplementation()!
    let answer: () => void = () => {}
    api.listThings.mockImplementation(
      (query) => new Promise((resolve) => (answer = () => resolve(listed(query)))),
    )
    items().at(-1)?.click()
    items().at(-1)?.click()
    await settled()
    expect(rowsOf(items()).at(-1)).toBe('2 Loading… ')
    items().at(-1)?.click()
    answer()
    await settled()
    expect(api.listThings.mock.calls.filter(([query]) => query.cursor)).toHaveLength(1)
    expect(drawn()).toHaveLength(251)
  })

  it('leaves a gone match out of how many more a place holds past a page', async () => {
    serve((id) => (id === 'Rack' ? Array.from({ length: 250 }, (_, n) => `part${n}`) : []))
    const old = { ...thing('old', [step('Rack')]), status: 'gone' } as ThingListItem
    await tree([old], {
      browse: true,
      places: [{ id: 'Rack', name: 'Rack', path: [], inside_count: 250, children_count: 250 }],
    })
    await settled()
    // 200 of the 250 kept, then the gone one the search found: 50 more.
    expect(drawn()).toHaveLength(1 + 200 + 1)
    expect(rowsOf(items()).at(-1)).toBe('2 Show 50 more ')
  })

  it('stops at a page that brings nothing new, whatever the answer says', async () => {
    const rack = step('Rack')
    // An answer that always says there is more, from the same place.
    api.listThings.mockImplementation(async ({ parent_id }: { parent_id: string }) => {
      const { items } = page(parent_id, parent_id === 'hulk' ? ['CPU', 'RAM'] : ['hulk'])
      return { items, total: 9, has_more: true, next_cursor: 'again' }
    })
    await closedTree([thing('hulk', [rack], 9)], { browse: true })
    chevron('Rack')
    await settled()
    chevron('hulk')
    await settled()
    expect(rowsOf(items()).slice(2)).toEqual([
      '3 CPU ',
      '3 RAM ',
      '3 Show 7 more ',
      '2 Show 8 more ',
    ])
    items()[4]?.click()
    await settled()
    expect(api.listThings.mock.calls.filter(([query]) => query.parent_id === 'hulk')).toHaveLength(
      2,
    )
    expect(rowsOf(items()).slice(2, 5)).toEqual([
      '3 CPU ',
      '3 RAM ',
      '3 7 more · open it to see all ',
    ])
  })

  it('with no search loads nothing for an open place whose only Thing is gone', async () => {
    const rack = step('Rack')
    const old = { ...thing('old', [rack]), status: 'gone' } as ThingListItem
    await tree([old], {
      browse: true,
      places: [{ id: 'Rack', name: 'Rack', path: [], inside_count: 0, children_count: 0 }],
    })
    await settled()
    expect(rowsOf(items())).toEqual(['1 Rack true', '2 old '])
    expect(api.listThings).not.toHaveBeenCalled()
    expect(api.listChildren).not.toHaveBeenCalled()
  })

  it('says each could not be loaded when the request fails', async () => {
    const rack = step('Rack', false)
    api.listChildren.mockRejectedValue(new Error('offline'))
    await closedTree([thing('hulk', [rack], 2), thing('nas', [rack], 1)])
    chevron('Rack')
    await flushPromises()
    items()[1]?.focus()
    key('*')
    await flushPromises()
    expect(rowsOf(items()).filter((row) => row.includes('Could not'))).toEqual([
      '3 Could not be loaded · Try again ',
      '3 Could not be loaded · Try again ',
    ])
  })

  it('asks again for what is open after a change, a hundred nodes at a time', async () => {
    const boxes = Array.from({ length: 250 }, (_, n) => thing(`box${n}`, [], 1))
    serve((id) => (id.startsWith('box') ? [`in-${id}`] : []))
    await tree(boxes, { browse: true, revision: 0 })
    await settled()
    expect(drawn()).toHaveLength(500)
    serve((id) => (id.startsWith('box') ? [`new-${id}`] : []))
    const now = api.listChildren.getMockImplementation()!
    let out = 0
    let most = 0
    const asked: number[] = []
    api.listChildren.mockImplementation(async (query: { parent_id: string[] }) => {
      asked.push(query.parent_id.length)
      most = Math.max(most, ++out)
      await Promise.resolve()
      out--
      return now(query)
    })
    await wrapper?.setProps({ revision: 1, matches: [...boxes] })
    await settled()
    await settled()
    expect({ asked, most }).toEqual({ asked: [100, 100, 50], most: 1 })
    expect(drawn().filter((row) => row.includes('in-box'))).toEqual([])
    expect(drawn().filter((row) => row.includes('new-box'))).toHaveLength(250)
  })

  it('keeps a long node as long as it was while it is asked for again', async () => {
    const parts = Array.from({ length: 450 }, (_, n) => `part${n}`)
    serve((id) => (id === 'box' ? parts : []))
    await tree([thing('box', [], 450)], { browse: true, revision: 0 })
    await settled()
    items().at(-1)?.click()
    await settled()
    expect(drawn()).toHaveLength(1 + 400)
    serve((id) => (id === 'box' ? parts.filter((name) => name !== 'part7') : []))
    const lengths = new Set<number>()
    const listed = api.listThings.getMockImplementation()!
    api.listThings.mockImplementation(async (query) => {
      lengths.add(drawn().length)
      return listed(query)
    })
    await wrapper?.setProps({ revision: 1, matches: [thing('box', [], 449)] })
    await settled()
    // Its two pages, with all of what was drawn on the screen until both are in.
    expect([...lengths]).toEqual([401])
    expect(drawn()).toHaveLength(1 + 400)
    expect(drawn().some((row) => row === '2 part7 ')).toBe(false)
    expect(rowsOf(items()).at(-1)).toBe('2 Show 49 more ')
  })
})
