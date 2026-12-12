// The Things page's Tree view in Chromium, with the kit's and the app's
// styles: a tree the keys walk as a tree (APG), picks in selection mode, the
// counts in one column whether or not a row has a menu, "+N not matching"
// where its siblings' names start, a place's menu, Open all in
// one request, and a page more that leaves the rows on screen where they were.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
  })),
  listThings: vi.fn(),
  listChildren: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  lists: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ThingTree from '../../src/components/ThingTree.vue'
import ThingsView from '../../src/views/things/ThingsView.vue'

const uuid = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
const ids = { home: uuid(1), office: uuid(2), rack: uuid(3), closet: uuid(4), garage: uuid(5) }
const ref = (key: keyof typeof ids, name: string) => ({ id: ids[key], name })
const home = ref('home', 'Home')
const office = ref('office', 'Office')
const rack = ref('rack', 'Rack')
const closet = ref('closet', 'Closet')
function thing(n: number, name: string, path: { id: string; name: string }[], inside = 0) {
  return {
    id: uuid(100 + n),
    parent_id: path.at(-1)?.id ?? null,
    name,
    asset_id: null,
    asset_label: null,
    status: 'owned',
    quantity: 1,
    manufacturer: 'Supermicro',
    model: 'X11SCE-F',
    serial_number: null,
    purchased_at: null,
    price: null,
    currency: null,
    warranty_until: null,
    tags: [],
    path,
    children_count: inside,
    inside_count: inside,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    created_at: '2026-10-01T10:00:00Z',
    updated_at: '2026-10-01T10:00:00Z',
    fields: {},
  }
}
function place(
  key: keyof typeof ids,
  name: string,
  path: { id: string; name: string }[],
  inside: number,
) {
  return {
    id: ids[key],
    parent_id: path.at(-1)?.id ?? null,
    path,
    name,
    children_count: inside,
    inside_count: inside,
    descendants_count: inside,
    contents_value: { parts: [], inside: [], total: [], own: [], with_self: [], unpriced: 0 },
    cover: null,
  }
}
// Home › Office › Rack holds hulk, nas and 3 more; Home › Closet holds pve-2;
// old-optiplex is in no place; Garage is empty.
const MATCHES = [
  thing(1, 'hulk', [home, office, rack], 3),
  thing(2, 'nas', [home, office, rack], 12),
  thing(3, 'pve-2', [home, closet]),
  thing(4, 'old-optiplex', []),
]
const PLACES = [
  place('home', 'Home', [], 2),
  place('office', 'Office', [home], 1),
  place('rack', 'Rack', [home, office], 5),
  place('closet', 'Closet', [home], 1),
  place('garage', 'Garage', [], 0),
]

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: MATCHES,
    next_cursor: null,
    has_more: false,
    total: MATCHES.length,
  })
  // Every level opens at first: what the matches hold comes, empty here.
  api.listChildren.mockReset()
  api.listChildren.mockImplementation(async ({ parent_id }: { parent_id: string[] }) => ({
    parents: parent_id.map((id) => ({
      parent_id: id,
      items: [],
      total: 0,
      next_cursor: null,
      has_more: false,
    })),
  }))
  api.placeTree.mockResolvedValue({ items: PLACES })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function open(path = '/things?q=class:server') {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

const items = () => [...document.querySelectorAll<HTMLElement>('[role="tree"] [role="treeitem"]')]
const item = (name: string) =>
  items().find((one) => one.querySelector('.t-tree__label')?.textContent?.trim() === name)
const focused = () =>
  (document.activeElement as HTMLElement | null)
    ?.querySelector('.t-tree__label')
    ?.textContent?.trim()
const box = (element: Element | null | undefined) => element!.getBoundingClientRect()

describe('the Tree view', () => {
  it('is the first view, its places folded where a chain holds one place each', async () => {
    await page.viewport(1280, 800)
    await open()
    expect(document.querySelector('[aria-label="Tree, cards or table"]')).not.toBeNull()
    expect(
      items().map((one) => [
        one.getAttribute('aria-level'),
        one.querySelector('.t-tree__name')?.getAttribute('title') ??
          one.querySelector('.t-tree__more')?.textContent?.trim(),
      ]),
    ).toEqual([
      ['1', 'Home'],
      ['2', 'Office › Rack'],
      ['3', 'hulk'],
      ['3', 'nas'],
      ['3', '+3 not matching'],
      ['2', 'Closet'],
      ['3', 'pve-2'],
      ['1', 'old-optiplex'],
    ])
  })

  it('walks with the keys of a tree, one row a tab stop', async () => {
    await page.viewport(1280, 800)
    await open()
    expect(items().filter((one) => one.tabIndex === 0)).toHaveLength(1)
    items()[0]!.focus()
    await userEvent.keyboard('{ArrowDown}')
    expect(focused()).toBe('Rack')
    await userEvent.keyboard('{ArrowDown}')
    expect(focused()).toBe('hulk')
    // Every level is open at first: Left closes the row, then from a closed
    // row goes up to its parent; Left again closes it.
    await userEvent.keyboard('{ArrowLeft}')
    expect(item('hulk')?.getAttribute('aria-expanded')).toBe('false')
    expect(focused()).toBe('hulk')
    await userEvent.keyboard('{ArrowLeft}')
    expect(focused()).toBe('Rack')
    expect(item('Rack')?.getAttribute('aria-expanded')).toBe('true')
    await userEvent.keyboard('{ArrowLeft}')
    expect(item('Rack')?.getAttribute('aria-expanded')).toBe('false')
    expect(item('hulk')).toBeUndefined()
    // Right opens it, then goes in.
    await userEvent.keyboard('{ArrowRight}')
    expect(item('Rack')?.getAttribute('aria-expanded')).toBe('true')
    await userEvent.keyboard('{ArrowRight}')
    expect(focused()).toBe('hulk')
    await userEvent.keyboard('{End}')
    expect(focused()).toBe('old-optiplex')
    await userEvent.keyboard('{Home}')
    expect(focused()).toBe('Home')
    expect(items().filter((one) => one.tabIndex === 0)).toHaveLength(1)
    // Enter on a match opens its page.
    item('pve-2')!.focus()
    await userEvent.keyboard('{Enter}')
    await settle()
    expect(router.currentRoute.value.path).toBe(`/things/${uuid(103)}`)
  })

  it('picks the matches while selecting; a place opens or closes instead', async () => {
    await page.viewport(1280, 800)
    await open()
    document.querySelector<HTMLButtonElement>('button[aria-label="Select"]')!.click()
    await settle()
    expect(document.querySelector('[role="tree"]')?.getAttribute('aria-multiselectable')).toBe(
      'true',
    )
    item('hulk')!.click()
    item('pve-2')!.click()
    await flushPromises()
    expect(item('hulk')?.getAttribute('aria-selected')).toBe('true')
    expect(item('nas')?.getAttribute('aria-selected')).toBe('false')
    expect(item('Closet')?.hasAttribute('aria-selected')).toBe(false)
    expect(document.querySelector('.ik-selection-bar__count strong')?.textContent?.trim()).toBe(
      '2 selected',
    )
    item('Closet')!.click()
    await flushPromises()
    expect(item('Closet')?.getAttribute('aria-expanded')).toBe('false')
    expect(router.currentRoute.value.path).toBe('/things')
  })

  for (const [width, height] of [
    [1280, 800],
    [390, 844],
  ]) {
    it(`at ${width}px the counts stand in one column, with a menu or without, and "more" where the names start`, async () => {
      await page.viewport(width, height)
      await open()
      const ends = ['Home', 'Rack', 'hulk', 'nas', 'Closet'].map((name) =>
        Math.round(box(item(name)?.querySelector('.t-tree__count')).right),
      )
      // A row that holds Things has the menu (Add inside); one holding none has not.
      expect(item('Rack')?.querySelector('.t-tree__menu button')).not.toBeNull()
      expect(item('hulk')?.querySelector('.t-tree__menu button')).not.toBeNull()
      expect(item('pve-2')?.querySelector('.t-tree__menu')).toBeNull()
      expect(new Set(ends).size, JSON.stringify(ends)).toBe(1)
      // The menu fits the room every row keeps for it.
      const menu = box(item('Rack')?.querySelector('.t-tree__menu button'))
      const end = box(item('Rack')?.querySelector('.t-tree__end'))
      expect(menu.left).toBeGreaterThanOrEqual(end.left - 0.5)
      expect(menu.right).toBeLessThanOrEqual(end.right + 0.5)
      const more = items().find((one) => one.classList.contains('t-tree__row--more'))
      expect(Math.round(box(more?.querySelector('.t-tree__more')).left)).toBe(
        Math.round(box(item('nas')?.querySelector('.t-tree__name')).left),
      )
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
    })
  }

  it("a row's menu adds inside it, and shows a folded chain a level each", async () => {
    await page.viewport(1280, 800)
    await open()
    item('Rack')!.querySelector<HTMLButtonElement>('.t-tree__menu button')!.click()
    await settle()
    const option = (label: string) =>
      [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
        (one) => one.textContent?.trim() === label,
      )
    expect(option('Add inside Rack')).toBeTruthy()
    expect(option('Open Office')).toBeTruthy()
    option('Show each level')!.click()
    await settle()
    expect(item('Office')?.getAttribute('aria-level')).toBe('2')
    expect(item('Rack')?.getAttribute('aria-level')).toBe('3')

    item('Rack')!.querySelector<HTMLButtonElement>('.t-tree__menu button')!.click()
    await settle()
    option('Add inside Rack')!.click()
    await settle()
    expect(document.querySelector('dialog[open]')?.textContent).toContain('Add inside Rack')
    // One way to add on the page: Add thing; there is no Add place.
    const named = (one: Element) => one.getAttribute('aria-label') ?? one.textContent?.trim()
    expect([...document.querySelectorAll('button')].map(named)).not.toContain('Add place')
  })

  it("the head's Open all is a ghost trigger like the list switcher: no frame at rest", async () => {
    await page.viewport(1280, 800)
    api.listChildren.mockImplementation(async ({ parent_id }: { parent_id: string[] }) => ({
      parents: parent_id.map((id, n) => ({
        parent_id: id,
        items: [thing(50 + n, `part ${n}`, [home, office, rack])],
        total: 1,
        next_cursor: null,
        has_more: false,
      })),
    }))
    await open()
    const head = document.querySelector<HTMLElement>('.t-results__head')!
    const transparent = (colour: string) => /^rgba\(.*,\s*0\)$|^transparent$/.test(colour)
    for (const selector of ['.t-open-all', '.ik-action-menu__trigger']) {
      const button = head.querySelector<HTMLElement>(selector)!
      expect(button, selector).not.toBeNull()
      expect(
        button.classList.contains('ik-button--ghost'),
        `${selector}: ${button.className}`,
      ).toBe(true)
      const style = getComputedStyle(button)
      expect(transparent(style.borderTopColor), `${selector}: frame ${style.borderTopColor}`).toBe(
        true,
      )
      expect(transparent(style.backgroundColor), `${selector}: fill ${style.backgroundColor}`).toBe(
        true,
      )
    }
  })

  for (const [width, height] of [
    [1280, 800],
    [390, 844],
  ]) {
    it(`at ${width}px the tree opens showing what every match holds, in one request; Close all closes all, Open all opens them again`, async () => {
      await page.viewport(width, height)
      api.listChildren.mockImplementation(async ({ parent_id }: { parent_id: string[] }) => ({
        parents: parent_id.map((id, n) => ({
          parent_id: id,
          items: [thing(50 + n, `part ${n}`, [home, office, rack])],
          total: 1,
          next_cursor: null,
          has_more: false,
        })),
      }))
      await open()
      const button = document.querySelector<HTMLButtonElement>('.t-open-all')!
      // hulk and nas hold Things; pve-2 and old-optiplex hold none.
      expect(api.listChildren).toHaveBeenCalledTimes(1)
      expect(api.listChildren.mock.calls[0]?.[0].parent_id).toEqual([uuid(101), uuid(102)])
      expect(api.listThings).toHaveBeenCalledTimes(1)
      expect(item('hulk')?.getAttribute('aria-expanded')).toBe('true')
      expect(item('part 0')?.getAttribute('aria-level')).toBe('4')
      expect(button.getAttribute('aria-label') ?? button.textContent?.trim()).toBe('Close all')
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
      // Close all closes every level, the places on the way too.
      button.click()
      await settle()
      expect(item('Home')?.getAttribute('aria-expanded')).toBe('false')
      expect(item('hulk')).toBeUndefined()
      expect(button.getAttribute('aria-label') ?? button.textContent?.trim()).toBe('Open all')
      // Open all again: what came shows with no request.
      button.click()
      await settle()
      expect(item('part 0')?.getAttribute('aria-level')).toBe('4')
      expect(api.listChildren).toHaveBeenCalledTimes(1)
    })
  }
})

describe('the Tree, a page more', () => {
  it('keeps the fold it drew when the page loads more, and draws a wider search anew', async () => {
    await page.viewport(1280, 800)
    let second: (value: unknown) => void = () => {}
    const lamp = thing(9, 'zz-lamp', [home, office])
    api.listThings.mockImplementation(async (query: { cursor?: string; q?: string }) => {
      if (query.cursor) return new Promise((resolve) => (second = resolve))
      const wide = query.q?.includes('lamp')
      return {
        items: wide ? [...MATCHES, lamp] : MATCHES,
        next_cursor: wide ? null : 'c2',
        has_more: !wide,
        total: MATCHES.length + 1,
      }
    })
    await open()
    const shape = () =>
      items().map(
        (one) =>
          `${one.getAttribute('aria-level')} ${one.querySelector('.t-tree__name')?.getAttribute('title') ?? one.textContent?.trim()}`,
      )
    const more = () => document.querySelector('.t-tree__more')?.textContent?.trim()
    const before = shape()
    expect(before.slice(0, 2)).toEqual(['1 Home', '2 Office › Rack'])
    // A page more is to come: the rest of Rack may hold matches still.
    expect(more()).toBe('+3 more inside')
    second({ items: [lamp], next_cursor: null, has_more: false, total: MATCHES.length + 1 })
    await settle()
    // Every match is in now: what Rack holds beyond them is what the search leaves out.
    expect(more()).toBe('+3 not matching')
    // Page 2 brings a lamp into Office: the fold stays, the lamp beside it.
    const after = shape()
    // The rows drawn stay, the "+3" row's words aside.
    const drawn = (rows: string[]) => rows.filter((row) => !row.includes('+3'))
    expect(drawn(after).filter((row) => before.includes(row))).toEqual(drawn(before))
    expect(after).toContain('2 Office › zz-lamp')
    // A new search whose first page holds the same and more is drawn anew.
    await router.push('/things?q=class:server%20OR%20lamp')
    await settle()
    expect(shape().slice(0, 3)).toEqual(['1 Home', '2 Office', '3 Rack'])
  })

  it('keeps "more inside" on the rows drawn while a new search is asked for, until its answer says every match is in', async () => {
    await page.viewport(1280, 800)
    let answer: (value: unknown) => void = () => {}
    api.listThings.mockImplementation(async (query: { cursor?: string; q?: string }) => {
      // The page more of the first search never comes.
      if (query.cursor) return new Promise(() => {})
      if (query.q?.includes('lamp')) return new Promise((resolve) => (answer = resolve))
      return { items: MATCHES, next_cursor: 'c2', has_more: true, total: MATCHES.length + 1 }
    })
    await open()
    const more = () => document.querySelector('.t-tree__more')?.textContent?.trim()
    expect(more()).toBe('+3 more inside')
    // A new search: the rows of the last one stay up while it is asked for.
    await router.push('/things?q=class:server%20OR%20lamp')
    await settle()
    expect(more()).toBe('+3 more inside')
    answer({ items: MATCHES, next_cursor: null, has_more: false, total: MATCHES.length })
    await settle()
    expect(more()).toBe('+3 not matching')
  })

  it('keeps "more inside" on the rows drawn when a new search fails', async () => {
    await page.viewport(1280, 800)
    api.listThings.mockImplementation(async (query: { cursor?: string; q?: string }) => {
      if (query.cursor) return new Promise(() => {})
      if (query.q?.includes('lamp')) throw new TypeError('Failed to fetch')
      return { items: MATCHES, next_cursor: 'c2', has_more: true, total: MATCHES.length + 1 }
    })
    await open()
    const more = () => document.querySelector('.t-tree__more')?.textContent?.trim()
    expect(more()).toBe('+3 more inside')
    await router.push('/things?q=class:server%20OR%20lamp')
    await settle()
    // The last search's rows stay under the error, and it still had a page more.
    expect(document.querySelector('[role="tree"]')).not.toBeNull()
    expect(more()).toBe('+3 more inside')
  })

  it('leaves the rows on screen where they were when it adds above them', async () => {
    await page.viewport(1280, 800)
    const shelf = { id: uuid(9), name: 'Shelf' }
    const first = [
      thing(1, 'hulk', [home, office, rack], 0),
      ...Array.from({ length: 60 }, (_, n) => thing(200 + n, `box ${n + 10}`, [shelf])),
    ]
    const memory = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
    })
    wrapper = mount(ThingTree, {
      attachTo: document.body,
      props: {
        slotNames: new Map(),
        slotOrder: new Map(),
        places: [],
        matches: first,
        // The page's pager marks the lists a page more made.
        appended: (list: readonly unknown[]) => list.length > first.length,
      },
      global: { plugins: [memory] },
    })
    await settle()
    const watched = () => item('box 40')!
    watched().scrollIntoView({ block: 'center' })
    await settle()
    const top = box(watched()).top
    expect(window.scrollY).toBeGreaterThan(0)
    // Three more in the Rack, far above the screen, and one more box at the end.
    await wrapper.setProps({
      matches: [
        ...first,
        thing(2, 'nas', [home, office, rack]),
        thing(3, 'pve-1', [home, office, rack]),
        thing(4, 'pve-2', [home, office, rack]),
        thing(300, 'box 99', [shelf]),
      ],
    })
    await settle()
    expect(item('nas')).toBeTruthy()
    expect(Math.round(box(watched()).top)).toBe(Math.round(top))
  })
})
