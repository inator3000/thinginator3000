// A list's public page in rows (a new list's view, and what a table is sent
// as). On a list that takes reservations the page says "Open a thing to
// reserve it": each row opens its Thing in the dialog Reserve is in, by a
// click or a tap, and from the keyboard (Tab to it, Enter or Space), and the
// dialog gives the focus back to the row. On a list that takes none a row
// only shows, with its shop link. Run in Chromium: the native <dialog> gives
// the focus back, happy-dom does not.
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
  status: 'wanted',
  note: null,
  price: null,
  photo_url: null,
  photo_large_url: null,
  link: null,
  ref: `ref-${name}`,
  reservable: true,
  wanted: 1,
  reserved: 0,
  mine: null,
  ...extra,
})
const list = (reservations: string | null) => ({
  name: 'Birthday',
  description: null,
  kind: 'static',
  view: 'rows',
  truncated: false,
  reservations,
  visitor_scope: reservations ? 'scope-of-the-birthday' : null,
  things: [
    thing('Tripod', {
      price: { amount: '89', currency: 'EUR' },
      link: 'https://www.shop.example/tripod',
    }),
    thing('Lens 35mm', { note: 'the f/1.8 one' }),
  ],
})

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

async function open(width: number, reservations: string | null = 'shown') {
  await screen.viewport(width, 900)
  api.publicList.mockResolvedValue(list(reservations))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/l/:token', component: PublicListView }],
  })
  await router.push(`/l/${'A'.repeat(43)}`)
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const rows = () => [...document.querySelectorAll<HTMLElement>('.ik-row')]
const row = (name: string) => {
  const found = rows().find((one) => one.textContent?.includes(name))
  if (!found) throw new Error(`no row ${name}`)
  return found
}
const dialog = () => document.querySelector<HTMLDialogElement>('dialog[open]')
const reserveButton = () =>
  [...(dialog()?.querySelectorAll('button') ?? [])].find(
    (one) => one.textContent?.trim() === 'Reserve',
  )
const settle = () => new Promise((resolve) => setTimeout(resolve, 400))

describe.each([[1280], [390]])('a row of a list that takes reservations at %ipx', (width) => {
  it('opens its Thing, with Reserve, on a click', async () => {
    await open(width)
    expect(document.body.textContent).toContain('Open a thing to reserve it.')
    await userEvent.click(row('Lens 35mm'))
    await settle()
    expect(dialog()?.querySelector('h2')?.textContent).toBe('Lens 35mm')
    expect(reserveButton()).toBeDefined()
  })

  it.each([['Enter'], ['Space']])(
    'is reached by Tab and the arrows and opens its Thing on %s',
    async (key) => {
      await open(width)
      const restore = [...document.querySelectorAll('button')].find(
        (one) => one.textContent?.trim() === 'Enter code',
      )
      restore?.focus()
      await userEvent.keyboard('{Tab}')
      expect(row('Tripod').contains(document.activeElement)).toBe(true)
      // The list is one Tab stop; the arrows move between its rows.
      await userEvent.keyboard('{ArrowDown}')
      expect(row('Lens 35mm').contains(document.activeElement)).toBe(true)
      await userEvent.keyboard(key === 'Enter' ? '{Enter}' : ' ')
      await settle()
      expect(dialog()?.querySelector('h2')?.textContent).toBe('Lens 35mm')
      expect(reserveButton()).toBeDefined()
    },
  )

  it('gives the focus back to the row when its dialog closes', async () => {
    await open(width)
    const button = row('Tripod').querySelector<HTMLElement>('button')
    expect(button?.querySelector('a')).toBeNull()
    button?.focus()
    await userEvent.keyboard('{Enter}')
    await settle()
    expect(dialog()?.querySelector('h2')?.textContent).toBe('Tripod')
    // The shop is the dialog's Buy, not a link inside the row's button.
    expect(dialog()?.querySelector('a[href="https://www.shop.example/tripod"]')).not.toBeNull()
    await userEvent.keyboard('{Escape}')
    await settle()
    expect(dialog()).toBeNull()
    expect(document.activeElement).toBe(button)
  })
})

describe.each([[1280], [390]])('a row of a list that takes no reservations at %ipx', (width) => {
  it('only shows, with its shop link', async () => {
    await open(width, null)
    expect(document.body.textContent).not.toContain('Open a thing to reserve it.')
    expect(rows().some((one) => one.querySelector('button'))).toBe(false)
    await userEvent.click(row('Lens 35mm'))
    await settle()
    expect(dialog()).toBeNull()
    const link = row('Tripod').querySelector<HTMLAnchorElement>('a[href]')
    expect(link?.textContent).toContain('Where to buy')
  })
})
