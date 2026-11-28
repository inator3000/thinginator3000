// The Things page's selection mode: Select (or a shift-click) enters it, a
// click then picks a Thing instead of opening it, a shift-click the run since
// the last one, Esc or Done leaves it. "Select all 9" is every Thing the
// search finds, loaded or not: Move, Status, Add class and Delete then go to
// the server by the search, less the Things let go, with the count the bar
// said; when the server finds another count now nothing changed, and the bar
// asks again with that count. The bar at the foot puts them all in a
// list, moves them, sets their status or deletes them, through the bulk
// routes; the toast says how it went, Thing by Thing, and what failed stays
// picked. A viewer has no Select.
import { ApiError } from '@inator/ui-kit/api'
import { ConfirmHost, clearToasts, Toaster } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  // The workspace's default search, as a workspace starts with it.
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  lists: vi.fn(),
  createList: vi.fn(),
  addListItems: vi.fn(),
  bulkThings: vi.fn(),
  bulkThingsBySearch: vi.fn(),
  exportThings: vi.fn(),
  exportPickedCsv: vi.fn(),
}))
vi.mock('@inator/ui-kit/runtime', async (original) => {
  const real = await original<typeof import('@inator/ui-kit/runtime')>()
  return { ...real, downloadBlob: vi.fn() }
})
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { downloadBlob } from '@inator/ui-kit/runtime'
import { workspaceStore } from '../../src/api/client'
import ThingsView from '../../src/views/things/ThingsView.vue'

const id = (name: string) => `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`
const thing = (name: string, extra: Record<string, unknown> = {}) => ({
  id: id(name),
  parent_id: null,
  name,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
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
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields: {},
  ...extra,
})
const NAMES = ['amp', 'box', 'cable', 'drone']
const WISHLIST = {
  id: 'l1',
  kind: 'static',
  name: 'Wishlist',
  item_count: 1,
  q: null,
  status: null,
  place_id: null,
  tag: null,
  view: 'rows',
  columns: [],
  sort: 'manual',
  sort_field: null,
  direction: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}
const GARAGE = {
  id: id('garage'),
  name: 'Garage',
  parent_id: null,
  cover: null,
  children: [],
}

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

function as(role: 'owner' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
}
function page(names: string[], total = names.length) {
  return {
    items: names.map((name) => thing(name, name === 'box' ? { children_count: 2 } : {})),
    next_cursor: null,
    has_more: false,
    total,
  }
}
const results = (outcomes: Record<string, 'done' | 'unchanged' | 'failed'>) => {
  const list = Object.entries(outcomes).map(([name, outcome]) => ({
    id: id(name),
    outcome,
    code: outcome === 'failed' ? 'thing.move_cycle' : null,
    message:
      outcome === 'failed' ? 'A thing cannot be moved into itself or into a thing inside it' : null,
  }))
  const count = (one: string) => list.filter((r) => r.outcome === one).length
  return {
    done: count('done'),
    unchanged: count('unchanged'),
    failed: count('failed'),
    results: list,
  }
}

beforeEach(() => {
  localStorage.clear()
  clearToasts()
  as('owner')
  api.listThings.mockResolvedValue(page(NAMES))
  api.placeTree.mockResolvedValue({ items: [GARAGE] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [WISHLIST] })
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  clearToasts()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
async function open(path = '/things') {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { render: () => h('p', 'thing page') } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost), h(Toaster)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await settle()
}

const button = (text: string, root: ParentNode = document) =>
  [...root.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )
// A Thing in the Things page's tree (each at the top level here).
const row = (name: string) =>
  [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')].find(
    (one) => one.querySelector('.t-tree__label')?.textContent?.trim() === name,
  )
const bar = () => document.querySelector<HTMLElement>('.ik-selection-bar')
const count = () => bar()?.querySelector('.ik-selection-bar__count strong')?.textContent?.trim()
const dialog = () => document.querySelector<HTMLElement>('dialog[open]')
const toasts = () =>
  [...document.querySelectorAll('.ik-toast__text')].map((one) => one.textContent?.trim())
function click(element: HTMLElement | undefined | null, init: MouseEventInit = {}) {
  expect(element).toBeTruthy()
  element?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, ...init }))
}
// The bar's Export menu, and one of its rows.
async function exportMenu(label: string) {
  const trigger = button('Export', bar() ?? document)
  click(trigger)
  await flushPromises()
  const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
  return [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find((one) =>
    one.textContent?.trim().startsWith(label),
  )
}
async function selecting(...names: string[]) {
  click(button('Select'))
  await flushPromises()
  for (const name of names) click(row(name))
  await flushPromises()
}

describe('selecting Things', () => {
  it('Select turns a click into a pick; Esc leaves, dropping what was picked', async () => {
    await open()
    expect(bar()).toBeNull()
    await selecting('amp', 'cable')
    expect(router.currentRoute.value.path).toBe('/things')
    expect(count()).toBe('2 selected')
    expect(row('amp')?.getAttribute('aria-selected')).toBe('true')
    expect(row('box')?.getAttribute('aria-selected')).toBe('false')
    // Picked again: let go.
    click(row('amp'))
    await flushPromises()
    expect(count()).toBe('1 selected')

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(bar()).toBeNull()
    expect(row('cable')?.hasAttribute('aria-selected')).toBe(false)
    click(row('cable'))
    await settle()
    expect(router.currentRoute.value.path).toBe(`/things/${id('cable')}`)
  })

  // The page says nowhere else that a shift-click selects or that Esc leaves:
  // the toggle's tooltip does, while its name stays the one word.
  it("Select's tooltip teaches the shift-click and Done's the Esc; their names stay one word", async () => {
    await open()
    const select = button('Select')
    expect(select?.title).toBe('Select things (or shift-click one)')
    click(select)
    await flushPromises()
    const done = button('Done')
    expect(done?.title).toBe('Done selecting (Esc)')
    expect(button('Select')).toBeUndefined()
  })

  it('a shift-click enters selection and picks the run since the last one', async () => {
    await open()
    click(row('amp'), { shiftKey: true })
    await flushPromises()
    expect(count()).toBe('1 selected')
    click(row('cable'), { shiftKey: true })
    await flushPromises()
    expect(count()).toBe('3 selected')
    expect(row('drone')?.getAttribute('aria-selected')).toBe('false')
  })

  it('Select all names how many the whole search finds; a Thing let go is left out of it', async () => {
    api.listThings.mockResolvedValue(page(NAMES, 9))
    await open()
    await selecting()
    expect(bar()?.textContent).not.toContain('loaded')
    click(button('Select all 9', bar() ?? document))
    await flushPromises()
    expect(count()).toBe('9 selected')
    expect(row('cable')?.getAttribute('aria-selected')).toBe('true')
    click(row('box'))
    await flushPromises()
    expect(count()).toBe('8 selected')
    expect(row('box')?.getAttribute('aria-selected')).toBe('false')
    // Add to list and the exports go Thing by Thing: not for a whole search;
    // the labels take the search itself.
    expect(button('Add to list', bar() ?? document)?.disabled).toBe(true)
    expect(button('Print labels', bar() ?? document)?.disabled).toBe(false)
    expect(button('Move', bar() ?? document)?.disabled).toBe(false)
    click(button('Select all 9', bar() ?? document))
    await flushPromises()
    click(button('Clear', bar() ?? document))
    await flushPromises()
    expect(count()).toBe('0 selected')
    expect(button('Move', bar() ?? document)?.disabled).toBe(true)
  })

  it('Move over Select all goes to the server by the search, less the Thing let go, with the count said; selecting ends', async () => {
    api.listThings.mockResolvedValue(page(NAMES, 9))
    api.bulkThingsBySearch.mockResolvedValue({ count: 8, done: 8, unchanged: 0 })
    await open()
    const asked = api.listThings.mock.calls[0]?.[0] as { q?: string; within?: string }
    await selecting()
    click(button('Select all 9', bar() ?? document))
    await flushPromises()
    click(row('box'))
    await flushPromises()
    click(button('Move', bar() ?? document))
    await settle()
    expect(dialog()?.querySelector('h2')?.textContent).toBe('Move 8 things')
    const garage = [...(dialog()?.querySelectorAll<HTMLElement>('.ik-row__main') ?? [])].find(
      (one) => one.textContent?.includes('Garage'),
    )
    click(garage)
    await settle()
    expect(api.bulkThings).not.toHaveBeenCalled()
    expect(api.bulkThingsBySearch).toHaveBeenCalledWith({
      action: 'move',
      parent_id: id('garage'),
      search: { q: asked.q, within: asked.within },
      exclude_ids: [id('box')],
      count: 8,
    })
    expect(toasts()).toContain('Moved 8 things to Garage')
    expect(bar()).toBeNull()
  })

  it('when the server finds another count now, nothing changed: it asks again with that count, or the list loads again', async () => {
    api.listThings.mockResolvedValue(page(NAMES, 9))
    const changed = (now: number) =>
      new ApiError(
        new Response(null, { status: 409 }),
        'Conflict',
        {
          detail: {
            code: 'thing.bulk_count_changed',
            message: `The search finds ${now} things now, not 9`,
            params: { count: now },
          },
        },
        'POST',
      )
    api.bulkThingsBySearch
      .mockRejectedValueOnce(changed(10))
      .mockResolvedValueOnce({ count: 10, done: 10, unchanged: 0 })
    await open()
    await selecting()
    click(button('Select all 9', bar() ?? document))
    await flushPromises()
    const status = async (label: string) => {
      const trigger = button('Status', bar() ?? document)
      click(trigger)
      await flushPromises()
      const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
      click(
        [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find(
          (one) => one.textContent?.trim() === label,
        ),
      )
      await settle()
    }
    await status('Wanted')
    // Things not loaded change too: asked first.
    expect(dialog()?.querySelector('h2')?.textContent).toBe('Mark 9 things wanted?')
    click(button('Mark wanted', dialog() ?? document))
    await settle()
    expect(dialog()?.querySelector('h2')?.textContent).toBe('The search finds 10 things now')
    click(button('Mark 10', dialog() ?? document))
    await settle()
    expect(api.bulkThingsBySearch.mock.calls.map((call) => call[0].count)).toEqual([9, 10])
    expect(api.bulkThingsBySearch.mock.calls[1][0]).toMatchObject({
      action: 'status',
      status: 'wanted',
      exclude_ids: [],
    })
    expect(toasts()).toContain('Marked 10 things wanted')
    expect(bar()).toBeNull()

    // Said no: nothing more is sent, and the list loads again as it is now.
    api.bulkThingsBySearch.mockReset()
    api.bulkThingsBySearch.mockRejectedValueOnce(changed(7))
    await selecting()
    click(button('Select all 9', bar() ?? document))
    await flushPromises()
    await status('Gone')
    click(button('Mark gone', dialog() ?? document))
    await settle()
    const loads = api.listThings.mock.calls.length
    click(button('Cancel', dialog() ?? document))
    await settle()
    expect(api.bulkThingsBySearch).toHaveBeenCalledTimes(1)
    expect(api.listThings.mock.calls.length).toBeGreaterThan(loads)
    expect(bar()).not.toBeNull()
  })

  it('a viewer has no Select, and a shift-click opens the Thing', async () => {
    as('viewer')
    await open()
    expect(button('Select')).toBeUndefined()
    click(row('amp'), { shiftKey: true })
    await settle()
    expect(bar()).toBeNull()
    expect(router.currentRoute.value.path).toBe(`/things/${id('amp')}`)
  })

  it('the table picks by a checkbox before each name, and the cards by the card', async () => {
    await open('/things?view=table')
    await selecting()
    const boxes = document.querySelectorAll<HTMLInputElement>('.t-table__pick input')
    expect(boxes).toHaveLength(4)
    expect(document.querySelector('.ik-data-table a[href]')).toBeNull()
    boxes[1].click()
    await flushPromises()
    expect(count()).toBe('1 selected')

    await router.replace('/things?view=cards')
    await settle()
    const tiles = document.querySelectorAll<HTMLButtonElement>('button.t-tile')
    expect(tiles).toHaveLength(4)
    // The pick carries over the view it was made in.
    expect(tiles[1].getAttribute('aria-pressed')).toBe('true')
    click(tiles[0])
    await flushPromises()
    expect(count()).toBe('2 selected')
  })
})

describe('the selection bar', () => {
  it('Add to list puts them all in the list picked; one already in it is said, and selecting ends', async () => {
    api.addListItems.mockResolvedValue(results({ amp: 'done', cable: 'unchanged' }))
    await open()
    await selecting('amp', 'cable')
    click(button('Add to list', bar() ?? document))
    await settle()
    expect(dialog()?.textContent).toContain('Add 2 things to a list')
    click(dialog()?.querySelector<HTMLElement>('[aria-label="Add to Wishlist"]'))
    await settle()
    expect(api.addListItems).toHaveBeenCalledWith('l1', [id('amp'), id('cable')], null)
    expect(toasts()).toContain('Added 2 things to “Wishlist”; 1 was in it already')
    expect(bar()).toBeNull()
  })

  it('Add to list says its note is for the things picked, and puts it beside each of them', async () => {
    api.addListItems.mockResolvedValue(results({ amp: 'done', cable: 'done' }))
    await open()
    await selecting('amp', 'cable')
    click(button('Add to list', bar() ?? document))
    await settle()
    const note = dialog()?.querySelector<HTMLInputElement>(
      'input[aria-label="Note in the list for these things"]',
    )
    expect(note).toBeTruthy()
    expect(dialog()?.textContent).toContain('shown beside each of them')
    if (note) {
      note.value = ' for Dad '
      note.dispatchEvent(new Event('input'))
    }
    await flushPromises()
    click(dialog()?.querySelector<HTMLElement>('[aria-label="Add to Wishlist"]'))
    await settle()
    expect(api.addListItems).toHaveBeenCalledWith('l1', [id('amp'), id('cable')], 'for Dad')
  })

  it('Add to list for one Thing says its note is for this thing', async () => {
    await open()
    await selecting('drone')
    click(button('Add to list', bar() ?? document))
    await settle()
    expect(
      dialog()?.querySelector('input[aria-label="Note in the list for this thing"]'),
    ).toBeTruthy()
    expect(dialog()?.textContent).toContain('shown beside it')
  })

  it('Add to list makes a new list named there and puts them in it', async () => {
    api.createList.mockResolvedValue({ ...WISHLIST, id: 'l2', name: 'To sell', item_count: 0 })
    api.addListItems.mockResolvedValue(results({ drone: 'done' }))
    await open()
    await selecting('drone')
    click(button('Add to list', bar() ?? document))
    await settle()
    const name = dialog()?.querySelector<HTMLInputElement>('input[aria-label="New list name"]')
    expect(name).toBeTruthy()
    if (name) {
      name.value = 'To sell'
      name.dispatchEvent(new Event('input'))
    }
    await flushPromises()
    click(button('Create and add', dialog() ?? document))
    await settle()
    expect(api.createList).toHaveBeenCalledWith({ kind: 'static', name: 'To sell' })
    expect(api.addListItems).toHaveBeenCalledWith('l2', [id('drone')], null)
  })

  it('Add class gives them all the class picked; one that had it is said, one that failed stays picked', async () => {
    api.classes.mockResolvedValue({
      items: [
        { id: 'c1', name: 'Server', description: null, fields: [], things_count: 0 },
        { id: 'c2', name: 'Phone', description: null, fields: [], things_count: 0 },
      ],
    })
    api.bulkThings.mockResolvedValue(results({ amp: 'done', cable: 'unchanged', box: 'failed' }))
    await open()
    await selecting('amp', 'cable', 'box')
    click(button('Add class', bar() ?? document))
    await settle()
    expect(dialog()?.textContent).toContain('Add a class to 3 things')
    click(dialog()?.querySelector<HTMLElement>('[aria-label="Add Phone"]'))
    await settle()
    expect(api.bulkThings).toHaveBeenCalledWith({
      action: 'class',
      ids: [id('amp'), id('box'), id('cable')],
      class_id: 'c2',
    })
    expect(toasts()[0]).toMatch(
      /^Gave 2 of 3 things the class “Phone”; 1 had it already; 1 failed: “box”/,
    )
    expect(count()).toBe('1 selected')
    expect(row('box')?.getAttribute('aria-selected')).toBe('true')
  })

  it('Export puts the picked in one ZIP, with what they hold unless told otherwise; selection stays', async () => {
    api.exportThings.mockResolvedValue(
      new Response(new Blob(['zip']), {
        headers: { 'content-disposition': 'attachment; filename="2 things 2026-11-15.zip"' },
      }),
    )
    await open()
    await selecting('amp', 'box')
    click(await exportMenu('Export ZIP…'))
    await settle()
    expect(dialog()?.textContent).toContain('Export 2 things')
    // The box holds others: the dialog offers to leave them out.
    expect(dialog()?.textContent).toContain('One of them holds other things')
    click(button('Export', dialog() ?? document))
    await settle()
    expect(api.exportThings).toHaveBeenCalledWith([id('amp'), id('box')], true, false)
    expect(downloadBlob).toHaveBeenCalledWith(expect.any(Blob), '2 things 2026-11-15.zip')
    expect(count()).toBe('2 selected')
  })

  it('Export says it takes up to 200 picked and offers no export past that', async () => {
    const many = Array.from({ length: 201 }, (_, n) => `t${String(n).padStart(3, '0')}`)
    api.listThings.mockResolvedValue(page(many))
    await open()
    click(button('Select'))
    await flushPromises()
    click(button('Select all 201', bar() ?? document))
    await flushPromises()
    expect(count()).toBe('201 selected')
    const csv = await exportMenu('Export CSV')
    expect(csv?.getAttribute('aria-disabled') ?? String(csv?.hasAttribute('disabled'))).toBe('true')
    expect(csv?.textContent).toContain('Up to 200 picked things at a time')
    click(await exportMenu('Export ZIP…'))
    await settle()
    expect(dialog()?.textContent).toContain('An export takes up to 200 picked things at a time')
    expect(button('Export', dialog() ?? document)?.disabled).toBe(true)
    expect(api.exportThings).not.toHaveBeenCalled()
    expect(api.exportPickedCsv).not.toHaveBeenCalled()
  })

  it('Export CSV saves the picked in their order with the columns the table shows; selection stays', async () => {
    api.exportPickedCsv.mockResolvedValue(
      new Response(new Blob(['\ufeffName\r\n']), {
        headers: {
          'content-disposition': `attachment; filename*=UTF-8''2%20things%202026-11-22.csv`,
        },
      }),
    )
    await open()
    await selecting('box', 'amp')
    click(await exportMenu('Export CSV'))
    await settle()
    // In the list's order; Status is left out of the table under the default search's status:owned.
    expect(api.exportPickedCsv).toHaveBeenCalledWith(
      [id('amp'), id('box')],
      ['name', 'class', 'place', 'quantity'],
    )
    expect(downloadBlob).toHaveBeenCalledWith(expect.any(Blob), '2 things 2026-11-22.csv')
    expect(dialog()).toBeNull()
    expect(count()).toBe('2 selected')
  })

  it('Export CSV that fails says why and keeps the picked', async () => {
    api.exportPickedCsv.mockRejectedValue(new Error('Too many exports; try again in a minute'))
    await open()
    await selecting('amp')
    click(await exportMenu('Export CSV'))
    await settle()
    expect(downloadBlob).not.toHaveBeenCalled()
    expect(toasts().join(' ')).toMatch(/CSV|Too many exports/)
    expect(count()).toBe('1 selected')
  })

  it('Move moves them where picked; what failed is said by name and stays picked', async () => {
    api.bulkThings.mockResolvedValue(results({ amp: 'done', box: 'failed' }))
    // More than a page: the list comes again as long as it was, so what failed stays in it.
    const more = Array.from({ length: 116 }, (_, n) => `z${String(n).padStart(3, '0')}`)
    api.listThings.mockResolvedValue(page([...NAMES, ...more]))
    await open()
    await selecting('amp', 'box')
    const asked = api.listThings.mock.calls.length
    click(button('Move', bar() ?? document))
    await settle()
    const garage = [...(dialog()?.querySelectorAll<HTMLElement>('.ik-row__main') ?? [])].find(
      (one) => one.textContent?.includes('Garage'),
    )
    click(garage)
    await settle()
    expect(api.bulkThings).toHaveBeenCalledWith({
      action: 'move',
      ids: [id('amp'), id('box')],
      parent_id: id('garage'),
    })
    expect(toasts()).toContain(
      'Moved 1 of 2 things to Garage; 1 failed: “box”: A thing cannot be moved into itself or into a thing inside it',
    )
    expect(count()).toBe('1 selected')
    expect(row('box')?.getAttribute('aria-selected')).toBe('true')
    // The list comes again, as long as it was.
    expect(api.listThings.mock.calls.length).toBeGreaterThan(asked)
    expect(api.listThings.mock.calls.at(-1)?.[0]).toMatchObject({ limit: 120 })
  })

  it('while an action runs nothing leaves selection, and the list loads again once it ends', async () => {
    let answer: (body: unknown) => void = () => {}
    api.bulkThings.mockReturnValue(new Promise((resolve) => (answer = resolve)))
    await open()
    await selecting('amp', 'drone')
    const trigger = button('Status', bar() ?? document)
    click(trigger)
    await flushPromises()
    const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    click(
      [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find(
        (one) => one.textContent?.trim() === 'Gone',
      ),
    )
    await flushPromises()
    const asked = api.listThings.mock.calls.length
    // Done (the bar's ✕, named Done, and the toolbar's) and Esc wait for it.
    const dones = [...document.querySelectorAll<HTMLButtonElement>('button')].filter(
      (one) => (one.getAttribute('aria-label') ?? one.textContent?.trim()) === 'Done',
    )
    expect(dones).toHaveLength(2)
    for (const done of dones) {
      expect(done.disabled).toBe(true)
      click(done)
    }
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(bar()).not.toBeNull()

    answer(results({ amp: 'done', drone: 'done' }))
    await settle()
    expect(toasts()).toContain('Marked 2 things gone')
    expect(api.listThings.mock.calls.length).toBeGreaterThan(asked)
    expect(bar()).toBeNull()
    expect(button('Select')?.disabled).toBe(false)
  })

  it('a request refused whole says so in the dialog and changes nothing', async () => {
    api.bulkThings.mockRejectedValue(new Error('Workspace role does not permit this operation'))
    await open()
    await selecting('amp')
    click(button('Move', bar() ?? document))
    await settle()
    const top = [...(dialog()?.querySelectorAll<HTMLElement>('.ik-row__main') ?? [])].find((one) =>
      one.textContent?.includes('Top level'),
    )
    // Already at the top level: "here now", not offered; Garage is.
    expect(top?.hasAttribute('disabled')).toBe(true)
    const garage = [...(dialog()?.querySelectorAll<HTMLElement>('.ik-row__main') ?? [])].find(
      (one) => one.textContent?.includes('Garage'),
    )
    click(garage)
    await settle()
    expect(dialog()?.textContent).toContain('Workspace role does not permit this operation')
    expect(count()).toBe('1 selected')
  })

  it('Status sets the one picked on them all', async () => {
    api.bulkThings.mockResolvedValue(results({ amp: 'done', drone: 'done' }))
    await open()
    await selecting('amp', 'drone')
    const trigger = button('Status', bar() ?? document)
    click(trigger)
    await flushPromises()
    const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    const wanted = [...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])].find(
      (one) => one.textContent?.trim() === 'Wanted',
    )
    click(wanted)
    await settle()
    expect(api.bulkThings).toHaveBeenCalledWith({
      action: 'status',
      ids: [id('amp'), id('drone')],
      status: 'wanted',
    })
    expect(toasts()).toContain('Marked 2 things wanted')
  })

  it('Delete asks once, naming how many and which, then deletes them, what they hold moving up', async () => {
    api.bulkThings.mockResolvedValue(results({ amp: 'done', box: 'done', cable: 'done' }))
    await open()
    await selecting('amp', 'box', 'cable')
    click(button('Delete', bar() ?? document))
    await flushPromises()
    expect(dialog()?.querySelector('h2')?.textContent).toBe('Delete 3 things?')
    expect(dialog()?.textContent).toContain('“amp”, “box”, “cable” disappear from your things.')
    expect(dialog()?.textContent).toContain('What one of them holds moves up to where it is.')
    click(button('Cancel', dialog() ?? document))
    await settle()
    expect(api.bulkThings).not.toHaveBeenCalled()
    expect(count()).toBe('3 selected')

    click(button('Delete', bar() ?? document))
    await flushPromises()
    click(button('Delete', dialog() ?? document))
    await settle()
    expect(api.bulkThings).toHaveBeenCalledWith({
      action: 'delete',
      ids: [id('amp'), id('box'), id('cable')],
      children: 'move_to_parent',
    })
    expect(toasts()).toContain('Deleted 3 things')
    expect(bar()).toBeNull()
  })

  it('Delete names five and counts the rest', async () => {
    const many = ['a1', 'a2', 'a3', 'a4', 'a5', 'a6', 'a7']
    api.listThings.mockResolvedValue(page(many))
    await open()
    await selecting()
    click(button('Select all 7', bar() ?? document))
    await flushPromises()
    click(button('Delete', bar() ?? document))
    await flushPromises()
    expect(dialog()?.textContent).toContain(
      '“a1”, “a2”, “a3”, “a4”, “a5” and 2 more disappear from your things.',
    )
  })
})
