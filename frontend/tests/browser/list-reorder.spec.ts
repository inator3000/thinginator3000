// A static list put in its own order by dragging, in Chromium with the kit's
// and the app's styles, at a desktop's width and a phone's: in Cards a card
// carries its ⋮ and its note inside its frame, and is dragged by itself (a
// mouse, the kit's reorder) to where a slot shows it will land. In the Tree
// (a list's Things are its top level) on a desktop a row has its handle, ↑,
// ↓ and ⋮ at its end and is dragged by the handle, a finger at once; on a
// phone only its ⋮, so the name, meta and note have the row, the moves are in
// the ⋮ and a finger drags the row after a long press. The server is sent the new order; the drop does not open the
// Thing. A viewer drags nothing. In Table a row's ↑/↓ is told "position N
// of M", as in the other views.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { ConfirmHost, REORDER_LONG_PRESS_MS } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'
import { item, WISHLIST } from '../components/lists-support'

const api = vi.hoisted(() => ({
  getList: vi.fn(),
  listItems: vi.fn(),
  updateList: vi.fn(),
  reorderList: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ListView from '../../src/views/lists/ListView.vue'

let wrapper: ReturnType<typeof mount> | undefined
let router: Router
const ITEMS = [
  item('Lens', 0, 'the 50mm one'),
  item('Amp', 1),
  item('Tripod', 2, 'carbon'),
  item('Bag', 3),
]
const idOf = (name: string) => ITEMS.find((one) => one.thing.name === name)?.thing.id

function as(role: 'owner' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
}

async function open(view: 'rows' | 'cards' | 'table') {
  api.getList.mockResolvedValue({ ...WISHLIST, view, item_count: ITEMS.length })
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lists/:id', component: ListView },
      { path: '/:rest(.*)*', component: { render: () => h('p', 'elsewhere') } },
    ],
  })
  await router.push('/lists/l-wish')
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const tile = (name: string) => {
  const found = [...document.querySelectorAll<HTMLElement>('.l-tile')].find((one) =>
    one.querySelector('.t-tile__name')?.textContent?.includes(name),
  )
  if (!found) throw new Error(`no card for ${name}`)
  return found
}
const handle = (name: string) => {
  const found = document.querySelector<HTMLElement>(`[aria-label="Drag ${name} to move it"]`)
  if (!found) throw new Error(`no handle for ${name}`)
  return found
}
const row = (name: string) => {
  const found = [
    ...document.querySelectorAll<HTMLElement>('[role="treeitem"][aria-level="1"]'),
  ].find((one) => one.querySelector('.t-tree__label')?.textContent === name)
  if (!found) throw new Error(`no row for ${name}`)
  return found
}
/** The buttons beside a row (and its handle), by what they say, in order. */
const actionsOf = (name: string) => [
  ...row(name).querySelectorAll('.t-tree__actions :is(button, [role="img"])[aria-label]'),
]
const rowActions = (name: string) => actionsOf(name).map((one) => one.getAttribute('aria-label'))
const middle = (el: Element) => {
  const box = el.getBoundingClientRect()
  return { x: box.left + box.width / 2, y: box.top + box.height / 2 }
}
const inside = (inner: DOMRect, outer: DOMRect) =>
  inner.left >= outer.left &&
  inner.right <= outer.right &&
  inner.top >= outer.top &&
  inner.bottom <= outer.bottom

/**
 * A press at `from`, held still for `hold` ms, then a move in steps to `to()`
 * (read once the drag is on), as a mouse or a finger. Not let go.
 */
async function press(
  from: Element,
  at: { x: number; y: number },
  to: () => { x: number; y: number },
  pointerType: 'mouse' | 'touch',
  hold = 0,
) {
  const init = { pointerId: 9, pointerType, isPrimary: true, bubbles: true, button: 0 }
  from.dispatchEvent(new PointerEvent('pointerdown', { ...init, clientX: at.x, clientY: at.y }))
  await flushPromises()
  if (hold) await new Promise((done) => setTimeout(done, hold))
  // Past the dead zone first: the drag is on, the others start making room.
  window.dispatchEvent(
    new PointerEvent('pointermove', { ...init, clientX: at.x, clientY: at.y + 8 }),
  )
  const end = to()
  for (let step = 1; step <= 8; step += 1) {
    window.dispatchEvent(
      new PointerEvent('pointermove', {
        ...init,
        clientX: at.x + ((end.x - at.x) * step) / 8,
        clientY: at.y + ((end.y - at.y) * step) / 8,
      }),
    )
  }
  await flushPromises()
  return () =>
    window.dispatchEvent(new PointerEvent('pointerup', { ...init, clientX: end.x, clientY: end.y }))
}

/** The text of the lifted copy following the pointer, if one is. */
const lifted = () => document.querySelector('body > .ik-reorder-lifted')?.textContent ?? null

/** The slot the dragged item will land in (the list's ::after while one is held), on the screen. */
function slot(container: Element) {
  if (!container.classList.contains('ik-reorder-active')) return null
  const after = getComputedStyle(container, '::after')
  const origin = container.getBoundingClientRect()
  const left = origin.left + container.clientLeft + parseFloat(after.left)
  const top = origin.top + container.clientTop + parseFloat(after.top)
  return { left: Math.round(left), top: Math.round(top) }
}

beforeEach(() => {
  as('owner')
  api.listItems.mockResolvedValue({ items: ITEMS, total: ITEMS.length })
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

describe.each([
  ['desktop', 1280, 800],
  ['phone', 390, 844],
] as const)('a list in its own order (%s)', (_label, width, height) => {
  it('has each card’s ⋮ and note inside the card’s frame', async () => {
    await page.viewport(width, height)
    await open('cards')
    for (const one of ITEMS) {
      const card = tile(one.thing.name).querySelector('.t-tile')!.getBoundingClientRect()
      const menu = tile(one.thing.name).querySelector(
        `[aria-label="${one.thing.name}: list item actions"]`,
      )!
      expect(inside(menu.getBoundingClientRect(), card)).toBe(true)
      if (one.note) {
        const note = [...tile(one.thing.name).querySelectorAll('.t-tile *')].find(
          (el) => el.textContent === one.note,
        )
        expect(note && inside(note.getBoundingClientRect(), card)).toBe(true)
      }
    }
  })

  it('sets a card’s note under a thin line across its text, a card with no note without one; cards in a grid row stay one height', async () => {
    await page.viewport(width, height)
    await open('cards')
    for (const one of ITEMS) {
      const card = tile(one.thing.name).querySelector<HTMLElement>('.t-tile')!
      const body = card.querySelector<HTMLElement>('.t-tile__body')!
      const lined = [body, ...body.querySelectorAll<HTMLElement>('*')].filter(
        (el) => parseFloat(getComputedStyle(el).borderTopWidth) > 0,
      )
      if (!one.note) {
        expect(lined).toEqual([])
        continue
      }
      expect(lined).toHaveLength(1)
      const [note] = lined
      expect(note.textContent?.trim()).toBe(one.note)
      expect(note.querySelector('svg')).toBeNull()
      const style = getComputedStyle(note)
      expect(style.borderTopWidth).toBe('1px')
      expect(style.borderTopColor).toBe(getComputedStyle(card).borderTopColor)
      // Across the card's text: as wide as the name above it.
      const line = note.getBoundingClientRect()
      const text = body.querySelector('.t-tile__name')!.getBoundingClientRect()
      expect(Math.round(line.left)).toBe(Math.round(text.left))
      expect(Math.round(line.right)).toBe(Math.round(text.right))
      // 6–8px from the meta above it, and from the note's words below it.
      const above = line.top - note.previousElementSibling!.getBoundingClientRect().bottom
      expect(above).toBeGreaterThanOrEqual(6)
      expect(above).toBeLessThanOrEqual(8)
      expect(parseFloat(style.paddingTop)).toBeGreaterThanOrEqual(6)
      expect(parseFloat(style.paddingTop)).toBeLessThanOrEqual(8)
    }
    const heights: Record<number, number[]> = {}
    for (const card of document.querySelectorAll('.t-tile')) {
      const box = card.getBoundingClientRect()
      ;(heights[Math.round(box.top)] ??= []).push(Math.round(box.height))
    }
    for (const row of Object.values(heights)) expect(new Set(row).size).toBe(1)
  })

  it('sets a row’s note on its own line under the meta, with no line above it and no icon', async () => {
    await page.viewport(width, height)
    await open('rows')
    for (const one of ITEMS.filter((item) => item.note)) {
      const content = row(one.thing.name).querySelector<HTMLElement>('.t-tree__text')!
      const note = [...content.querySelectorAll<HTMLElement>('*')].find(
        (el) => el.textContent?.trim() === one.note && el.children.length === 0,
      )!
      expect(note.closest('[title]')?.getAttribute('title')).toBe(one.note)
      expect(content.querySelector('svg')).toBeNull()
      // Below the meta, not beside it, and nothing below the meta draws a line.
      const meta = content.querySelector('.t-tree__sub')!.getBoundingClientRect()
      expect(note.getBoundingClientRect().top).toBeGreaterThanOrEqual(meta.bottom - 1)
      const below = [...content.querySelectorAll('*')].filter(
        (el) => el.getBoundingClientRect().bottom > meta.bottom + 1,
      )
      expect(below.length).toBeGreaterThan(0)
      for (const el of below) expect(getComputedStyle(el).borderTopWidth).toBe('0px')
    }
  })

  it('has each card’s ⋮ round on its disc, so its hover and focus ring are not a square', async () => {
    await page.viewport(width, height)
    await open('cards')
    const disc = tile('Lens').querySelector('.l-tile__menu')!
    const button = disc.querySelector<HTMLElement>('[aria-label="Lens: list item actions"]')!
    const box = button.getBoundingClientRect()
    // The button covers the disc, and its corners are as round as half its side.
    expect(inside(disc.getBoundingClientRect(), box)).toBe(true)
    expect(parseFloat(getComputedStyle(button).borderTopLeftRadius)).toBeGreaterThanOrEqual(
      box.height / 2,
    )
  })

  it('drags a card to the third place, the slot showing it there first; the server gets the new order', async () => {
    await page.viewport(width, height)
    await open('cards')
    const grid = tile('Lens').parentElement!
    const third = tile('Tripod').getBoundingClientRect()
    const name = tile('Lens').querySelector('.t-tile__name')!
    const letGo = await press(name, middle(name), () => middle(tile('Tripod')), 'mouse')
    // A lifted copy of the card follows the pointer; the card keeps its place, unseen.
    expect(lifted()).toContain('Lens')
    expect(getComputedStyle(tile('Lens')).visibility).toBe('hidden')
    await expect
      .poll(() => slot(grid))
      .toEqual({ left: Math.round(third.left), top: Math.round(third.top) })
    expect(api.reorderList).not.toHaveBeenCalled()
    letGo()
    await expect.poll(() => api.reorderList.mock.calls.length).toBe(1)
    expect(api.reorderList).toHaveBeenCalledWith(
      'l-wish',
      ['Amp', 'Tripod', 'Lens', 'Bag'].map(idOf),
    )
    // A drop is not a click on the card's link.
    expect(router.currentRoute.value.path).toBe('/lists/l-wish')
  })

  it('lets a viewer drag nothing', async () => {
    as('viewer')
    await page.viewport(width, height)
    await open('cards')
    const name = tile('Lens').querySelector('.t-tile__name')!
    const letGo = await press(name, middle(name), () => middle(tile('Tripod')), 'mouse')
    expect(lifted()).toBeNull()
    letGo()
    await flushPromises()
    expect(api.reorderList).not.toHaveBeenCalled()
  })
})

describe('a list’s Tree on a phone (390)', () => {
  beforeEach(() => page.viewport(390, 844))

  it('gives the name, meta and note most of the row: only the ⋮ is beside them', async () => {
    await open('rows')
    for (const one of ITEMS) {
      const name = one.thing.name
      expect(rowActions(name)).toEqual([`${name}: list item actions`])
      const whole = row(name).getBoundingClientRect().width
      const text = row(name).querySelector('.t-tree__text')!.getBoundingClientRect().width
      expect(text / whole).toBeGreaterThanOrEqual(0.6)
    }
  })

  it('has the moves in the ⋮: up, down, to the top, to the bottom', async () => {
    await open('rows')
    const menu = row('Tripod').querySelector<HTMLElement>('[aria-haspopup="menu"]')!
    menu.click()
    await flushPromises()
    const list = document.getElementById(menu.getAttribute('aria-controls') ?? '')!
    const options = [...list.querySelectorAll<HTMLElement>('[role="menuitem"]')]
    expect(options.map((one) => one.textContent?.trim())).toEqual([
      'Edit note',
      'Move up',
      'Move down',
      'Move to top',
      'Move to bottom',
      'Remove from list',
    ])
    options.find((one) => one.textContent?.trim() === 'Move up')!.click()
    await expect.poll(() => api.reorderList.mock.calls.length).toBe(1)
    expect(api.reorderList).toHaveBeenCalledWith(
      'l-wish',
      ['Lens', 'Tripod', 'Amp', 'Bag'].map(idOf),
    )
  })

  it('drags a row with a finger after a long press on it, below the third', async () => {
    await open('rows')
    const name = row('Lens').querySelector('.t-tree__label')!
    const letGo = await press(
      name,
      middle(name),
      () => {
        const third = row('Tripod').getBoundingClientRect()
        return { x: middle(name).x, y: third.top + third.height / 2 + 6 }
      },
      'touch',
      REORDER_LONG_PRESS_MS + 50,
    )
    expect(lifted()).toContain('Lens')
    letGo()
    await expect.poll(() => api.reorderList.mock.calls.length).toBe(1)
    expect(api.reorderList).toHaveBeenCalledWith(
      'l-wish',
      ['Amp', 'Tripod', 'Lens', 'Bag'].map(idOf),
    )
    expect(router.currentRoute.value.path).toBe('/lists/l-wish')
  })
})

describe('a list’s Tree when the screen turns', () => {
  it('drags a row after a long press once a wide screen turns narrow', async () => {
    await page.viewport(1280, 800)
    await open('rows')
    await page.viewport(390, 844)
    await expect.poll(() => rowActions('Lens')).toEqual(['Lens: list item actions'])
    const name = row('Lens').querySelector('.t-tree__label')!
    const letGo = await press(
      name,
      middle(name),
      () => {
        const third = row('Tripod').getBoundingClientRect()
        return { x: middle(name).x, y: third.top + third.height / 2 + 6 }
      },
      'touch',
      REORDER_LONG_PRESS_MS + 50,
    )
    expect(lifted()).toContain('Lens')
    letGo()
    await expect.poll(() => api.reorderList.mock.calls.length).toBe(1)
    expect(api.reorderList).toHaveBeenCalledWith(
      'l-wish',
      ['Amp', 'Tripod', 'Lens', 'Bag'].map(idOf),
    )
  })

  it('drags a row by its handle once a narrow screen turns wide', async () => {
    await page.viewport(390, 844)
    await open('rows')
    await page.viewport(1280, 800)
    await expect.poll(() => rowActions('Lens')[0]).toBe('Drag Lens to move it')
    const letGo = await press(
      handle('Lens'),
      middle(handle('Lens')),
      () => {
        const third = handle('Tripod').getBoundingClientRect()
        return { x: middle(handle('Lens')).x, y: third.top + third.height / 2 + 6 }
      },
      'touch',
    )
    letGo()
    await expect.poll(() => api.reorderList.mock.calls.length).toBe(1)
    expect(api.reorderList).toHaveBeenCalledWith(
      'l-wish',
      ['Amp', 'Tripod', 'Lens', 'Bag'].map(idOf),
    )
  })
})

describe('a list’s Tree on a desktop (1280)', () => {
  beforeEach(() => page.viewport(1280, 800))

  it('has the handle, ↑, ↓ and ⋮ beside each row, shown under the pointer', async () => {
    await open('rows')
    expect(rowActions('Tripod')).toEqual([
      'Drag Tripod to move it',
      'Move Tripod up',
      'Move Tripod down',
      'Tripod: list item actions',
    ])
    const actions = row('Tripod').querySelector<HTMLElement>('.t-tree__actions')!
    await userEvent.hover(row('Tripod').querySelector('.t-tree__label')!)
    await expect.poll(() => getComputedStyle(actions).opacity).toBe('1')
    for (const one of actionsOf('Tripod'))
      expect(one.getBoundingClientRect().width).toBeGreaterThan(0)
  })

  it('drags a row by its handle, a finger at once, below the third', async () => {
    await open('rows')
    expect(getComputedStyle(handle('Lens')).touchAction).toBe('none')
    const letGo = await press(
      handle('Lens'),
      middle(handle('Lens')),
      () => {
        const third = handle('Tripod').getBoundingClientRect()
        return { x: middle(handle('Lens')).x, y: third.top + third.height / 2 + 6 }
      },
      'touch',
    )
    letGo()
    await expect.poll(() => api.reorderList.mock.calls.length).toBe(1)
    expect(api.reorderList).toHaveBeenCalledWith(
      'l-wish',
      ['Amp', 'Tripod', 'Lens', 'Bag'].map(idOf),
    )
  })
})

describe('a list’s Table on a desktop (1280)', () => {
  beforeEach(() => page.viewport(1280, 800))

  it('tells a move with ↓ as "position N of M" and sends the new order', async () => {
    await open('table')
    const down = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
      (one) => one.getAttribute('aria-label') === 'Move Amp down',
    )
    expect(down).toBeDefined()
    down!.click()
    await expect
      .poll(() => document.querySelector('.ik-reorder-status')?.textContent ?? '')
      .toBe('Amp moved to position 3 of 4')
    await expect.poll(() => api.reorderList.mock.calls.length).toBe(1)
    expect(api.reorderList).toHaveBeenCalledWith(
      'l-wish',
      ['Lens', 'Tripod', 'Amp', 'Bag'].map(idOf),
    )
  })
})
