// The Labels page's Print tab: what to print comes from the address (Things
// by id, a place and all in it, a search less those let go), a search adds
// Things and places (a place with everything in it, each Thing once), Remove
// and Clear take them off, and every change is the address's `ids` without
// loading the labels again.
import { clearToasts, toasts } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import { exceptOf, searchOf, searchQuery } from '../../src/lib/labelPicks'
import LabelsView from '../../src/views/things/LabelsView.vue'

const thing = (n: number, over: Record<string, unknown> = {}) => ({
  id: `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`,
  name: `Thing ${n}`,
  asset_label: `000-${String(n).padStart(3, '0')}`,
  path: [],
  is_place: false,
  cover: null,
  ...over,
})
const page = (items: unknown[], more = false) => ({
  items,
  has_more: more,
  next_cursor: more ? 'next' : null,
})

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
  vi.clearAllMocks()
  vi.useRealTimers()
  clearToasts()
})

async function labels(query: Record<string, string>) {
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
  } as never)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/labels', query })
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}
const listed = () =>
  [...document.querySelectorAll('[aria-label="To print"] li strong')].map((one) => one.textContent)
const buttonNamed = (label: string) =>
  document.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)
async function search(text: string) {
  const input = document.querySelector<HTMLInputElement>(
    'input[aria-label="Search things and places to add"]',
  )!
  input.value = text
  input.dispatchEvent(new Event('input'))
  await vi.waitFor(() => expect(api.listThings).toHaveBeenCalledWith({ q: text, limit: 30 }))
  await flushPromises()
}

describe('what the address names', () => {
  it('prints what a search finds (a saved search’s `q`), every page of it', async () => {
    api.listThings
      .mockResolvedValueOnce(page([thing(1), thing(2)], true))
      .mockResolvedValueOnce(page([thing(3)]))
    await labels({ q: 'tag:box' })
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1', 'Thing 2', 'Thing 3']))
    expect(api.listThings).toHaveBeenNthCalledWith(1, { q: 'tag:box', limit: 200, cursor: null })
    expect(api.listThings).toHaveBeenNthCalledWith(2, { q: 'tag:box', limit: 200, cursor: 'next' })
    expect(document.body.textContent).toContain('3 labels')
  })

  it('prints a whole search less those let go, as the selection bar sends it', async () => {
    api.listThings.mockResolvedValue(page([thing(1), thing(2), thing(3)]))
    await labels(searchQuery({ q: 'ram', status: ['owned'] }, [thing(2).id]))
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1', 'Thing 3']))
    expect(api.listThings).toHaveBeenCalledWith({
      q: 'ram',
      status: ['owned'],
      limit: 200,
      cursor: null,
    })
  })

  it('reads a search only for what a search may say', () => {
    expect(
      searchOf({
        search: JSON.stringify({ q: 'x', status: ['owned', 'nope'], evil: 1, top_level: 'y' }),
      }),
    ).toEqual({ q: 'x', status: ['owned'] })
    expect(searchOf({ search: '{not json' })).toBeNull()
    expect(searchOf({ search: '[1]' })).toBeNull()
    expect(searchOf({ q: '  ' })).toBeNull()
    expect([...exceptOf({ except: 'a,,b' })]).toEqual(['a', 'b'])
  })
})

describe('changing what to print', () => {
  it('adds what the search finds, once each, and says it in the address without loading again', async () => {
    api.getThing.mockImplementation(async (id: string) => [thing(1)].find((one) => one.id === id))
    await labels({ ids: thing(1).id })
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1']))
    api.listThings.mockResolvedValue(page([thing(1), thing(2)]))
    await search('thing')
    expect(buttonNamed('Thing 1 is added')?.disabled).toBe(true)
    buttonNamed('Add Thing 2')!.click()
    await flushPromises()
    expect(listed()).toEqual(['Thing 1', 'Thing 2'])
    expect(router.currentRoute.value.query.ids).toBe(`${thing(1).id},${thing(2).id}`)
    expect(api.getThing).toHaveBeenCalledTimes(1)
    expect(buttonNamed('Thing 2 is added')?.disabled).toBe(true)
  })

  it('adds a place with everything anywhere in it, what is there already once', async () => {
    const shelf = thing(10, { name: 'Shelf', is_place: true })
    api.getThing.mockImplementation(async (id: string) =>
      [thing(1), shelf].find((one) => one.id === id),
    )
    await labels({ ids: thing(1).id })
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1']))
    api.listThings.mockResolvedValueOnce(page([shelf]))
    await search('shelf')
    api.listThings.mockResolvedValueOnce(page([thing(1), thing(11)]))
    buttonNamed('Add Shelf and everything in it')!.click()
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1', 'Shelf', 'Thing 11']))
    expect(api.listThings).toHaveBeenLastCalledWith({ within: shelf.id, limit: 200, cursor: null })
  })

  it('adds at most 500 of a big place, and says it holds more', async () => {
    const hall = thing(10, { name: 'Hall', is_place: true })
    api.getThing.mockImplementation(async (id: string) =>
      [thing(1), hall].find((one) => one.id === id),
    )
    await labels({ ids: thing(1).id })
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1']))
    api.listThings.mockResolvedValueOnce(page([hall]))
    await search('hall')
    // A place of 1000, 200 to a page: the third page passes the 500.
    let next = 1000
    api.listThings.mockImplementation(async () =>
      page(
        Array.from({ length: 200 }, () => thing(next++)),
        true,
      ),
    )
    buttonNamed('Add Hall and everything in it')!.click()
    await vi.waitFor(() => expect(document.body.textContent).toContain('500 labels'))
    expect(router.currentRoute.value.query.ids?.toString().split(',')).toHaveLength(500)
    expect(document.body.textContent).toContain(
      'That place holds more: only the first 500 labels are here.',
    )
    expect(api.listThings).toHaveBeenCalledTimes(4)
  })

  it('says when what is in a place could not be added, and keeps the list', async () => {
    const shelf = thing(10, { name: 'Shelf', is_place: true })
    api.getThing.mockImplementation(async (id: string) =>
      [thing(1), shelf].find((one) => one.id === id),
    )
    await labels({ ids: thing(1).id })
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1']))
    api.listThings.mockResolvedValueOnce(page([shelf]))
    await search('shelf')
    api.listThings.mockRejectedValueOnce(new Error('offline'))
    buttonNamed('Add Shelf and everything in it')!.click()
    await vi.waitFor(() =>
      expect(
        toasts.find((one) => one.text.startsWith('Could not add what is in Shelf: '))?.tone,
      ).toBe('error'),
    )
    expect(listed()).toEqual(['Thing 1'])
    expect(router.currentRoute.value.query.ids).toBe(thing(1).id)
  })

  it('takes one off with Remove and all with Clear, the address following', async () => {
    api.getThing.mockImplementation(async (id: string) =>
      [thing(1), thing(2)].find((one) => one.id === id),
    )
    await labels({ ids: `${thing(1).id},${thing(2).id}` })
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1', 'Thing 2']))
    buttonNamed('Remove Thing 1')!.click()
    await flushPromises()
    expect(listed()).toEqual(['Thing 2'])
    expect(router.currentRoute.value.query.ids).toBe(thing(2).id)
    ;[...document.querySelectorAll('button')]
      .find((one) => one.textContent?.trim() === 'Clear')!
      .click()
    await flushPromises()
    expect(listed()).toEqual([])
    expect(router.currentRoute.value.query.ids).toBeUndefined()
    expect(document.querySelector('[data-testid="labels-empty"]')).not.toBeNull()
    expect(api.getThing).toHaveBeenCalledTimes(2)
  })

  it('turns a search into the Things it found once one is taken off', async () => {
    api.listThings.mockResolvedValue(page([thing(1), thing(2)]))
    await labels({ q: 'tag:box' })
    await vi.waitFor(() => expect(listed()).toEqual(['Thing 1', 'Thing 2']))
    buttonNamed('Remove Thing 2')!.click()
    await flushPromises()
    expect(router.currentRoute.value.query).toMatchObject({ ids: thing(1).id })
    expect(router.currentRoute.value.query.q).toBeUndefined()
    expect(listed()).toEqual(['Thing 1'])
  })
})
