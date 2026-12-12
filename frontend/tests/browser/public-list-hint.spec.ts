// The reserve hint on a list's public page is the top row of the card the
// things are in: "Open a thing to reserve it" on the left and "Enter code"
// on the right, a quiet button with the kit's thin frame (UI kit 2.17.0), or
// "My code" once this browser holds reservations there. On a phone it stays
// one row, as high in both states, and nothing on the page is wider than the
// screen. Run in Chromium, which lays the row out for real.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page as screen } from 'vitest/browser'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({ publicList: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import PublicListView from '../../src/views/lists/PublicListView.vue'

const TOKEN = 'A'.repeat(43)
const SCOPE = 'scope-of-the-birthday'
const thing = (name: string, mine: number | null) => ({
  name,
  status: 'wanted',
  note: null,
  price: { amount: '129.90', currency: 'EUR' },
  photo_url: null,
  photo_large_url: null,
  link: null,
  ref: `ref-${name}`,
  reservable: true,
  wanted: 1,
  reserved: mine ? 1 : 0,
  mine,
})
const list = (view: string, reserved: boolean) => ({
  name: 'Wishlist',
  description: null,
  kind: 'static',
  view,
  truncated: false,
  reservations: 'shown',
  visitor_scope: SCOPE,
  things: [
    thing('Makita DHP484 cordless combi drill, 18 V, with two batteries', reserved ? 1 : null),
    thing('Desk lamp', reserved ? 1 : null),
    thing('Kettle', null),
  ],
})

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

async function open(width: number, view: string, reserved: boolean) {
  await screen.viewport(width, 900)
  if (reserved) {
    localStorage.setItem('thinginator.visitor-scopes', JSON.stringify({ [TOKEN]: SCOPE }))
    localStorage.setItem('thinginator.visitor-keys', JSON.stringify({ [SCOPE]: 'ABCDEFGHJK' }))
  }
  api.publicList.mockResolvedValue(list(view, reserved))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/l/:token', component: PublicListView }],
  })
  await router.push(`/l/${TOKEN}`)
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
  await document.fonts.ready
}

const byText = (text: string) =>
  [...document.querySelectorAll<HTMLElement>('button, span')].find(
    (one) => one.textContent?.trim() === text,
  )
const box = (element: Element | undefined) => element!.getBoundingClientRect()

describe('the reserve hint', () => {
  it.each([
    [360, 'cards'],
    [390, 'cards'],
    [360, 'rows'],
    [390, 'rows'],
  ])('is one row as high either way, inside the screen, at %ipx in %s', async (width, view) => {
    const heights: number[] = []
    for (const [reserved, text, label] of [
      [false, 'Open a thing to reserve it.', 'Enter code'],
      [true, 'You reserved 2 things here.', 'My code'],
    ] as const) {
      await open(width, view, reserved)
      const hint = byText(text)
      const button = byText(label)
      expect(hint, text).toBeTruthy()
      expect(button, label).toBeTruthy()
      const row = hint!.parentElement!
      // The text and the button share one line, the button at the right.
      expect(box(hint).height, 'the hint is one line').toBeLessThanOrEqual(box(button).height)
      expect(box(button).top).toBeLessThan(box(hint).bottom)
      expect(box(hint).top).toBeLessThan(box(button).bottom)
      expect(box(button).left).toBeGreaterThan(box(hint).right)
      expect(box(button).right).toBeLessThanOrEqual(width)
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
      heights.push(Math.round(box(row).height))
      wrapper?.unmount()
      wrapper = undefined
      localStorage.clear()
    }
    expect(heights[1]).toBe(heights[0])
  })

  it.each([[390], [1280]])(
    'has its text and its button label on the card inset, like the tiles, at %ipx',
    async (width) => {
      await open(width, 'cards', false)
      const button = byText('Enter code')!
      const style = getComputedStyle(button)
      const label =
        box(button).right - parseFloat(style.paddingRight) - parseFloat(style.borderRightWidth)
      const tiles = box(document.querySelector('.p-faces')!)
      expect(Math.abs(label - tiles.right)).toBeLessThanOrEqual(0.5)
      expect(
        Math.abs(box(byText('Open a thing to reserve it.')).left - tiles.left),
      ).toBeLessThanOrEqual(0.5)
    },
  )

  it("has a button with the quiet frame at rest and no fill, as the reserve box's code button", async () => {
    await open(390, 'cards', false)
    const style = getComputedStyle(byText('Enter code')!)
    const invisible = (colour: string) =>
      colour === 'transparent' || /rgba\(.*,\s*0\)$/.test(colour)
    expect(
      style.borderTopWidth === '1px' && !invisible(style.borderTopColor),
      `border ${style.borderTopWidth} ${style.borderTopColor}`,
    ).toBe(true)
    expect(invisible(style.backgroundColor), `background ${style.backgroundColor}`).toBe(true)
  })
})
