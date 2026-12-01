// The Things page's tree as rows: what each place and Thing holds ("N inside",
// gone Things left out as its Inside leaves them out), "empty" for a place
// holding nothing, a folded chain named whole for a screen reader, the rest
// of a place's contents loaded when asked for, and the places alone.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({ listThings: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { PlaceNode, ThingListItem } from '../../src/api/contracts'
import ThingTree from '../../src/components/ThingTree.vue'

const step = (id: string, is_place = true, status = 'owned') => ({ id, name: id, is_place, status })
function thing(
  id: string,
  path: ReturnType<typeof step>[],
  counts: { children?: number; inside?: number; place?: boolean; status?: string } = {},
) {
  return {
    id,
    name: id,
    is_place: counts.place ?? false,
    status: counts.status ?? 'owned',
    path,
    parent_id: path.at(-1)?.id ?? null,
    children_count: counts.children ?? 0,
    inside_count: counts.inside ?? 0,
    slot_field_id: null,
    manufacturer: null,
    model: null,
    cover: null,
    classes: [],
  } as unknown as ThingListItem
}
function place(
  id: string,
  parent: string | null,
  children: number,
  inside: number,
  path = parent ? [step(parent)] : [],
  status = 'owned',
) {
  return {
    id,
    parent_id: parent,
    path,
    status,
    name: id,
    children_count: children,
    inside_count: inside,
    descendants_count: children,
    cover: null,
  } as unknown as PlaceNode
}

let wrapper: ReturnType<typeof mount> | undefined
// What a Thing holds, asked for as the tree first shows every level open: nothing here.
const nothing = { items: [], total: 0, next_cursor: null, has_more: false }
beforeEach(() => {
  api.listThings.mockReset()
  api.listThings.mockResolvedValue(nothing)
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function tree(props: Record<string, unknown>) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(ThingTree, {
    attachTo: document.body,
    props: { slotNames: new Map(), slotOrder: new Map(), places: [], ...props },
    global: { plugins: [router] },
  })
  await flushPromises()
}
const items = () => [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')]
const key = (name: string) =>
  document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key: name, bubbles: true }))
// Each row as it reads: its name and count, or a row for more.
const texts = () =>
  items().map((one) =>
    ['.t-tree__name', '.t-tree__count', '.t-tree__more']
      .map((part) => one.querySelector(part)?.textContent?.replace(/\s+/g, ' ').trim())
      .filter(Boolean)
      .join(' '),
  )

describe('the Things tree', () => {
  it('counts what each holds that is not gone, and says "empty" for a place holding nothing', async () => {
    // hulk holds 3, 2 of them gone; Garage holds only a gone drill.
    const hulk = thing('hulk', [step('Rack')], { children: 3, inside: 1 })
    const garage = thing('Garage', [], { place: true, children: 1, inside: 0 })
    await tree({ matches: [hulk, garage], places: [place('Rack', null, 1, 1)] })
    expect(texts()).toEqual(['Rack 1 inside', 'hulk 1 inside', 'Garage empty'])
  })
  it('names a folded chain whole, with its count, and nests the match a level under it', async () => {
    const hulk = thing('hulk', [step('Office'), step('Rack')])
    await tree({ matches: [hulk], places: [place('Rack', 'Office', 5, 5)] })
    const [chain, match] = items()
    expect(chain?.getAttribute('aria-label')).toBe('Office › Rack, 5 inside')
    expect(chain?.getAttribute('aria-level')).toBe('1')
    expect(chain?.getAttribute('aria-expanded')).toBe('true')
    expect(match?.getAttribute('aria-level')).toBe('2')
  })

  it('while a page more of matches is to come, calls what a place holds beyond them "more inside", not "not matching"', async () => {
    // Rack holds hulk and nas, both matches, and 2 more; only hulk's page is in.
    const hulk = thing('hulk', [step('Rack')])
    const nas = thing('nas', [step('Rack')])
    const first = [hulk]
    await tree({ matches: first, places: [place('Rack', null, 4, 4)], partial: true })
    expect(texts()).toEqual(['Rack 4 inside', 'hulk', '+3 more inside'])
    // The next page brings nas, the last one: now the rest is what the search leaves out.
    await wrapper?.setProps({ matches: [...first, nas], partial: false })
    await flushPromises()
    expect(texts()).toEqual(['Rack 4 inside', 'hulk', 'nas', '+2 not matching'])
  })

  it('says how many a place holds that the search leaves out ("+3 not matching"), and loads them, gone ones left out', async () => {
    const hulk = thing('hulk', [step('Rack')])
    const nas = thing('nas', [step('Rack')])
    api.listThings.mockResolvedValue({
      items: [hulk, nas, thing('switch', [step('Rack')]), thing('ups', [step('Rack')])],
      total: 4,
      next_cursor: null,
      has_more: false,
    })
    await tree({ matches: [hulk], places: [place('Rack', null, 6, 4)] })
    // Rack holds 4 not gone, one of them shown: 3 the search leaves out.
    expect(texts()).toEqual(['Rack 4 inside', 'hulk', '+3 not matching'])
    items()[2]?.click()
    await flushPromises()
    expect(api.listThings).toHaveBeenCalledWith(
      expect.objectContaining({ parent_id: 'Rack', status: ['owned', 'wanted'] }),
    )
    expect(texts()).toEqual(['Rack 4 inside', 'hulk', 'nas', 'switch', 'ups'])
  })

  it('draws a place inside a Thing in that Thing, each row once, and the keys reach the last', async () => {
    // Garage › Cabinet (a Thing, not a place) › Shelf (a place); tool is in Cabinet.
    const tool = thing('tool', [step('Garage'), step('Cabinet', false)])
    const shelf = thing('Shelf', [step('Garage'), step('Cabinet', false)], { place: true })
    api.listThings.mockResolvedValue({
      items: [shelf, tool],
      total: 2,
      next_cursor: null,
      has_more: false,
    })
    await tree({ matches: [tool, shelf], places: [place('Garage', null, 1, 1)] })
    expect(texts()).toEqual([
      'Garage 1 inside',
      'Cabinet',
      'Shelf empty',
      'tool',
      'Show everything inside',
    ])
    items()[4]?.click()
    await flushPromises()
    expect(texts()).toEqual(['Garage 1 inside', 'Cabinet', 'Shelf empty', 'tool'])
    const keys = items().map((one) => one.dataset.key)
    expect(new Set(keys).size).toBe(keys.length)
    items()[0]?.focus()
    for (let step = 0; step < 5; step++) {
      key('ArrowDown')
      await flushPromises()
    }
    expect(document.activeElement).toBe(items().at(-1))
  })

  it('with the places alone, hangs a place inside a Thing in the place the Thing is in', async () => {
    const garage = thing('Garage', [], { place: true, children: 1, inside: 1 })
    const shelf = thing('Shelf', [step('Garage'), step('Cabinet', false)], { place: true })
    await tree({ matches: [garage, shelf], placesOnly: true })
    expect(texts()).toEqual(['Garage 1 inside', 'Shelf empty'])
    expect(items()[1]?.getAttribute('aria-level')).toBe('2')
    expect(api.listThings).not.toHaveBeenCalled()
  })
  it('sets only the kept matches against what a place holds', async () => {
    // Garage holds 2 kept Things and a gone drill, the search's one match.
    const drill = thing('drill', [step('Garage')], { status: 'gone' })
    await tree({ matches: [drill], places: [place('Garage', null, 3, 2)] })
    expect(texts()).toEqual(['Garage 2 inside', 'drill gone', '+2 not matching'])
  })

  it('marks a gone Thing on the way to a place, and sets it apart from what is inside', async () => {
    // Garage holds a kept Box and a gone OldCabinet; Shelf (a place) is in OldCabinet.
    api.listThings.mockResolvedValue({
      items: [thing('Box', [step('Garage')])],
      total: 1,
      next_cursor: null,
      has_more: false,
    })
    const shelf = thing('Shelf', [step('Garage'), step('OldCabinet', false, 'gone')], {
      place: true,
    })
    await tree({ matches: [shelf], places: [place('Garage', null, 2, 1)] })
    expect(texts()).toEqual([
      'Garage 1 inside',
      'OldCabinet gone',
      'Shelf empty',
      'Show everything inside',
      '+1 not matching',
    ])
    items()[4]?.click()
    await flushPromises()
    expect(texts().slice(0, 2)).toEqual(['Garage 1 inside', 'Box'])
  })
  it('marks a gone place, sets it apart from what is inside, and folds nothing through it', async () => {
    // Garage holds a kept Box, a kept place Shelf and a gone place OldShelf.
    await tree({
      matches: [
        thing('Garage', [], { place: true, children: 3, inside: 2 }),
        thing('OldShelf', [step('Garage')], { place: true, status: 'gone' }),
        thing('Shelf', [step('Garage')], { place: true }),
      ],
      placesOnly: true,
    })
    expect(texts()).toEqual(['Garage 2 inside', 'OldShelf gone empty', 'Shelf empty'])
    // Office › OldRack (gone) › Rack: no row folds a gone place out of sight.
    wrapper?.unmount()
    const hulk = thing('hulk', [step('Office'), step('OldRack', true, 'gone'), step('Rack')])
    await tree({ matches: [hulk] })
    expect(texts().slice(0, 3)).toEqual(['Office', 'OldRack gone', 'Rack'])
  })
  it('with the places alone folds no chain: every place a row of its own', async () => {
    // Office › Rack › Toolbox, the Toolbox the one place found.
    const toolbox = thing('Toolbox', [step('Office'), step('Rack')], { place: true })
    await tree({ matches: [toolbox] })
    expect(texts()).toEqual(['Office›Rack', 'Toolbox empty', 'Show everything inside'])
    wrapper?.unmount()
    await tree({ matches: [toolbox], placesOnly: true })
    expect(texts()).toEqual(['Office', 'Rack', 'Toolbox empty'])
  })
})
