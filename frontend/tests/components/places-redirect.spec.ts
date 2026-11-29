// The Places page is the Things page's tree now: an old link or bookmark to
// /places opens the tree of every place (is:place status:any). The app's own
// router runs; only the network under it is replaced.
import { flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { setTokensFromResponse } from '../../src/api/client'
import { router } from '../../src/router'

beforeEach(() => {
  sessionStorage.clear()
  setActivePinia(createPinia())
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    if (new URL(request.url).pathname.endsWith('/auth/me')) {
      return Response.json({
        id: '019f71aa-0000-7000-8000-000000000001',
        username: 'misaka',
        email: null,
        avatar_url: null,
        locale: 'en',
        is_admin: false,
        workspaces: [
          {
            id: '019f71aa-0000-7000-8000-0000000000a1',
            name: 'Home',
            kind: 'personal',
            role: 'owner',
          },
        ],
        default_workspace_id: '019f71aa-0000-7000-8000-0000000000a1',
      })
    }
    return Response.json({ detail: 'Not found' }, { status: 404 })
  })
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
})

it('opens /places as the Things tree of every place, over the default search', async () => {
  await router.push('/places')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/things')
  expect(router.currentRoute.value.query).toEqual({
    q: 'is:place status:any layout:tree',
    default: '1',
  })
})
