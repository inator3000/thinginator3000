// A link to a Thing, a list or a class while another of the reader's own
// workspaces is open: the page names the workspace that has it and opens it
// there. One that none of their workspaces has is gone, whether it was
// deleted or is someone else's (the server answers both alike). The app's own
// router runs; only the network under it is replaced.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, type Pinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { RouterView } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { setTokensFromResponse } from '../../src/api/client'
import { router } from '../../src/router'
import { useAuthStore } from '../../src/stores/auth'

const home = { id: '019f71aa-0000-7000-8000-0000000000a1', name: 'Home', kind: 'personal' }
const garage = { id: '019f71aa-0000-7000-8000-0000000000a2', name: 'Garage', kind: 'shared' }
const ITEM = '019f71aa-0000-7000-8000-0000000000e1'
const LINKS = [
  ['thing', `/things/${ITEM}`, 'All things'],
  ['list', `/lists/${ITEM}`, 'All lists'],
  ['class', `/classes/${ITEM}`, 'All classes'],
] as const

let pinia: Pinia
let wrapper: ReturnType<typeof mount> | undefined
let mine = [home, garage]
/** Where the server says ITEM is: a workspace's id, none of mine (404), or a failure. */
let held: string | null | 'fails' = null
/** The workspaces each read of the item itself was made in. */
let read: (string | null)[] = []

beforeEach(async () => {
  sessionStorage.clear()
  localStorage.clear()
  mine = [home, garage]
  held = null
  read = []
  pinia = createPinia()
  setActivePinia(pinia)
  mocks.fetcher.mockReset()
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    const path = new URL(request.url).pathname
    if (path.endsWith('/auth/me'))
      return Response.json({
        id: '019f71aa-0000-7000-8000-000000000001',
        username: 'jordan',
        email: null,
        avatar_url: null,
        locale: 'en',
        is_admin: false,
        workspaces: mine.map((one) => ({ ...one, role: 'owner' })),
        default_workspace_id: home.id,
      })
    if (path.includes('/workspaces/holding/') && held === 'fails')
      return Response.json({ detail: 'Unavailable' }, { status: 503 })
    if (path.includes('/workspaces/holding/') && held) return Response.json({ workspace_id: held })
    if (path.endsWith(`/${ITEM}`) && !path.includes('/holding/'))
      read.push(request.headers.get('x-workspace-id'))
    if (path.endsWith('/classes') || path.endsWith('/classes/builtin'))
      return Response.json({ items: [] })
    return Response.json({ detail: 'Not found' }, { status: 404 })
  })
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  await router.push('/lists')
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

async function open(path: string) {
  const auth = useAuthStore()
  // As the app's frame does: another workspace draws the page again.
  wrapper = mount(
    { render: () => h(RouterView, { key: String(auth.activeWorkspaceId) }) },
    { global: { plugins: [router, pinia] } },
  )
  await router.push(path)
  await flushPromises()
  await flushPromises()
  return wrapper
}
const button = (text: string) =>
  wrapper?.findAll('button').find((one) => one.text() === text) ?? null

it.each(LINKS)(
  'names the workspace of mine that has the %s and opens it there',
  async (kind, path) => {
    held = garage.id
    const page = await open(path)

    expect(page.text()).not.toContain('It was deleted')
    expect(page.text()).toContain('Garage')
    expect(page.find('h1').text()).toBe(`This ${kind} is in another workspace`)
    expect(page.text()).toContain('Garage')
    expect(page.text()).not.toContain('deleted')
    expect(read).toEqual([home.id])

    await button('Switch and open it')?.trigger('click')
    await flushPromises()

    expect(String(useAuthStore().activeWorkspaceId)).toBe(garage.id)
    expect(router.currentRoute.value.path).toBe(path)
    expect(read).toEqual([home.id, garage.id])
  },
)

it.each(LINKS)('says a %s that none of my workspaces has is gone', async (kind, path, all) => {
  const page = await open(path)

  expect(page.find('h1').text()).toBe(`This ${kind} is gone`)
  expect(page.text()).toContain(all)
  expect(button('Switch and open it')).toBeNull()
})

it('still says the thing is not here when where it is cannot be read', async () => {
  held = 'fails'
  const page = await open(`/things/${ITEM}`)

  expect(page.find('h1').text()).toBe('This thing is gone')
})

it('names no workspace the account is not in', async () => {
  held = '019f71aa-0000-7000-8000-0000000000ff'
  const page = await open(`/things/${ITEM}`)

  expect(page.find('h1').text()).toBe('This thing is gone')
  expect(button('Switch and open it')).toBeNull()
})
