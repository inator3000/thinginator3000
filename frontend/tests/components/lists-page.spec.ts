// The Lists page: the lists picked by hand, then the saved searches. A row
// opens its list (a static one on its own page, a saved search as the
// Things page with it); owners and editors make a new list, which is a
// static one, and rename or delete one; a viewer only opens them.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'
import { dialogButton, pick, SEARCH, settle, typeInto, WISHLIST } from './lists-support'

const api = vi.hoisted(() => ({
  lists: vi.fn(),
  createList: vi.fn(),
  updateList: vi.fn(),
  deleteList: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ListsView from '../../src/views/lists/ListsView.vue'

let wrapper: ReturnType<typeof mount> | undefined
let router: Router
const Elsewhere = { render: () => h('p', 'elsewhere') }

function as(role: 'owner' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role }],
    default_workspace_id: 'w1',
  })
}

async function open() {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lists', component: ListsView },
      { path: '/:rest(.*)*', component: Elsewhere },
    ],
  })
  await router.push('/lists')
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const sections = () =>
  [...document.querySelectorAll('.l-section')].map((section) => ({
    title: section.querySelector('h2, h3')?.textContent?.trim(),
    rows: [...section.querySelectorAll('.ik-row .t-strong')].map((one) => one.textContent?.trim()),
  }))
const row = (name: string) =>
  [...document.querySelectorAll<HTMLElement>('.ik-row')].find(
    (one) => one.querySelector('.t-strong')?.textContent?.trim() === name,
  )
const button = (label: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === label,
  )

beforeEach(() => {
  as('owner')
  api.lists.mockResolvedValue({ items: [SEARCH, WISHLIST] })
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

describe('the Lists page', () => {
  it('shows the lists picked by hand apart from the saved searches, each with its line', async () => {
    await open()
    expect(sections()).toEqual([
      { title: 'Picked by hand', rows: ['Wishlist'] },
      { title: 'Saved searches', rows: ['Big servers'] },
    ])
    expect(row('Wishlist')?.textContent).toContain('3 things')
    expect(row('Big servers')?.textContent).toContain('class:server owned · table')
  })

  it('says a view its search names by layout: once, by its word', async () => {
    api.lists.mockResolvedValue({
      items: [
        { ...SEARCH, q: 'class:server layout:table sort:name', view: 'table' },
        {
          ...SEARCH,
          id: 'l9',
          name: 'Every thing',
          q: 'layout:cards',
          status: null,
          view: 'cards',
        },
      ],
    })
    await open()
    expect(row('Big servers')?.querySelector('.t-meta .t-line')?.textContent).toBe(
      'class:server sort:name owned · table',
    )
    expect(row('Every thing')?.querySelector('.t-meta .t-line')?.textContent).toBe(
      'All things · cards',
    )
  })

  it('says the tree by its word where the search names it, and leaves the first view unsaid', async () => {
    api.lists.mockResolvedValue({
      items: [
        { ...SEARCH, q: 'class:server layout:tree', view: 'rows' },
        { ...SEARCH, id: 'l9', name: 'Plain', q: 'class:server', view: 'rows' },
      ],
    })
    await open()
    expect(row('Big servers')?.querySelector('.t-meta .t-line')?.textContent).toBe(
      'class:server owned · tree',
    )
    expect(row('Plain')?.querySelector('.t-meta .t-line')?.textContent).toBe('class:server owned')
  })

  it('opens a static list on its page and a saved search on Things', async () => {
    await open()
    row('Wishlist')?.querySelector<HTMLElement>('.ik-row__main')?.click()
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/lists/l-wish')

    await router.push('/lists')
    await flushPromises()
    row('Big servers')?.querySelector<HTMLElement>('.ik-row__main')?.click()
    await flushPromises()
    expect(router.currentRoute.value.fullPath).toBe('/things?list=l-search')
  })

  it('makes a new list a static one and opens it', async () => {
    api.createList.mockResolvedValue({ ...WISHLIST, id: 'l-new', name: 'To sell', item_count: 0 })
    await open()
    button('New list')?.click()
    await settle()
    await typeInto('Name', 'To sell')
    dialogButton('Create')?.click()
    await settle()
    expect(api.createList).toHaveBeenCalledWith({ kind: 'static', name: 'To sell' })
    expect(router.currentRoute.value.fullPath).toBe('/lists/l-new')
  })

  it('deletes a list only once the confirmation says so', async () => {
    api.deleteList.mockResolvedValue({ id: 'l-wish' })
    await open()
    await pick('Wishlist: list actions', 'Delete')
    expect(document.querySelector('dialog[open]')?.textContent).toContain(
      'The list and its notes go',
    )
    expect(api.deleteList).not.toHaveBeenCalled()
    dialogButton('Delete')?.click()
    await settle()
    expect(api.deleteList).toHaveBeenCalledWith('l-wish')
    expect(sections()[0]?.rows).toEqual([])
  })

  it('gives a viewer the lists to open and nothing to change', async () => {
    as('viewer')
    await open()
    expect(sections().flatMap((one) => one.rows)).toEqual(['Wishlist', 'Big servers'])
    expect(button('New list')).toBeUndefined()
    expect(document.querySelector('[aria-label$=": list actions"]')).toBeNull()
  })
})
