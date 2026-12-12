// A list's public page in cards: each tile is a button that opens its Thing
// in a dialog, from the keyboard as from the pointer, and the dialog closes
// on Escape, its × and a click beside it with the focus back on that tile.
// The tiles of a row are one height, a long name or a note or not, and they
// stand together in one card, as on the list page. Run in
// Chromium: the native <dialog> gives the focus back, happy-dom does not.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page as screen, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({ publicList: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import PublicListView from '../../src/views/lists/PublicListView.vue'

const thing = (name: string, extra: Record<string, unknown> = {}) => ({
  name,
  status: 'owned',
  note: null,
  price: null,
  photo_url: null,
  link: null,
  ...extra,
})
const LIST = {
  name: 'Birthday',
  kind: 'static',
  view: 'cards',
  truncated: false,
  things: [
    thing('Makita DHP484 cordless combi drill, 18 V, with two batteries and a case', {
      status: 'wanted',
      note: 'blue one',
      price: { amount: '129.90', currency: 'EUR' },
      link: 'https://www.shop.example/makita',
    }),
    thing('Desk lamp'),
    thing('Kettle', { price: { amount: '30', currency: 'EUR' } }),
    thing('Book'),
  ],
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(width: number) {
  await screen.viewport(width, 900)
  api.publicList.mockResolvedValue(LIST)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/l/:token', component: PublicListView }],
  })
  await router.push('/l/token')
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const tiles = () => [...document.querySelectorAll<HTMLButtonElement>('button.t-tile')]
const dialog = () => document.querySelector<HTMLDialogElement>('dialog[open]')
const settle = () => new Promise((resolve) => setTimeout(resolve, 400))

describe('a tile', () => {
  it.each([['Enter'], ['Space']])('opens its Thing on %s', async (key) => {
    await open(1280)
    tiles()[2]?.focus()
    await userEvent.keyboard(key === 'Enter' ? '{Enter}' : ' ')
    await settle()
    expect(dialog()?.textContent).toContain('Kettle')
  })

  it.each([
    ['Escape', () => userEvent.keyboard('{Escape}')],
    [
      'the ×',
      () => dialog()?.querySelector<HTMLButtonElement>('button[aria-label="Close"]')?.click(),
    ],
    [
      'a click beside it',
      () => {
        const at = dialog()
        if (at) return userEvent.click(at, { position: { x: 4, y: 4 } })
      },
    ],
  ])('closes on %s, the focus back on the tile', async (_how, close) => {
    await open(1280)
    tiles()[1]?.focus()
    await userEvent.keyboard('{Enter}')
    await settle()
    expect(dialog()?.textContent).toContain('Desk lamp')
    await close()
    await settle()
    expect(dialog()).toBeNull()
    expect(document.activeElement).toBe(tiles()[1])
  })
})

describe('the dialog', () => {
  it('puts Buy at <site> in the details column, under the name and the price', async () => {
    await open(1280)
    tiles()[0]?.focus()
    await userEvent.keyboard('{Enter}')
    await settle()
    const box = (element: Element | null | undefined) => {
      if (!element) throw new Error('missing')
      return element.getBoundingClientRect()
    }
    const at = dialog()
    const buy = box(at?.querySelector('a[href]'))
    const name = box(at?.querySelector('h2'))
    const price = box(
      [...(at?.querySelectorAll('span') ?? [])].find((one) =>
        /^€129[.,]90$/.test(one.textContent?.trim() ?? ''),
      ),
    )
    expect(Math.round(buy.left)).toBe(Math.round(name.left))
    expect(buy.left).toBeGreaterThan(box(at).left + box(at).width / 3)
    expect(buy.top).toBeGreaterThanOrEqual(price.bottom)
    expect(buy.bottom).toBeLessThanOrEqual(box(at).bottom)
  })
})

describe('the tiles', () => {
  // As on the list page: the tiles stand in one card, inset from its border,
  // not loose on the page's background.
  it.each([[1280], [390]])('stand together in one card at %ipx', async (width) => {
    await open(width)
    const framed = (element: Element) => {
      for (let at = element.parentElement; at && at !== document.body; at = at.parentElement)
        if (parseFloat(getComputedStyle(at).borderTopWidth) > 0) return at
      return null
    }
    const cards = new Set(tiles().map(framed))
    expect(cards.size).toBe(1)
    const [card] = cards
    if (!card) throw new Error('the tiles stand in no card')
    const outer = card.getBoundingClientRect()
    expect(outer.right).toBeLessThanOrEqual(width)
    for (const tile of tiles()) {
      const box = tile.getBoundingClientRect()
      expect(box.left - outer.left).toBeGreaterThanOrEqual(12)
      expect(outer.right - box.right).toBeGreaterThanOrEqual(12)
      expect(box.top - outer.top).toBeGreaterThanOrEqual(12)
      expect(outer.bottom - box.bottom).toBeGreaterThanOrEqual(12)
    }
  })

  it.each([[1280], [390]])('of a row are one height at %ipx', async (width) => {
    await open(width)
    const boxes = tiles().map((one) => one.getBoundingClientRect())
    const rows = new Map<number, number[]>()
    for (const box of boxes)
      rows.set(Math.round(box.top), [
        ...(rows.get(Math.round(box.top)) ?? []),
        Math.round(box.height),
      ])
    expect([...rows.values()].some((heights) => heights.length > 1)).toBe(true)
    for (const heights of rows.values()) expect(new Set(heights).size).toBe(1)
  })
})
