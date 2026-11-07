import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// When the tokens or the invites fail to load, Settings shows the failure as
// a notice with a Retry button beside the words, and Retry asks again. The
// real API client runs; only the network under it is replaced, so the words
// are the kit's for a 5xx ("The service is temporarily unavailable…").
const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher, success: vi.fn(), error: vi.fn(), warning: vi.fn() }
})

vi.mock('@inator/ui-kit/v2', async (original) => ({
  ...(await original<typeof import('@inator/ui-kit/v2')>()),
  useToast: () => ({ success: mocks.success, error: mocks.error, warning: mocks.warning }),
}))

import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'
import SettingsView from '../../src/views/settings/SettingsView.vue'

const misaka: User = {
  id: '019f71aa-0000-7000-8000-000000000001',
  username: 'misaka',
  email: 'misaka@example.test',
  avatar_url: null,
  locale: 'en',
  is_admin: false,
  workspaces: [],
  default_workspace_id: null,
}

function toRequest([input, init]: unknown[]): Request {
  const url = input instanceof Request ? input.url : String(input)
  return new Request(new URL(url, 'https://thing.example.test'), init as RequestInit)
}

function listRequests(path: string): Request[] {
  return mocks.fetcher.mock.calls
    .map(toRequest)
    .filter((request) => request.method === 'GET' && new URL(request.url).pathname.endsWith(path))
}

function alerts(): HTMLElement[] {
  return [...document.body.querySelectorAll<HTMLElement>('[role="alert"]')]
}

function alertWith(words: string): HTMLElement | undefined {
  return alerts().find((notice) => notice.textContent?.includes(words))
}

function retryIn(notice: HTMLElement | undefined): HTMLButtonElement {
  const found = [...(notice?.querySelectorAll('button') ?? [])].find(
    (candidate) => candidate.textContent?.trim() === 'Retry',
  )
  if (!found) throw new Error('no Retry button in the notice')
  return found
}

/** The list at `path` answers 500 to its first `failures` requests, then an empty list. */
function failingList(path: string, failures: number) {
  let left = failures
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = toRequest([input, init])
    if (request.method === 'GET' && new URL(request.url).pathname.endsWith(path) && left > 0) {
      left -= 1
      return Response.json({ detail: 'boom' }, { status: 500 })
    }
    return Response.json([])
  })
}

describe('Settings: a list that fails to load', () => {
  let wrapper: ReturnType<typeof mount> | null = null

  beforeEach(() => {
    document.body.innerHTML = ''
    mocks.fetcher.mockReset()
    setActivePinia(createPinia())
    useAuthStore().applyUser(misaka)
    setTokensFromResponse({ access_token: 'this-tab-access-token' })
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
  })

  it('says the tokens failed, with a Retry that asks again', async () => {
    failingList('/tokens', 1)
    wrapper = mount(SettingsView, { attachTo: document.body })
    await flushPromises()

    // One notice: the invites loaded, only the tokens failed.
    expect(alerts()).toHaveLength(1)
    const notice = alertWith('temporarily unavailable')
    expect(notice).toBeDefined()
    expect(listRequests('/tokens')).toHaveLength(1)

    retryIn(notice).click()
    await flushPromises()

    expect(listRequests('/tokens')).toHaveLength(2)
    expect(listRequests('/invites')).toHaveLength(1)
    expect(alerts()).toHaveLength(0)
  })

  it('says the invites failed, with a Retry that asks again', async () => {
    failingList('/invites', 1)
    wrapper = mount(SettingsView, { attachTo: document.body })
    await flushPromises()

    expect(alerts()).toHaveLength(1)
    const notice = alertWith('temporarily unavailable')
    expect(notice).toBeDefined()
    expect(listRequests('/invites')).toHaveLength(1)

    retryIn(notice).click()
    await flushPromises()

    expect(listRequests('/invites')).toHaveLength(2)
    expect(listRequests('/tokens')).toHaveLength(1)
    expect(alerts()).toHaveLength(0)
  })
})
