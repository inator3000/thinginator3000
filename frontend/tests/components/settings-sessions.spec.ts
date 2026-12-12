import { flushPromises, mount } from '@vue/test-utils'
import { installModalRoutes, modalRoute } from '@inator3000/ui-kit/v2'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

// Settings → Security → Sessions over the app's own API client: the real
// client runs, only the network under it is replaced.
const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import App from '../../src/App.vue'
import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'

const jordan: User = {
  id: '019f71aa-0000-7000-8000-000000000001',
  username: 'jordan',
  email: 'jordan@example.test',
  avatar_url: null,
  locale: 'en',
  is_admin: false,
  workspaces: [],
  default_workspace_id: null,
}

const minutesAgo = (minutes: number) => new Date(Date.now() - minutes * 60_000).toISOString()
const LAPTOP = {
  id: '019f71aa-0000-7000-8000-00000000aaaa',
  current: true,
  created_at: minutesAgo(60 * 24 * 3),
  last_active_at: minutesAgo(1),
  expires_at: minutesAgo(-60 * 24 * 27),
  ip_address: '203.0.113.7',
  user_agent: 'Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0',
  browser: 'Firefox',
  os: 'Linux',
  device: 'desktop',
}
const PHONE = {
  ...LAPTOP,
  id: '019f71aa-0000-7000-8000-00000000bbbb',
  current: false,
  last_active_at: minutesAgo(60 * 5),
  ip_address: '198.51.100.4',
  browser: 'Safari',
  os: 'iOS',
  device: 'mobile',
}

function endpoint(input: unknown): string {
  const url = input instanceof Request ? input.url : String(input)
  return url.replace(/^.*\/api/, '')
}

function sent(): string[] {
  return mocks.fetcher.mock.calls.map(
    ([input, init]) =>
      `${(init?.method ?? (input instanceof Request ? input.method : 'GET')).toUpperCase()} ${endpoint(input)}`,
  )
}

async function openAt(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<p>page</p>' } },
      { path: '/login', component: { template: '<p>sign in</p>' } },
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push(path)
  const wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

function rows(): HTMLElement[] {
  return [...document.body.querySelectorAll<HTMLElement>('.ik-settings-sessions .ik-settings-row')]
}

function button(label: string, scope: ParentNode = document.body): HTMLButtonElement {
  const found = [...scope.querySelectorAll('button')].find(
    (candidate) => candidate.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no ${label} button`)
  return found
}

describe('Settings → Security → Sessions', () => {
  let wrapper: ReturnType<typeof mount> | null = null

  beforeEach(() => {
    document.body.innerHTML = ''
    mocks.fetcher.mockReset()
    mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
      const path = endpoint(input)
      if (path === '/auth/sessions') return Response.json([PHONE, LAPTOP])
      if (path.startsWith('/auth/sessions/') && init?.method === 'DELETE')
        return Response.json({ ok: true })
      if (path === '/auth/logout') return Response.json({ ok: true })
      return Response.json([])
    })
    setActivePinia(createPinia())
    useAuthStore().applyUser(jordan)
    setTokensFromResponse({ access_token: 'this-tab-access-token' })
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
  })

  it('is a page of the Security group listing where the account is signed in, this device first', async () => {
    ;({ wrapper } = await openAt('/settings/sessions'))

    const nav = document.body.textContent ?? ''
    expect(nav).toContain('Security')
    await vi.waitFor(() => expect(rows()).toHaveLength(2))
    const [first, second] = rows()
    expect(first?.textContent).toContain('Firefox on Linux')
    expect(first?.textContent).toContain('This device')
    expect(second?.textContent).toContain('Safari on iOS')
    expect(second?.textContent).toContain('198.51.100.4')
    expect(sent()).toContain('GET /auth/sessions')
  })

  it('says how each session signed in: the single sign-on provider by name, Password, nothing when unknown', async () => {
    mocks.fetcher.mockImplementation(async (input: unknown) =>
      endpoint(input) === '/auth/sessions'
        ? Response.json([
            { ...LAPTOP, auth_method: 'sso', auth_provider: 'Authentik' },
            { ...PHONE, auth_method: 'password', auth_provider: null },
            // Signed in before the server recorded it.
            {
              ...PHONE,
              id: '019f71aa-0000-7000-8000-00000000cccc',
              browser: 'Chrome',
              os: 'Android',
            },
          ])
        : Response.json([]),
    )
    ;({ wrapper } = await openAt('/settings/sessions'))
    await vi.waitFor(() => expect(rows()).toHaveLength(3))

    const row = (device: string) => rows().find((one) => one.textContent?.includes(device))
    expect(row('Firefox on Linux')?.textContent).toContain('Authentik')
    expect(row('Safari on iOS')?.textContent).toContain('Password')
    const older = row('Chrome on Android')?.textContent ?? ''
    expect(older).not.toMatch(/Password|SSO|Authentik|Unknown/)
  })

  it('signing this device out asks, then signs the app out and goes to the sign-in page', async () => {
    let router: Awaited<ReturnType<typeof openAt>>['router']
    ;({ wrapper, router } = await openAt('/settings/sessions'))
    await vi.waitFor(() => expect(rows()).toHaveLength(2))

    const thisDevice = rows().find((row) => row.textContent?.includes('This device'))
    button('Sign out', thisDevice).click()
    await flushPromises()
    const question = await vi.waitFor(() => {
      const asked = [...document.body.querySelectorAll<HTMLElement>('dialog[open]')].find(
        (dialog) => dialog.textContent?.includes('Sign out of this device?'),
      )
      if (!asked) throw new Error('nothing asks before signing this device out')
      return asked
    })
    button('Sign out', question).click()
    await flushPromises()

    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/login'))
    expect(sent()).toContain(`DELETE /auth/sessions/${LAPTOP.id}`)
    expect(useAuthStore().isAuthenticated).toBe(false)
  })
})
