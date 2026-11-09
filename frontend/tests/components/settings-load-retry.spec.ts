import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// When the tokens or the invites fail to load and there is nothing to show,
// Settings says so in that list's place, with the kit's words for a 5xx ("The
// service is temporarily unavailable…") and a Try again that asks again; the
// other list is untouched. The real API client runs; only the network under
// it is replaced.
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

/** The heading of the list named `title`, or of the failure that stands in its place. */
function heading(title: string): HTMLElement | undefined {
  return [...document.body.querySelectorAll<HTMLElement>('h1, h2, h3, h4, p')].find(
    (candidate) => candidate.textContent?.trim() === title,
  )
}

/** The words a failure stands in the list's place with, if it does. */
function failure(title: string): HTMLElement | undefined {
  const found = heading(`Couldn’t load ${title}`)
  return found?.closest<HTMLElement>('.ik-card') ?? undefined
}

function tryAgainIn(block: HTMLElement | undefined): HTMLButtonElement {
  const found = [...(block?.querySelectorAll('button') ?? [])].find(
    (candidate) => candidate.textContent?.trim() === 'Try again',
  )
  if (!found) throw new Error('no Try again button in the failure')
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

  it('says the tokens failed, with a Try again that asks again', async () => {
    failingList('/tokens', 1)
    wrapper = mount(SettingsView, { attachTo: document.body })
    await flushPromises()

    // The tokens' place says so; the invites loaded and show their list.
    const block = failure('API tokens')
    expect(block?.textContent).toContain('temporarily unavailable')
    expect(heading('API tokens')).toBeUndefined()
    expect(heading('Invites')).toBeDefined()
    expect(failure('invites')).toBeUndefined()
    expect(listRequests('/tokens')).toHaveLength(1)

    tryAgainIn(block).click()
    await flushPromises()

    expect(listRequests('/tokens')).toHaveLength(2)
    expect(listRequests('/invites')).toHaveLength(1)
    expect(failure('API tokens')).toBeUndefined()
    expect(heading('API tokens')).toBeDefined()
  })

  it('says the invites failed, with a Try again that asks again', async () => {
    failingList('/invites', 1)
    wrapper = mount(SettingsView, { attachTo: document.body })
    await flushPromises()

    const block = failure('invites')
    expect(block?.textContent).toContain('temporarily unavailable')
    expect(heading('Invites')).toBeUndefined()
    expect(heading('API tokens')).toBeDefined()
    expect(failure('API tokens')).toBeUndefined()
    expect(listRequests('/invites')).toHaveLength(1)

    tryAgainIn(block).click()
    await flushPromises()

    expect(listRequests('/invites')).toHaveLength(2)
    expect(listRequests('/tokens')).toHaveLength(1)
    expect(failure('invites')).toBeUndefined()
    expect(heading('Invites')).toBeDefined()
  })
})
