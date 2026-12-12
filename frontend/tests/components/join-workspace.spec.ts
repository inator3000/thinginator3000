// A workspace invite's link, /join/<code>, opened signed in: a dialog over the
// page, "Join Office as editor?". Accept joins and moves the app to Office in
// place (no reload) with a toast; Decline joins nothing; an invite the server
// no longer knows (expired, revoked or used) says so with a single Close. The
// real API client runs; only the network under it is replaced.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher, success: vi.fn(), error: vi.fn() }
})

vi.mock('@inator3000/ui-kit/v2', async (original) => ({
  ...(await original<typeof import('@inator3000/ui-kit/v2')>()),
  useToast: () => ({ success: mocks.success, error: mocks.error }),
}))

import { installModalRoutes, modalRoute } from '@inator3000/ui-kit/v2'
import { setTokensFromResponse, type User } from '../../src/api/client'
import JoinWorkspace from '../../src/components/JoinWorkspace.vue'
import { useAuthStore } from '../../src/stores/auth'

const home = {
  id: '019f71aa-0000-7000-8000-0000000000a1',
  name: 'Home',
  kind: 'personal',
  role: 'owner',
}
const office = {
  id: '019f71aa-0000-7000-8000-0000000000a2',
  name: 'Office',
  kind: 'shared',
  role: 'editor',
}

function user(workspaces: object[]): User {
  return {
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'jordan',
    email: null,
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces,
    default_workspace_id: home.id,
  } as unknown as User
}

const preview = {
  workspace_name: 'Office',
  role: 'editor',
  invited_by: 'sam',
  expires_at: '2026-11-30T00:00:00Z',
  already_member: false,
}

function toRequest([input, init]: unknown[]): Request {
  return input instanceof Request ? input : new Request(String(input), init as RequestInit)
}
const sent = () => mocks.fetcher.mock.calls.map(toRequest)
const path = (request: Request) => new URL(request.url).pathname

function answer(routes: Record<string, () => Response>) {
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = toRequest([input, init])
    const route = routes[`${request.method} ${path(request)}`]
    return route ? route() : new Response(null, { status: 404 })
  })
}

const dialog = () => document.body.querySelector<HTMLElement>('dialog[open]')
const buttons = () =>
  [...(dialog()?.querySelectorAll('.ik-modal-footer button') ?? [])].map((one) =>
    one.textContent?.trim(),
  )
const press = (label: string) =>
  [...(dialog()?.querySelectorAll<HTMLButtonElement>('.ik-modal-footer button') ?? [])]
    .find((one) => one.textContent?.trim() === label)
    ?.click()

let wrapper: ReturnType<typeof mount> | null = null

async function openAt(code: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<p>home</p>' } },
      { path: '/things', component: { template: '<p>things</p>' } },
      modalRoute('/join/:code', { name: 'join', fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push('/things')
  await router.push(`/join/${code}`)
  wrapper = mount(JoinWorkspace, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return router
}

beforeEach(() => {
  document.body.innerHTML = ''
  mocks.fetcher.mockReset()
  setActivePinia(createPinia())
  useAuthStore().applyUser(user([home]))
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.restoreAllMocks()
  sessionStorage.clear()
})

describe('an invite link', () => {
  it('asks "Join Office as editor?" and on Accept joins and switches in place with a toast', async () => {
    const assign = vi.spyOn(window.location, 'assign').mockImplementation(() => undefined)
    answer({
      'GET /api/workspace-invites/abc': () => Response.json(preview),
      'POST /api/workspace-invites/abc/accept': () => Response.json(office),
      'GET /api/auth/me': () => Response.json(user([home, office])),
    })
    const router = await openAt('abc')
    expect(dialog()?.textContent).toContain('Join Office as editor?')
    expect(dialog()?.textContent).toContain('sam invited you to Office.')
    expect(buttons()).toEqual(['Decline', 'Accept'])

    press('Accept')
    await flushPromises()
    expect(
      sent().some(
        (one) => one.method === 'POST' && path(one) === '/api/workspace-invites/abc/accept',
      ),
    ).toBe(true)
    expect(useAuthStore().activeWorkspaceId).toBe(office.id)
    expect(router.currentRoute.value.path).toBe('/')
    expect(mocks.success).toHaveBeenCalledWith('You joined Office')
    expect(assign).not.toHaveBeenCalled()
  })

  it('Decline goes back to the page and joins nothing', async () => {
    answer({ 'GET /api/workspace-invites/abc': () => Response.json(preview) })
    const router = await openAt('abc')
    press('Decline')
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 50))
    expect(router.currentRoute.value.path).toBe('/things')
    expect(sent().some((one) => one.method === 'POST')).toBe(false)
    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
  })

  it('an expired, revoked or used invite says so with a single Close', async () => {
    answer({})
    await openAt('old')
    expect(dialog()?.textContent).toContain('This invite can’t be used')
    expect(dialog()?.textContent).toContain('expired, was revoked or has been used')
    expect(buttons()).toEqual(['Close'])
  })

  it('to a workspace the user is in already offers to open it, and Open moves there', async () => {
    useAuthStore().applyUser(user([home, office]))
    answer({
      'GET /api/workspace-invites/abc': () => Response.json({ ...preview, already_member: true }),
    })
    const router = await openAt('abc')
    expect(dialog()?.textContent).toContain('Already in Office')
    expect(buttons()).toEqual(['Close', 'Open Office'])
    press('Open Office')
    await flushPromises()
    expect(sent().some((one) => one.method === 'POST')).toBe(false)
    expect(useAuthStore().activeWorkspaceId).toBe(office.id)
    expect(router.currentRoute.value.path).toBe('/')
  })

  it('joined but the page under it keeps its edits: no second join, the dialog offers Open', async () => {
    // Another workspace is called Office too: Open goes to the one joined.
    const twin = { ...office, id: '019f71aa-0000-7000-8000-0000000000a9' }
    answer({
      'GET /api/workspace-invites/abc': () => Response.json(preview),
      'POST /api/workspace-invites/abc/accept': () => Response.json(office),
      'GET /api/auth/me': () => Response.json(user([home, twin, office])),
    })
    const router = await openAt('abc')
    // The page's leave question answered "Keep editing".
    let keep = true
    router.beforeEach((to) => !(keep && to.path === '/'))
    press('Accept')
    await flushPromises()
    expect(mocks.success).toHaveBeenCalledWith('You joined Office')
    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
    expect(dialog()?.textContent).toContain('Already in Office')
    expect(buttons()).toEqual(['Close', 'Open Office'])
    keep = false
    press('Open Office')
    await flushPromises()
    const joins = sent().filter((one) => one.method === 'POST')
    expect(joins).toHaveLength(1)
    expect(useAuthStore().activeWorkspaceId).toBe(office.id)
    expect(router.currentRoute.value.path).toBe('/')
  })

  it('stays "Join Office as editor?" while it joins, until it closes', async () => {
    let release: (value: Response) => void = () => undefined
    answer({
      'GET /api/workspace-invites/abc': () => Response.json(preview),
      'POST /api/workspace-invites/abc/accept': () => Response.json(office),
    })
    const fetcher = mocks.fetcher.getMockImplementation()
    mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) =>
      path(toRequest([input, init])) === '/api/auth/me'
        ? new Promise<Response>((resolve) => {
            release = resolve
          })
        : fetcher?.(input, init),
    )
    await openAt('abc')
    press('Accept')
    await flushPromises()
    expect(dialog()?.textContent).toContain('Join Office as editor?')
    release(Response.json(user([home, office])))
    await flushPromises()
    expect(useAuthStore().activeWorkspaceId).toBe(office.id)
  })

  it('joined but the workspaces could not be read again: says so, and Open tries again', async () => {
    let me = () => new Response(null, { status: 500 })
    answer({
      'GET /api/workspace-invites/abc': () => Response.json(preview),
      'POST /api/workspace-invites/abc/accept': () => Response.json(office),
      'GET /api/auth/me': () => me(),
    })
    const router = await openAt('abc')
    press('Accept')
    await flushPromises()
    expect(dialog()?.textContent).toContain('Already in Office')
    expect(dialog()?.textContent).toContain(
      'You joined Office, but your workspaces could not be loaded.',
    )
    expect(mocks.success).not.toHaveBeenCalled()
    // Open while the list still cannot be read: it says so and stays.
    press('Open Office')
    await flushPromises()
    expect(dialog()?.textContent).toContain('Your workspaces could not be loaded. Try again.')
    expect(useAuthStore().activeWorkspaceId).toBe(home.id)
    expect(router.currentRoute.value.path).toBe('/join/abc')
    me = () => Response.json(user([home, office]))
    press('Open Office')
    await flushPromises()
    expect(sent().filter((one) => one.method === 'POST')).toHaveLength(1)
    expect(useAuthStore().activeWorkspaceId).toBe(office.id)
    expect(router.currentRoute.value.path).toBe('/')
  })

  it('going out after a join, its buttons stay busy; the next invite link asks afresh', async () => {
    const garage = { ...office, id: '019f71aa-0000-7000-8000-0000000000a3', name: 'Garage' }
    answer({
      'GET /api/workspace-invites/abc': () => Response.json(preview),
      'POST /api/workspace-invites/abc/accept': () => Response.json(office),
      'GET /api/workspace-invites/def': () =>
        Response.json({ ...preview, workspace_name: 'Garage' }),
      'POST /api/workspace-invites/def/accept': () => Response.json(garage),
      'GET /api/auth/me': () => Response.json(user([home, office, garage])),
    })
    const router = await openAt('abc')
    press('Accept')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/')
    const closing = [
      ...document.body.querySelectorAll<HTMLButtonElement>('dialog .ik-modal-footer button'),
    ]
    expect(closing.length, 'the dialog is still going out').toBeGreaterThan(0)
    expect(closing.every((one) => one.disabled)).toBe(true)

    await router.push('/join/def')
    await flushPromises()
    expect(dialog()?.textContent).toContain('Join Garage as editor?')
    press('Accept')
    await flushPromises()
    expect(
      sent()
        .filter((one) => one.method === 'POST')
        .map(path),
    ).toEqual(['/api/workspace-invites/abc/accept', '/api/workspace-invites/def/accept'])
    expect(useAuthStore().activeWorkspaceId).toBe(garage.id)
  })
})
