// A list's description: plain text that keeps its lines, its http(s)
// addresses links to a new tab. Owners and editors add and change it from the
// list's page; a viewer only reads it; the list's public link shows it too.
// Nothing in the text becomes markup.
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { dialogButton, item, settle, WISHLIST } from './lists-support'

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
  for (const meta of document.head.querySelectorAll('meta')) meta.remove()
})

describe("a list's description", () => {
  it('is added from the empty row, saved with its lines, and taken away when emptied', async () => {
    await open()
    expect(description()).toBeNull()
    button('Add a description')?.click()
    await settle()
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

    button('Edit description')?.click()
    await settle()
    const again = document.querySelector<HTMLTextAreaElement>('dialog[open] textarea')
    expect(again?.value).toBe('12 Elm St\nApt 4')
    again!.value = '   '
    again!.dispatchEvent(new Event('input'))
    await flushPromises()
    dialogButton('Save')?.click()
    await settle()
    expect(api.updateList).toHaveBeenLastCalledWith('l-wish', { description: null })
    expect(description()).toBeNull()
    expect(button('Add a description')).toBeTruthy()
  })

  it('links only its http(s) addresses and makes no markup of the rest', async () => {
    api.getList.mockResolvedValue({ ...WISHLIST, description: HOSTILE })
    await open()
    expectSafe(description())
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
    expect(button('Add a description')).toBeUndefined()
  })

  it('shows on the public link the same way', async () => {
    api.publicList.mockResolvedValue({
      name: 'Birthday',
      description: HOSTILE,
      kind: 'static',
      view: 'rows',
      truncated: false,
      things: [],
    })
    await open(`/l/${'A'.repeat(43)}`)
    expectSafe(description())
  })
})
