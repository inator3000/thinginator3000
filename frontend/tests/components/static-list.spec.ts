// A static list's page: its Things in its own order, each with its note,
// as rows, cards or a table. An owner or editor moves a Thing up or down
// (the server keeps the order; one made on a list that changed meanwhile is
// refused and the list reloads), writes a note, takes a Thing out, and what
// they pick to show it in is saved as the list's. A viewer may sort it
// another way for themself, and nothing is saved. A saved search's address
// opens the Things page with it. Until its Things answer it says it is
// loading them, not that it is empty.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { ApiError } from '@inator3000/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'
import {
  dialogButton,
  item,
  pick,
  SEARCH,
  settle,
  thing,
  typeInto,
  WISHLIST,
} from './lists-support'
import { pressSaveKey } from './save-key'

const api = vi.hoisted(() => ({
  getList: vi.fn(),
  listItems: vi.fn(),
  updateList: vi.fn(),
  reorderList: vi.fn(),
  updateListItem: vi.fn(),
  removeListItem: vi.fn(),
  listThings: vi.fn(),
  addListItem: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(),
  listReservations: vi.fn(),
  removeReservation: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ListView from '../../src/views/lists/ListView.vue'

let wrapper: ReturnType<typeof mount> | undefined
let router: Router
const Elsewhere = { render: () => h('p', 'elsewhere') }
const ITEMS = [item('Lens', 0, 'the 50mm one'), item('Amp', 1), item('Tripod', 2, 'carbon')]

function as(role: 'owner' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
}

async function open(path = '/lists/l-wish') {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lists/:id', component: ListView },
      { path: '/:rest(.*)*', component: Elsewhere },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

// The list's Things as drawn: the tree's top level (its first view), or
// the cards' names.
const names = () =>
  [...document.querySelectorAll('[role="tree"] > [aria-level="1"] .t-tree__label')]
    .map((one) => one.textContent?.trim())
    .filter((one) => one)
const notes = () =>
  [...document.querySelectorAll('.t-tree__note, .t-row__note')].map((one) => one.textContent)
const views = () =>
  [...document.querySelectorAll('[role="radio"]')].map((one) => ({
    name: one.getAttribute('aria-label') || one.textContent?.trim(),
    on: one.getAttribute('aria-checked') === 'true',
  }))
const treeRows = () =>
  [...document.querySelectorAll<HTMLElement>('[role="tree"] > [role="treeitem"]')].map(
    (row) =>
      `${row.getAttribute('aria-level')}:${row.querySelector('.t-tree__label')?.textContent?.trim()}`,
  )
const headers = () =>
  [...document.querySelectorAll('.ik-data-table thead th')].map((th) => th.textContent?.trim())
const column = (index: number) =>
  [...document.querySelectorAll('.ik-data-table tbody tr')].map((tr) =>
    tr.querySelectorAll('td')[index]?.textContent?.trim(),
  )
const byLabel = (label: string) =>
  document.querySelector<HTMLButtonElement>(`[aria-label="${label}"]`)
const button = (label: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === label,
  )

beforeEach(() => {
  as('owner')
  api.getList.mockResolvedValue(WISHLIST)
  api.listItems.mockResolvedValue({ items: ITEMS, total: 3 })
  api.classes.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.updateList.mockImplementation(async (_id, patch) => ({ ...WISHLIST, ...patch }))
  api.reorderList.mockImplementation(async (_id, ids) => ({ thing_ids: ids }))
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

describe('a static list', () => {
  it('shows its Things in its own order, each with its note', async () => {
    await open()
    expect(document.querySelector('h1')?.textContent).toContain('Wishlist')
    expect(names()).toEqual(['Lens', 'Amp', 'Tripod'])
    expect(notes()).toEqual(['the 50mm one', 'carbon'])
    expect(api.listItems).toHaveBeenCalledWith('l-wish', { fields: [], sort: 'manual' })
  })

  it('says it is loading its Things, not that it is empty, until they answer', async () => {
    let answer: (body: { items: unknown[]; total: number }) => void = () => {}
    api.listItems.mockImplementation(() => new Promise((resolve) => (answer = resolve)))
    await open()
    const page = () => document.body.textContent ?? ''
    expect(document.querySelector('h1')?.textContent).toContain('Wishlist')
    expect(page()).toContain('Loading')
    expect(page()).not.toContain('Nothing in this list yet')

    answer({ items: ITEMS, total: 3 })
    await flushPromises()
    expect(names()).toEqual(['Lens', 'Amp', 'Tripod'])
    expect(page()).not.toContain('Loading')
  })

  it('says it is empty once its Things answer with none', async () => {
    api.getList.mockResolvedValue({ ...WISHLIST, item_count: 0 })
    api.listItems.mockResolvedValue({ items: [], total: 0 })
    await open()
    expect(document.body.textContent).toContain('Nothing in this list yet')
    expect(document.body.textContent).not.toContain('Loading')
  })

  // On a card the note ran into "Top level" above it, both the same
  // dim line. A Thing with no place says nothing about it; one with a place
  // shows the path; the note is a line of its own, the whole of it in its title.
  for (const view of ['rows', 'cards'] as const)
    it(`as ${view === 'rows' ? 'the tree' : view}, shows where a Thing lives only when it has a place, and its note apart`, async () => {
      const long = 'A long note about this one that says a lot more than two lines of a card hold'
      const rack = [
        { id: '019f0000-0000-7000-8000-0000000000a1', name: 'Kitchen' },
        { id: '019f0000-0000-7000-8000-0000000000a2', name: 'Rack' },
      ]
      const lens = item('Lens', 0, long)
      api.getList.mockResolvedValue({ ...WISHLIST, view })
      api.listItems.mockResolvedValue({
        items: [
          { ...lens, thing: { ...lens.thing, path: rack } },
          item('Amp', 1),
          item('Cap', 2, 'black'),
        ],
        total: 3,
      })
      await open()
      const [card, row] =
        view === 'cards' ? ['.t-tile', '.t-tile__note'] : ['[role="treeitem"]', '.t-tree__note']
      const shown = [...document.querySelectorAll<HTMLElement>(card)]
      expect(shown).toHaveLength(3)
      const [placed, bare, noted] = shown
      expect(document.body.textContent).not.toContain('Top level')
      expect(placed.querySelector('.t-path')?.textContent?.replace(/\u00a0/g, ' ')).toBe(
        'Kitchen › Rack',
      )
      expect(bare.querySelector('.t-path')).toBeNull()
      expect(bare.querySelector(row)).toBeNull()
      for (const [one, text] of [
        [placed, long],
        [noted, 'black'],
      ] as const) {
        const note = one.querySelector<HTMLElement>(row)
        expect(note?.textContent?.trim()).toBe(text)
        expect(note?.title).toBe(text)
        // Words only: no note icon before them.
        expect(note?.querySelector('svg')).toBeNull()
      }
      // Its own line, not part of the path's.
      expect(placed.querySelector('.t-path')?.contains(placed.querySelector(row))).toBe(false)
      expect(placed.querySelector(row)?.contains(placed.querySelector('.t-path'))).toBe(false)
    })

  it('has Add things in its header, then the ⋮ in the corner: Rename, Add description, Share link and Delete list', async () => {
    await open()
    const actions = [
      ...document.querySelectorAll<HTMLElement>('.ik-page-header__actions > :not([hidden])'),
    ].map(
      (one) =>
        one.querySelector('[aria-haspopup="menu"]')?.getAttribute('aria-label') ??
        one.textContent?.trim(),
    )
    expect(actions).toEqual(['Add things', 'List actions'])
    const menu = byLabel('List actions')
    menu?.click()
    await flushPromises()
    const list = document.getElementById(menu?.getAttribute('aria-controls') ?? '')
    const rows = [...(list?.querySelectorAll('[role="menuitem"]') ?? [])].map((one) =>
      one.textContent?.trim(),
    )
    expect(rows).toEqual(['Rename', 'Add description', 'Share link…', 'Delete list'])
  })

  it('moves a Thing down, and the server is sent the whole new order', async () => {
    await open()
    byLabel('Move Lens down')?.click()
    await flushPromises()
    expect(names()).toEqual(['Amp', 'Lens', 'Tripod'])
    expect(api.reorderList).toHaveBeenCalledWith(
      'l-wish',
      ['Amp', 'Lens', 'Tripod'].map(
        (name) => ITEMS.find((one) => one.thing.name === name)!.thing.id,
      ),
    )
    expect(byLabel('Move Amp up')?.disabled).toBe(true)
  })

  it('reloads the list when its order was changed meanwhile', async () => {
    api.reorderList.mockRejectedValueOnce(
      new ApiError(new Response(null, { status: 409 }), 'stale', {
        detail: { code: 'list.order_stale', message: 'The list changed meanwhile' },
      }),
    )
    await open()
    api.listItems.mockResolvedValueOnce({ items: [ITEMS[2], ITEMS[0]], total: 2 })
    byLabel('Move Lens down')?.click()
    await flushPromises()
    // As the server has it now, not as it was moved here.
    expect(names()).toEqual(['Tripod', 'Lens'])
  })

  it('shows who reserved what in shown mode, and removes one reservation from the Thing’s ⋮', async () => {
    const [lens, amp] = [ITEMS[0]!.thing, ITEMS[1]!.thing]
    api.getList.mockResolvedValue({ ...WISHLIST, reservations: 'shown' })
    api.listItems.mockResolvedValue({
      items: [{ ...ITEMS[0]!, thing: { ...lens, quantity: 3 } }, ...ITEMS.slice(1)],
      total: 3,
    })
    api.listReservations.mockResolvedValue({
      reservations: 'shown',
      total: 3,
      items: [
        { id: 'r1', thing_id: lens.id, name: 'Anna', count: 1, created_at: '2026-11-17T00:00:00Z' },
        { id: 'r2', thing_id: amp.id, name: null, count: 1, created_at: '2026-11-17T00:00:00Z' },
        { id: 'r3', thing_id: amp.id, name: 'Bob', count: 1, created_at: '2026-11-17T00:00:00Z' },
      ],
    })
    api.removeReservation.mockResolvedValue(undefined)
    await open()

    const rows = [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')]
    expect(rows[0]?.textContent).toContain('1 of 3 reserved · Anna')
    expect(rows[1]?.textContent).toContain('Over-reserved · anonymous, Bob')
    expect(rows[2]?.textContent).not.toContain('eserved')

    await pick('Amp: list item actions', 'Remove reservation · Bob')
    expect(api.removeReservation).toHaveBeenCalledWith('l-wish', 'r3')
    expect(document.querySelectorAll('[role="treeitem"]')[1]?.textContent).toContain(
      'Reserved · anonymous',
    )
  })

  it('shows no one’s reservation on its Things in surprise mode', async () => {
    api.getList.mockResolvedValue({ ...WISHLIST, reservations: 'surprise' })
    await open()
    expect(api.listReservations).not.toHaveBeenCalled()
    expect(document.body.textContent).not.toContain('eserved')
  })

  it('Ctrl+S in the note saves it as Save does, and nothing while unchanged', async () => {
    api.updateListItem.mockImplementation(async (_id, thingId, note) => ({
      ...ITEMS.find((one) => one.thing.id === thingId)!,
      note,
    }))
    await open()
    await pick('Amp: list item actions', 'Edit note')
    const field = document.querySelector('dialog[open] input[aria-label="Note"]')
    expect(await pressSaveKey(field)).toBe(true)
    expect(api.updateListItem).not.toHaveBeenCalled()
    await typeInto('Note', 'used is fine')
    await pressSaveKey(field)
    await settle()
    expect(api.updateListItem).toHaveBeenCalledExactlyOnceWith(
      'l-wish',
      ITEMS[1]!.thing.id,
      'used is fine',
    )
  })

  it('writes a note and takes a Thing out', async () => {
    api.updateListItem.mockImplementation(async (_id, thingId, note) => ({
      ...ITEMS.find((one) => one.thing.id === thingId)!,
      note,
    }))
    api.removeListItem.mockResolvedValue({})
    await open()
    await pick('Amp: list item actions', 'Edit note')
    await typeInto('Note', '  used is fine ')
    dialogButton('Save')?.click()
    await settle()
    const amp = ITEMS[1]!.thing.id
    expect(api.updateListItem).toHaveBeenCalledWith('l-wish', amp, 'used is fine')
    expect(notes()).toEqual(['the 50mm one', 'used is fine', 'carbon'])

    // Taking it out asks first: its note and any reservations of it go for good.
    await pick('Tripod: list item actions', 'Remove from list')
    expect(document.querySelector('dialog[open]')?.textContent).toContain(
      'Take “Tripod” out of “Wishlist”?',
    )
    dialogButton('Cancel')?.click()
    await settle()
    expect(api.removeListItem).not.toHaveBeenCalled()
    expect(names()).toEqual(['Lens', 'Amp', 'Tripod'])

    await pick('Tripod: list item actions', 'Remove from list')
    dialogButton('Take out')?.click()
    await settle()
    expect(api.removeListItem).toHaveBeenCalledTimes(1)
    expect(api.removeListItem).toHaveBeenCalledWith('l-wish', ITEMS[2]!.thing.id)
    expect(names()).toEqual(['Lens', 'Amp'])
  })

  it('takes it out of the list it asked about, even when the page went on to another', async () => {
    const GIFTS = { ...WISHLIST, id: 'l-gifts', name: 'Gifts' }
    api.getList.mockImplementation(async (id: string) => (id === GIFTS.id ? GIFTS : WISHLIST))
    api.removeListItem.mockResolvedValue({})
    await open()
    await pick('Tripod: list item actions', 'Remove from list')
    await router.push('/lists/l-gifts')
    await settle()
    expect(api.getList).toHaveBeenLastCalledWith('l-gifts')
    dialogButton('Take out')?.click()
    await settle()
    expect(api.removeListItem).toHaveBeenCalledTimes(1)
    expect(api.removeListItem).toHaveBeenCalledWith('l-wish', ITEMS[2]!.thing.id)
    // Gifts, shown now, still holds its own Tripod.
    expect(names()).toEqual(['Lens', 'Amp', 'Tripod'])
  })

  it('shows a table with a Note column, and the table it picks is kept as the list’s', async () => {
    api.getList.mockResolvedValue({ ...WISHLIST, view: 'table', columns: ['name', 'status'] })
    await open()
    const headers = [...document.querySelectorAll('.ik-data-table thead th')].map((th) =>
      th.textContent?.trim(),
    )
    expect(headers).toEqual(['#', 'Name', 'Status', 'Note', 'Actions'])
    const firstRow = [...document.querySelectorAll('.ik-data-table tbody tr')][0]
    expect(firstRow?.textContent).toContain('the 50mm one')

    // A header's sort is the list's from now on, for everyone.
    ;[...document.querySelectorAll<HTMLElement>('.ik-data-table thead th')]
      .find((th) => th.textContent?.trim() === 'Status')
      ?.querySelector('button')
      ?.click()
    await flushPromises()
    expect(api.updateList).toHaveBeenCalledWith('l-wish', {
      sort: 'status',
      sort_field: null,
      direction: 'asc',
    })
    expect(api.listItems).toHaveBeenLastCalledWith('l-wish', {
      fields: [],
      sort: 'status',
      direction: 'asc',
    })
    // Sorted another way, it has no up and down: its own order is not what shows.
    expect(byLabel('Move Lens down')).toBeNull()
  })

  it('shows a Thing added in a table with class fields with its fields, like the rest', async () => {
    const withRam = (name: string, position: number, ram: string) => ({
      ...item(name, position),
      thing: thing(name, { 'server.ram': ram }),
    })
    const before = [withRam('Lens', 0, '16'), withRam('Amp', 1, '32')]
    const added = withRam('Hulk', 2, '128')
    api.getList.mockResolvedValue({ ...WISHLIST, view: 'table', columns: ['name', 'server.ram'] })
    let held = before
    api.listItems.mockImplementation(async () => ({ items: held, total: held.length }))
    api.listThings.mockResolvedValue({ items: [thing('Hulk')], next_cursor: null, has_more: false })
    // The add's own answer carries no class fields.
    api.addListItem.mockImplementation(async () => {
      held = [...before, added]
      return item('Hulk', 2)
    })
    await open()
    expect(api.listItems).toHaveBeenLastCalledWith('l-wish', {
      fields: ['server.ram'],
      sort: 'manual',
    })
    expect(document.querySelectorAll('.ik-data-table tbody tr')).toHaveLength(2)

    button('Add things')?.click()
    await settle()
    byLabel('Add Hulk')?.click()
    await settle()
    const rows = [...document.querySelectorAll('.ik-data-table tbody tr')]
    expect(rows.map((row) => row.textContent)).toHaveLength(3)
    expect(rows[2]?.textContent).toContain('Hulk')
    expect(rows[2]?.textContent).toContain('128')
  })

  it('lets a viewer sort it another way for themself, and saves nothing', async () => {
    as('viewer')
    await open()
    expect(byLabel('Lens: list item actions')).toBeNull()
    expect(button('Add things')).toBeUndefined()
    // The list's own order has no way to turn: the sort shows no arrow until a field is picked.
    const arrows = () =>
      document.querySelectorAll('[aria-label="Sort ascending"], [aria-label="Sort descending"]')
    expect(arrows()).toHaveLength(0)
    document.querySelector<HTMLElement>('[aria-label^="Sort by"]')?.click()
    await flushPromises()
    ;[...document.querySelectorAll<HTMLElement>('[role="option"]')]
      .find((one) => one.textContent?.includes('Name'))
      ?.click()
    await flushPromises()
    expect(api.listItems).toHaveBeenLastCalledWith('l-wish', {
      fields: [],
      sort: 'name',
      direction: 'asc',
    })
    expect(arrows()).toHaveLength(1)
    expect(api.updateList).not.toHaveBeenCalled()
  })

  it('offers its own order and the Things page’s sorts; Recently changed starts with the last edited and is kept', async () => {
    await open()
    document.querySelector<HTMLElement>('[aria-label^="Sort by"]')?.click()
    await flushPromises()
    const options = () => [...document.querySelectorAll<HTMLElement>('[role="option"]')]
    expect(options().map((one) => one.textContent?.trim())).toEqual([
      'Own order',
      'Name',
      'Recently added',
      'Recently changed',
      'Bought',
      'Price',
      'Warranty ends',
    ])
    options()
      .find((one) => one.textContent?.trim() === 'Recently changed')
      ?.click()
    await flushPromises()
    expect(api.listItems).toHaveBeenLastCalledWith('l-wish', {
      fields: [],
      sort: 'changed',
      direction: 'desc',
    })
    expect(api.updateList).toHaveBeenCalledWith('l-wish', {
      sort: 'changed',
      sort_field: null,
      direction: 'desc',
    })
  })

  it('opens a saved search’s address as the Things page with it', async () => {
    api.getList.mockResolvedValue(SEARCH)
    await open('/lists/l-search')
    expect(router.currentRoute.value.fullPath).toBe('/things?list=l-search')
    expect(api.listItems).not.toHaveBeenCalled()
  })

  it('offers Tree, Cards and Table, as the Things page does, and keeps the tree as the list’s first view', async () => {
    await open()
    expect(views()).toEqual([
      { name: 'Tree', on: true },
      { name: 'Cards', on: false },
      { name: 'Table', on: false },
    ])
    ;(document.querySelectorAll<HTMLElement>('[role="radio"]')[1] as HTMLElement).click()
    await flushPromises()
    expect(api.updateList).toHaveBeenLastCalledWith('l-wish', { view: 'cards' })
    ;(document.querySelectorAll<HTMLElement>('[role="radio"]')[0] as HTMLElement).click()
    await flushPromises()
    // Stored as every list and saved view stores the first view.
    expect(api.updateList).toHaveBeenLastCalledWith('l-wish', { view: 'rows' })
    expect(names()).toEqual(['Lens', 'Amp', 'Tripod'])
  })

  it('draws its Things as the tree’s top level in its own order, and opens one into what is inside it', async () => {
    const amp = { ...item('Amp', 1), thing: { ...thing('Amp'), inside_count: 2 } }
    api.listItems.mockResolvedValue({ items: [ITEMS[0], amp, ITEMS[2]], total: 3 })
    api.listThings.mockResolvedValue({
      items: [
        { ...thing('Tube'), parent_id: amp.thing.id },
        { ...thing('Fuse'), parent_id: amp.thing.id },
      ],
      total: 2,
      next_cursor: null,
      has_more: false,
    })
    await open()
    expect(treeRows()).toEqual(['1:Lens', '1:Amp', '1:Tripod'])
    expect(document.querySelector('[role="tree"]')?.getAttribute('aria-label')).toBe(
      'Things in Wishlist',
    )

    const ampRow = document.querySelectorAll<HTMLElement>('[role="treeitem"]')[1] as HTMLElement
    expect(ampRow.getAttribute('aria-expanded')).toBe('false')
    ampRow.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
    await flushPromises()
    expect(api.listThings).toHaveBeenCalledWith(
      expect.objectContaining({ parent_id: amp.thing.id }),
    )
    expect(treeRows()).toEqual(['1:Lens', '1:Amp', '2:Fuse', '2:Tube', '1:Tripod'])
    // Its moves are the list's, on its top-level rows only.
    expect(byLabel('Move Amp down')).not.toBeNull()
    expect(byLabel('Move Tube down')).toBeNull()
  })

  it('shows a Thing of the list that is inside another one once, in its place in the list', async () => {
    const bag = { ...item('Bag', 0), thing: { ...thing('Bag'), inside_count: 1 } }
    const torch = { ...item('Torch', 1), thing: { ...thing('Torch'), parent_id: bag.thing.id } }
    api.listItems.mockResolvedValue({ items: [bag, torch], total: 2 })
    api.listThings.mockResolvedValue({
      items: [torch.thing],
      total: 1,
      next_cursor: null,
      has_more: false,
    })
    await open()
    ;(document.querySelector<HTMLElement>('[role="treeitem"]') as HTMLElement).dispatchEvent(
      new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }),
    )
    await flushPromises()
    expect(treeRows()).toEqual(['1:Bag', '1:Torch'])
  })

  it('has the list’s own order as the table’s # column, and a press on it sorts by that order again', async () => {
    api.getList.mockResolvedValue({
      ...WISHLIST,
      view: 'table',
      columns: ['name'],
      sort: 'name',
      direction: 'asc',
    })
    // By name: Amp (2nd in the list), Lens (1st), Tripod (3rd).
    api.listItems.mockResolvedValue({ items: [ITEMS[1], ITEMS[0], ITEMS[2]], total: 3 })
    await open()
    expect(headers()).toEqual(['#', 'Name', 'Note', 'Actions'])
    expect(column(0)).toEqual(['2', '1', '3'])

    api.listItems.mockResolvedValue({ items: ITEMS, total: 3 })
    ;[...document.querySelectorAll<HTMLElement>('.ik-data-table thead th')]
      .find((th) => th.textContent?.trim() === '#')
      ?.querySelector('button')
      ?.click()
    await flushPromises()
    expect(api.updateList).toHaveBeenLastCalledWith(
      'l-wish',
      expect.objectContaining({ sort: 'manual' }),
    )
    expect(api.listItems).toHaveBeenLastCalledWith('l-wish', { fields: [], sort: 'manual' })
    expect(column(0)).toEqual(['1', '2', '3'])
    expect(document.querySelector('.ik-data-table thead th[aria-sort]')?.textContent?.trim()).toBe(
      '#',
    )
    expect(byLabel('Move Lens down')).not.toBeNull()
  })
})
