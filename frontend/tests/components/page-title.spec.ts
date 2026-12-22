// A page names what it shows in the tab, as "<name> - Thinginator3000": a
// list (the public link's page and the member's own), a Thing, a class. Until
// it is read, and
// for a link that opens nothing, the tab keeps the page's own title. The
// app's own router runs; only the network under it is replaced.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { RouterView } from 'vue-router'
import { WISHLIST } from './lists-support'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher, held: null as Promise<void> | null }
})

import { setTokensFromResponse } from '../../src/api/client'
import { router } from '../../src/router'
import { LAMP, thing } from './thing-page-support'

const GOOD = 'G'.repeat(43)
const PUBLIC = {
  name: 'Birthday',
  description: 'Deliver to: 12 Elm St',
  kind: 'static',
  view: 'rows',
  truncated: false,
  things: [],
}
const DRILL = '019f0000-0000-7000-8000-0000000000e2'
const CLASS = {
  id: '019f71aa-0000-7000-8000-0000000000c1',
  name: 'Machine',
  description: null,
  fields: [],
  own_fields: [],
  parent_id: null,
  counted: false,
  name_template: null,
  things_count: 0,
}
const DETAILS = {
  key: 'details',
  name: 'Details',
  fields: [],
  custom_fields: [],
  hidden: [],
  order: [],
  things_count: 0,
}
const home = {
  id: '019f71aa-0000-7000-8000-0000000000a1',
  name: 'Home',
  kind: 'personal',
  role: 'owner',
}

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(async () => {
  sessionStorage.clear()
  setActivePinia(createPinia())
  mocks.held = null
  mocks.fetcher.mockReset()
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    const path = new URL(request.url).pathname
    if (path.endsWith('/auth/me')) {
      return Response.json({
        id: '019f71aa-0000-7000-8000-000000000001',
        username: 'jordan',
        email: null,
        avatar_url: null,
        locale: 'en',
        is_admin: false,
        workspaces: [home],
        default_workspace_id: home.id,
      })
    }
    if (path.endsWith(`/public/lists/${GOOD}`)) {
      await mocks.held
      return Response.json(PUBLIC)
    }
    if (path.endsWith('/lists/l-wish')) {
      await mocks.held
      return Response.json(WISHLIST)
    }
    if (path.endsWith(`/things/${LAMP}`)) return Response.json(thing())
    if (path.endsWith(`/things/${DRILL}`)) return Response.json(thing({ id: DRILL, name: 'Drill' }))
    if (path.endsWith(`/classes/${CLASS.id}`)) return Response.json(CLASS)
    if (path.endsWith('/classes/builtin')) return Response.json({ items: [DETAILS] })
    if (path.endsWith('/api/lists')) return Response.json({ items: [WISHLIST], total: 1 })
    if (path.endsWith('/lists/l-wish/items')) return Response.json({ items: [], total: 0 })
    if (path.endsWith('/classes') || path.endsWith('/classes/built-in'))
      return Response.json({ items: [] })
    return Response.json({ detail: 'Not found' }, { status: 404 })
  })
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  await router.push('/lists')
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  for (const meta of document.head.querySelectorAll('meta')) meta.remove()
})

async function open(path: string) {
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router] }, attachTo: document.body },
  )
  await router.push(path)
  await flushPromises()
}

it("names the public link's list in the tab once it is read", async () => {
  let release = () => {}
  mocks.held = new Promise((resolve) => {
    release = resolve
  })
  await open(`/l/${GOOD}`)
  expect(document.title).toBe('Shared list - Thinginator3000')

  release()
  await flushPromises()
  expect(document.title).toBe('Birthday - Thinginator3000')
  expect(document.title).not.toContain('Elm')

  await router.push('/lists')
  await flushPromises()
  expect(document.title).toBe('Lists - Thinginator3000')
})

it('keeps the generic title for a link that opens nothing', async () => {
  await open(`/l/${'V'.repeat(43)}`)
  expect(document.body.textContent).toContain("doesn't")
  expect(document.title).toBe('Shared list - Thinginator3000')
  // One main region and one heading: where a screen reader goes on a page.
  expect(document.querySelectorAll('main')).toHaveLength(1)
  expect(document.querySelector('main h1')?.textContent).toContain("doesn't")
})

it('heads the page of a built-in class there is not', async () => {
  await open('/classes/built-in/nothing')
  expect(document.querySelector('main h1')?.textContent).toBe('No such class')
})

it("names the member's own list in the tab, through a change of the address's query", async () => {
  await open('/lists/l-wish')
  expect(document.title).toBe('Wishlist - Thinginator3000')

  await router.replace({ path: '/lists/l-wish', query: { q: 'lamp' } })
  await flushPromises()
  expect(document.title).toBe('Wishlist - Thinginator3000')

  await router.push('/lists')
  await flushPromises()
  expect(document.title).toBe('Lists - Thinginator3000')
})

it('names a Thing in the tab, and the next one after it', async () => {
  await open(`/things/${LAMP}`)
  expect(document.title).toBe('Lamp - Thinginator3000')

  await router.push(`/things/${DRILL}`)
  await flushPromises()
  expect(document.title).toBe('Drill - Thinginator3000')

  await router.push('/lists')
  await flushPromises()
  expect(document.title).toBe('Lists - Thinginator3000')
})

it.each([
  ['a class', `/classes/${CLASS.id}`, 'Machine'],
  ['a built-in class', '/classes/built-in/details', 'Details'],
])('names %s in the tab', async (_, path, name) => {
  await open(path)
  expect(document.title).toBe(`${name} - Thinginator3000`)
})
