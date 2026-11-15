// A static list put in its own order by dragging, in Chromium with the kit's
// and the app's styles, at a desktop's width and a phone's: in Cards a card
// carries its ⋮ and its note inside its frame, and is dragged by itself (a
// mouse, the kit's reorder) to where a slot shows it will land; in Rows a
// row by its handle, a finger at once. The server is sent the new order;
// the drop does not open the Thing. A viewer drags nothing.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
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

async function open(view: 'rows' | 'cards') {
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
const middle = (el: Element) => {
  const box = el.getBoundingClientRect()
  return { x: box.left + box.width / 2, y: box.top + box.height / 2 }
}
const inside = (inner: DOMRect, outer: DOMRect) =>
  inner.left >= outer.left &&
  inner.right <= outer.right &&
  inner.top >= outer.top &&
  inner.bottom <= outer.bottom

/** A press at `from`, a move in steps to `to()` (read once the drag is on), as a mouse or a finger. Not let go. */
async function press(
  from: Element,
  at: { x: number; y: number },
  to: () => { x: number; y: number },
  pointerType: 'mouse' | 'touch',
) {
  const init = { pointerId: 9, pointerType, isPrimary: true, bubbles: true, button: 0 }
  from.dispatchEvent(new PointerEvent('pointerdown', { ...init, clientX: at.x, clientY: at.y }))
  await flushPromises()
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

  it('drags a row by its handle, a finger at once, below the third', async () => {
    await page.viewport(width, height)
    await open('rows')
    expect(getComputedStyle(handle('Lens')).touchAction).toBe('none')
    const letGo = await press(
      handle('Lens'),
      middle(handle('Lens')),
      () => {
        const row = handle('Tripod').getBoundingClientRect()
        return { x: middle(handle('Lens')).x, y: row.top + row.height / 2 + 6 }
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
