// A list's public link. Owners and editors turn it on from a list's menu,
// copy it, replace it (the old one stops working) and turn it off; the Lists
// page marks a shared list for every member, a viewer included, who gets
// no way to read the link. The link's page shows the list without the app's
// frame, and a link that opens nothing says so.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { pick, SEARCH, settle, WISHLIST } from './lists-support'

const api = vi.hoisted(() => ({
  lists: vi.fn(),
  listShare: vi.fn(),
  shareList: vi.fn(),
  regenerateListShare: vi.fn(),
  unshareList: vi.fn(),
  publicList: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { ApiError } from '@inator3000/ui-kit/api'
import { workspaceStore } from '../../src/api/client'
import { DEMO_LINKS_OFF, demo } from '../../src/lib/demo'
import ListsView from '../../src/views/lists/ListsView.vue'
import PublicListView from '../../src/views/lists/PublicListView.vue'

const TOKEN = 'A'.repeat(43)
const share = (token: string) => ({
  path: `/l/${token}`,
  created_at: '2026-11-16T18:00:00Z',
  last_viewed_at: null,
})

let wrapper: ReturnType<typeof mount> | undefined

function as(role: 'owner' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
}

async function open(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lists', component: ListsView },
      { path: '/l/:token', component: PublicListView },
      { path: '/:rest(.*)*', component: { render: () => h('p', 'elsewhere') } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const row = (name: string) =>
  [...document.querySelectorAll<HTMLElement>('.ik-row')].find(
    (one) => one.querySelector('.t-strong')?.textContent?.trim() === name,
  )
/** A button of the topmost open dialog (a confirmation over the share dialog). */
const topButton = (label: string) => {
  const dialogs = document.querySelectorAll('dialog[open]')
  return [...(dialogs[dialogs.length - 1]?.querySelectorAll('button') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )
}
const linkField = () =>
  document.querySelector<HTMLInputElement>('dialog[open] input[aria-label="Public link"]')
const missing = (code: string) =>
  new ApiError(new Response(null, { status: 404 }), 'Not found', { detail: { code } }, 'GET')

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  demo.value = null
  document.body.innerHTML = ''
  for (const meta of document.head.querySelectorAll('meta')) meta.remove()
})

describe('the share dialog', () => {
  beforeEach(() => {
    as('owner')
    api.lists.mockResolvedValue({ items: [SEARCH, WISHLIST] })
  })

  it('makes a link, copies it with the app origin, and marks the list shared', async () => {
    api.listShare.mockRejectedValue(missing('list.not_shared'))
    api.shareList.mockResolvedValue(share(TOKEN))
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true })
    await open('/lists')
    expect(row('Wishlist')?.textContent).not.toContain('Shared')

    await pick('Wishlist: list actions', 'Share link')
    expect(linkField()).toBeNull()
    expect(document.querySelector('dialog[open]')?.textContent).toContain(
      'prices and where-to-buy links',
    )
    topButton('Create link')?.click()
    await settle()

    expect(api.shareList).toHaveBeenCalledWith('l-wish')
    expect(linkField()?.value).toBe(`${window.location.origin}/l/${TOKEN}`)
    topButton('Copy link')?.click()
    await flushPromises()
    expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/l/${TOKEN}`)
    expect(row('Wishlist')?.textContent).toContain('Shared')
  })

  it('says in a demo that links are off, and only copies the one there is', async () => {
    demo.value = { enabled: true, reset_minutes: 60 }
    api.listShare.mockRejectedValue(missing('list.not_shared'))
    await open('/lists')
    await pick('Big servers: list actions', 'Share link')
    expect(document.querySelector('dialog[open]')?.textContent).toContain(DEMO_LINKS_OFF)
    expect(topButton('Create link')?.disabled).toBe(true)
    topButton('Cancel')?.click()
    await settle()

    api.listShare.mockResolvedValue(share(TOKEN))
    await pick('Wishlist: list actions', 'Share link')
    expect(topButton('New link')?.disabled).toBe(true)
    expect(topButton('Turn off')?.disabled).toBe(true)
    expect(topButton('Copy link')?.disabled).toBe(false)
  })

  it('warns that a saved search link shows what the search finds now', async () => {
    api.listShare.mockResolvedValue(share(TOKEN))
    await open('/lists')
    await pick('Big servers: list actions', 'Share link')
    expect(document.querySelector('dialog[open]')?.textContent).toContain(
      'sees what this search finds now',
    )
  })

  it('replaces the link and turns it off only once each is confirmed', async () => {
    api.lists.mockResolvedValue({ items: [{ ...WISHLIST, shared: true }] })
    api.listShare.mockResolvedValue(share(TOKEN))
    api.regenerateListShare.mockResolvedValue(share('B'.repeat(43)))
    api.unshareList.mockResolvedValue(undefined)
    await open('/lists')
    await pick('Wishlist: list actions', 'Share link')
    expect(linkField()?.value).toContain(TOKEN)

    topButton('New link')?.click()
    await settle()
    topButton('Cancel')?.click()
    await settle()
    expect(api.regenerateListShare).not.toHaveBeenCalled()

    topButton('New link')?.click()
    await settle()
    expect(document.body.textContent).toContain('The old link stops working at once')
    topButton('New link')?.click()
    await settle()
    expect(api.regenerateListShare).toHaveBeenCalledWith('l-wish')
    expect(linkField()?.value).toContain('B'.repeat(43))

    topButton('Turn off')?.click()
    await settle()
    topButton('Turn off')?.click()
    await settle()
    expect(api.unshareList).toHaveBeenCalledWith('l-wish')
    expect(linkField()).toBeNull()
    expect(row('Wishlist')?.textContent).not.toContain('Shared')
  })
})

describe('a viewer', () => {
  it('sees which lists are shared and has no way to their links', async () => {
    as('viewer')
    api.lists.mockResolvedValue({ items: [{ ...WISHLIST, shared: true }, SEARCH] })
    await open('/lists')
    expect(row('Wishlist')?.textContent).toContain('Shared')
    expect(row('Big servers')?.textContent).not.toContain('Shared')
    expect(document.querySelector('[aria-label="Wishlist: list actions"]')).toBeNull()
    expect(api.listShare).not.toHaveBeenCalled()
  })
})

describe('the link page', () => {
  const page = {
    name: 'Birthday',
    kind: 'static',
    view: 'rows',
    truncated: false,
    things: [
      {
        name: 'Makita DHP484',
        status: 'wanted',
        note: 'blue one',
        price: { amount: '129.90', currency: 'EUR' },
        photo_url: `/api/public/lists/${TOKEN}/photos/p1`,
        photo_large_url: `/api/public/lists/${TOKEN}/photos/p1/large`,
        link: 'https://www.shop.example/makita?ref=1',
      },
      {
        name: 'Desk lamp',
        status: 'owned',
        note: null,
        price: null,
        photo_url: null,
        photo_large_url: null,
        // Never sent by the server; the page still makes no link of it.
        link: 'javascript:alert(1)',
      },
    ],
  }

  it('shows the list, its photos, prices and where to buy, and nothing that leads into the app', async () => {
    api.publicList.mockResolvedValue(page)
    await open(`/l/${TOKEN}`)
    expect(api.publicList).toHaveBeenCalledWith(TOKEN)
    const text = document.body.textContent ?? ''
    for (const shown of ['Birthday', 'Makita DHP484', 'blue one', 'Desk lamp', 'Wanted', 'Owned']) {
      expect(text).toContain(shown)
    }
    expect(text).toMatch(/129[.,]90/)
    const images = [...document.querySelectorAll('img')].map((one) => one.getAttribute('src'))
    expect(images).toEqual([`/api/public/lists/${TOKEN}/photos/p1`])
    // The one way out is where to buy a Thing, in a new tab that is not the app's.
    const links = [...document.querySelectorAll('a[href]')]
    expect(links).toHaveLength(1)
    expect(links[0]?.getAttribute('href')).toBe('https://www.shop.example/makita?ref=1')
    expect(links[0]?.textContent).toContain('Where to buy')
    expect(links[0]?.textContent).toContain('shop.example')
    expect(links[0]?.getAttribute('target')).toBe('_blank')
    expect(links[0]?.getAttribute('rel')?.split(' ').sort()).toEqual([
      'nofollow',
      'noopener',
      'noreferrer',
    ])
    expect(text).not.toContain('javascript:')
    expect(document.head.querySelector('meta[name="robots"]')?.getAttribute('content')).toContain(
      'noindex',
    )
    expect(document.head.querySelector('meta[name="referrer"]')?.getAttribute('content')).toBe(
      'no-referrer',
    )
  })

  /** The open Thing's dialog, if any. */
  const dialog = () => document.querySelector<HTMLDialogElement>('dialog[open]')
  const tile = (name: string) =>
    [...document.querySelectorAll<HTMLButtonElement>('button.t-tile')].find((one) =>
      one.textContent?.includes(name),
    )
  async function openTile(name: string) {
    tile(name)?.click()
    await flushPromises()
  }

  it('shows cards as tiles that link nowhere, each opening its Thing', async () => {
    api.publicList.mockResolvedValue({ ...page, view: 'cards' })
    await open(`/l/${TOKEN}`)
    // The tiles are buttons: the page has no link until a Thing is open.
    expect(document.querySelectorAll('a[href]')).toHaveLength(0)
    expect(tile('Makita DHP484')?.textContent).toMatch(/129[.,]90/)
    expect(tile('Makita DHP484')?.textContent).toContain('Wanted')
    expect(dialog()).toBeNull()

    await openTile('Makita DHP484')
    const text = dialog()?.textContent ?? ''
    expect(text).toContain('Makita DHP484')
    expect(text).toMatch(/129[.,]90/)
    expect(text).toContain('blue one')
    // The tile keeps the thumbnail; the dialog shows the cover larger.
    expect(tile('Makita DHP484')?.querySelector('img')?.getAttribute('src')).toBe(
      `/api/public/lists/${TOKEN}/photos/p1`,
    )
    expect(dialog()?.querySelector('img')?.getAttribute('src')).toBe(
      `/api/public/lists/${TOKEN}/photos/p1/large`,
    )
    const links = [...(dialog()?.querySelectorAll('a[href]') ?? [])]
    expect(links).toHaveLength(1)
    expect(links[0]?.textContent).toContain('Buy at shop.example')
    expect(links[0]?.getAttribute('href')).toBe('https://www.shop.example/makita?ref=1')
    expect(links[0]?.getAttribute('target')).toBe('_blank')
    expect(links[0]?.getAttribute('rel')?.split(' ').sort()).toEqual([
      'nofollow',
      'noopener',
      'noreferrer',
    ])
  })

  it('offers no shop for a Thing whose Link is not an http(s) address', async () => {
    api.publicList.mockResolvedValue({ ...page, view: 'cards' })
    await open(`/l/${TOKEN}`)
    await openTile('Desk lamp')
    expect(dialog()?.textContent).toContain('Desk lamp')
    expect(dialog()?.querySelectorAll('a')).toHaveLength(0)
    expect(dialog()?.textContent).not.toContain('Buy at')
    expect(document.body.textContent).not.toContain('javascript:')
  })

  it('says plainly when the link no longer opens a list', async () => {
    api.publicList.mockRejectedValue(missing('list_share.not_found'))
    await open(`/l/${TOKEN}`)
    expect(document.body.textContent).toContain("This link doesn't work anymore")
    expect(document.body.textContent).not.toContain('Birthday')
  })
})
