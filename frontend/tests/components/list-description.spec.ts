// A list's description: plain text that keeps its lines, its http(s)
// addresses links to a new tab. Owners and editors add and change it from the
// list's page; a viewer only reads it; the list's public link shows it too.
// Nothing in the text becomes markup. It sits in one row with its first line;
// longer text opens in place from that row, and stays open or closed per list.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { dialogButton, item, pick, settle, WISHLIST } from './lists-support'

const api = vi.hoisted(() => ({
  getList: vi.fn(),
  listItems: vi.fn(),
  updateList: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(),
  publicList: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ListView from '../../src/views/lists/ListView.vue'
import PublicListView from '../../src/views/lists/PublicListView.vue'

const HOSTILE = [
  'Deliver to: 12 Elm St',
  'Apt 4 <img src=x onerror="alert(1)"><b>bold</b>',
  'Track it at https://shop.example/track?id=1&x=2. Or javascript:alert(1)',
  'data:text/html,<script>alert(1)</script> and (https://www.example.org/a)',
  'See https://en.wikipedia.org/wiki/Mercury_(planet), then (https://x.example/b_(c)).',
].join('\n')

let wrapper: ReturnType<typeof mount> | undefined

function as(role: 'owner' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
}

async function open(path = '/lists/l-wish') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lists/:id', component: ListView },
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

const description = () => document.querySelector<HTMLElement>('.t-linked')
const row = () => document.querySelector<HTMLElement>('.l-desc')
const toggle = () => row()?.querySelector<HTMLButtonElement>('button[aria-expanded]') ?? null
const opened = () => document.getElementById(toggle()?.getAttribute('aria-controls') ?? '')
const isShown = (element: HTMLElement | null) => !!element && element.style.display !== 'none'
const ADDRESS = "12.12, Ім'я Фамілія\nНП 11111\nhttps://shop.example/track"
const button = (label: string) =>
  [...document.querySelectorAll<HTMLElement>('button, [role="button"]')].find(
    (one) => one.textContent?.trim().startsWith(label) || one.getAttribute('aria-label') === label,
  )

/** The links of the description and that nothing else in it became markup. */
function expectSafe(paragraph: HTMLElement | null) {
  expect(paragraph).not.toBeNull()
  expect(paragraph?.querySelectorAll('img, b, script')).toHaveLength(0)
  expect(paragraph?.textContent).toBe(HOSTILE)
  const links = [...(paragraph?.querySelectorAll('a') ?? [])]
  expect(links.map((one) => one.getAttribute('href'))).toEqual([
    'https://shop.example/track?id=1&x=2',
    'https://www.example.org/a',
    'https://en.wikipedia.org/wiki/Mercury_(planet)',
    'https://x.example/b_(c)',
  ])
  for (const link of links) {
    expect(link.getAttribute('target')).toBe('_blank')
    expect(link.getAttribute('rel')?.split(' ').sort()).toEqual([
      'nofollow',
      'noopener',
      'noreferrer',
    ])
  }
}

beforeEach(() => {
  as('owner')
  api.getList.mockResolvedValue(WISHLIST)
  api.listItems.mockResolvedValue({ items: [item('Lens', 0)], total: 1 })
  api.classes.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.updateList.mockImplementation(async (_id, patch) => ({ ...WISHLIST, ...patch }))
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
  localStorage.clear()
  for (const meta of document.head.querySelectorAll('meta')) meta.remove()
})

describe("a list's description", () => {
  it('is added from the ⋯ menu, saved with its lines, and taken away when emptied', async () => {
    await open()
    expect(row()).toBeNull()
    await pick('List actions', 'Add description')
    const field = document.querySelector<HTMLTextAreaElement>(
      'dialog[open] textarea[aria-label="Description"]',
    )
    expect(field).not.toBeNull()
    field!.value = '  12 Elm St\nApt 4  '
    field!.dispatchEvent(new Event('input'))
    await flushPromises()
    dialogButton('Save')?.click()
    await settle()

    expect(api.updateList).toHaveBeenCalledWith('l-wish', { description: '12 Elm St\nApt 4' })
    expect(description()?.textContent).toBe('12 Elm St\nApt 4')

    await pick('List actions', 'Edit description')
    const again = document.querySelector<HTMLTextAreaElement>('dialog[open] textarea')
    expect(again?.value).toBe('12 Elm St\nApt 4')
    again!.value = '   '
    again!.dispatchEvent(new Event('input'))
    await flushPromises()
    dialogButton('Save')?.click()
    await settle()
    expect(api.updateList).toHaveBeenLastCalledWith('l-wish', { description: null })
    expect(row()).toBeNull()
    await pick('List actions', 'Add description')
    expect(document.querySelector<HTMLTextAreaElement>('dialog[open] textarea')?.value).toBe('')
  })

  it('is changed from the pencil on its row, closed or open', async () => {
    api.getList.mockResolvedValue({ ...WISHLIST, description: ADDRESS })
    await open()
    button('Edit description')?.click()
    await settle()
    expect(document.querySelector<HTMLTextAreaElement>('dialog[open] textarea')?.value).toBe(
      ADDRESS,
    )
    dialogButton('Cancel')?.click()
    await settle()
    toggle()?.click()
    await flushPromises()
    button('Edit description')?.click()
    await settle()
    expect(document.querySelector('dialog[open] textarea')).not.toBeNull()
  })

  it('shows only its first line, closed, until its row is opened, then the whole text in place', async () => {
    api.getList.mockResolvedValue({ ...WISHLIST, description: ADDRESS })
    await open()
    const closed = toggle()
    expect(closed?.getAttribute('aria-expanded')).toBe('false')
    expect(closed?.textContent).toContain("12.12, Ім'я Фамілія")
    expect(closed?.textContent).not.toContain('11111')
    expect(isShown(opened())).toBe(false)

    closed?.click()
    await flushPromises()
    // The same button, so focus stays where it was; the line it showed is now
    // read once, in the text, not again in the button.
    expect(toggle()).toBe(closed)
    expect(closed?.getAttribute('aria-expanded')).toBe('true')
    expect(closed?.textContent?.trim()).toBe('Description')
    expect(isShown(opened())).toBe(true)
    expect(opened()?.textContent).toBe(ADDRESS)
    expect(opened()?.querySelector('a')?.getAttribute('href')).toBe('https://shop.example/track')

    closed?.click()
    await flushPromises()
    expect(closed?.getAttribute('aria-expanded')).toBe('false')
    expect(isShown(opened())).toBe(false)
  })

  it('stays open or closed per list on this device', async () => {
    api.getList.mockResolvedValue({ ...WISHLIST, description: ADDRESS })
    await open()
    toggle()?.click()
    await flushPromises()

    wrapper?.unmount()
    document.body.innerHTML = ''
    await open()
    expect(toggle()?.getAttribute('aria-expanded')).toBe('true')

    wrapper?.unmount()
    document.body.innerHTML = ''
    api.getList.mockResolvedValue({ ...WISHLIST, id: 'l-other', description: ADDRESS })
    await open('/lists/l-other')
    expect(toggle()?.getAttribute('aria-expanded')).toBe('false')

    wrapper?.unmount()
    document.body.innerHTML = ''
    api.getList.mockResolvedValue({ ...WISHLIST, description: ADDRESS })
    await open()
    toggle()?.click()
    await flushPromises()
    wrapper?.unmount()
    document.body.innerHTML = ''
    await open()
    expect(toggle()?.getAttribute('aria-expanded')).toBe('false')
  })

  it('has nothing to open when it fits on its one line', async () => {
    api.getList.mockResolvedValue({
      ...WISHLIST,
      description: 'Ask first, see https://x.example/a',
    })
    await open()
    expect(toggle()).toBeNull()
    expect(row()?.querySelector('[aria-expanded]')).toBeNull()
    expect(description()?.textContent).toBe('Ask first, see https://x.example/a')
    expect(description()?.querySelector('a')?.getAttribute('href')).toBe('https://x.example/a')
    expect(button('Edit description')).toBeTruthy()
  })

  it('opens a single line that is cut at the row’s width', async () => {
    const wide = vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockImplementation(function (
      this: HTMLElement,
    ) {
      return this.matches('.t-linked, .l-desc__peek') ? 900 : 0
    })
    const narrow = vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(300)
    try {
      api.getList.mockResolvedValue({ ...WISHLIST, description: 'A very long address line' })
      await open()
      expect(toggle()?.getAttribute('aria-expanded')).toBe('false')
      toggle()?.click()
      await flushPromises()
      expect(opened()?.textContent).toBe('A very long address line')
    } finally {
      wide.mockRestore()
      narrow.mockRestore()
    }
  })

  it('links only its http(s) addresses and makes no markup of the rest', async () => {
    api.getList.mockResolvedValue({ ...WISHLIST, description: HOSTILE })
    await open()
    expectSafe(description())
    expect(toggle()?.textContent).toContain('Deliver to: 12 Elm St')
  })

  it('is read by a viewer, who has no way to change it or to add one', async () => {
    as('viewer')
    api.getList.mockResolvedValue({ ...WISHLIST, description: 'Ask before buying' })
    await open()
    expect(description()?.textContent).toBe('Ask before buying')
    expect(button('Edit description')).toBeUndefined()

    wrapper?.unmount()
    document.body.innerHTML = ''
    api.getList.mockResolvedValue(WISHLIST)
    await open()
    expect(row()).toBeNull()
    expect(document.querySelector('[aria-label="List actions"]')).toBeNull()
  })

  it('shows on the public link the same way, closed at first and kept per link, with no pencil', async () => {
    const token = 'A'.repeat(43)
    api.publicList.mockResolvedValue({
      name: 'Birthday',
      description: HOSTILE,
      kind: 'static',
      view: 'rows',
      truncated: false,
      things: [],
    })
    await open(`/l/${token}`)
    expectSafe(description())
    expect(button('Edit description')).toBeUndefined()
    expect(toggle()?.getAttribute('aria-expanded')).toBe('false')
    expect(isShown(opened())).toBe(false)
    toggle()?.click()
    await flushPromises()
    expect(isShown(opened())).toBe(true)

    wrapper?.unmount()
    document.body.innerHTML = ''
    await open(`/l/${token}`)
    expect(toggle()?.getAttribute('aria-expanded')).toBe('true')
    wrapper?.unmount()
    document.body.innerHTML = ''
    await open(`/l/${'B'.repeat(43)}`)
    expect(toggle()?.getAttribute('aria-expanded')).toBe('false')
  })

  it('shows nothing on the public link without one', async () => {
    api.publicList.mockResolvedValue({
      name: 'Birthday',
      description: null,
      kind: 'static',
      view: 'rows',
      truncated: false,
      things: [],
    })
    await open(`/l/${'A'.repeat(43)}`)
    expect(row()).toBeNull()
  })
})
