// Settings → Admin is an admin's: listed and filled from /api/admin for an
// admin, absent for anyone else, who does not reach /api/admin even by its
// URL. The invite panel follows what the admin allowed (can_create) and shows
// a hashed invite masked with Thinginator's prefix. In Chromium, with the
// kit's stylesheet; the API is answered here.
import '@inator/ui-kit/style/core.css'
import { installModalRoutes, modalRoute } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import App from '../../src/App.vue'
import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'

const home = {
  id: '019f71aa-0000-7000-8000-0000000000a1',
  name: 'Home',
  kind: 'personal',
  role: 'owner',
}
const users = [
  {
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'misaka',
    created: '2026-09-01T10:00:00Z',
    last_seen: '2026-11-13T10:00:00Z',
    is_admin: true,
    disabled: false,
  },
  {
    id: '019f71aa-0000-7000-8000-000000000002',
    username: 'asuka',
    created: '2026-10-02T10:00:00Z',
    last_seen: null,
    is_admin: false,
    disabled: true,
  },
]
const adminSettings = {
  registration_mode: 'invite',
  invite_creators: 'admins',
  invite_default_expires_in: '7d',
  invite_max_expires_in: '30d',
}
const hashedInvite = {
  id: '019f71aa-0000-7000-8000-0000000000c1',
  code: null,
  hint: 'K7Q2',
  note: 'for a friend',
  status: 'unused',
  created: '2026-11-12T10:00:00Z',
  expires: '2026-11-19T10:00:00Z',
  redeemed_at: null,
  redeemed_as: null,
}

let wrapper: ReturnType<typeof mount> | null = null
let requested: string[] = []

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  sessionStorage.clear()
  document.body.innerHTML = ''
})

async function openAt(path: string, { admin }: { admin: boolean }) {
  requested = []
  let demoted = false
  const me = () => ({
    id: users[0]!.id,
    username: 'misaka',
    email: 'misaka@example.test',
    avatar_url: null,
    locale: 'en',
    is_admin: admin && !demoted,
    workspaces: [home],
    default_workspace_id: home.id,
  })
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href)
    const method = ((input instanceof Request ? input.method : init?.method) ?? 'GET').toUpperCase()
    requested.push(method === 'GET' ? url.pathname : `${method} ${url.pathname}`)
    if (method === 'PATCH' && url.pathname === `/api/admin/users/${users[0]!.id}`) {
      demoted = true
      return Response.json({ ...users[0]!, is_admin: false })
    }
    if (method === 'POST' && url.pathname === `/api/admin/users/${users[1]!.id}/enable`) {
      return Response.json({ ...users[1]!, disabled: false })
    }
    if (url.pathname === '/api/auth/me') return Response.json(me())
    if (url.pathname === '/api/admin/users') return Response.json(users)
    if (url.pathname === '/api/admin/settings') return Response.json(adminSettings)
    if (url.pathname === '/api/invites') return Response.json([hashedInvite])
    if (url.pathname === '/api/invites/settings') {
      return Response.json({ can_create: admin, default_expires_in: '7d', max_expires_in: '30d' })
    }
    if (url.pathname === '/api/tokens') return Response.json([])
    return new Response(null, { status: 404 })
  })
  setActivePinia(createPinia())
  useAuthStore().applyUser(me() as unknown as User)
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  const pageView = { render: () => h('p', { id: 'the-page' }, 'the things page') }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: pageView },
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push(path)
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await settle()
  return router
}

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
}
const dialog = () => document.querySelector<HTMLDialogElement>('dialog.ik-settings-dialog[open]')
const navLabels = () =>
  [
    ...(dialog()?.querySelectorAll('.ik-settings-dialog__nav .ik-settings-dialog__label') ?? []),
  ].map((one) => one.textContent?.trim())

describe('Settings → Admin', () => {
  it('lists the accounts and the registration settings for an admin', async () => {
    await page.viewport(1280, 800)
    await openAt('/settings/admin', { admin: true })

    expect(navLabels()).toEqual(['Account', 'Workspaces', 'API tokens', 'Invites', 'Admin'])
    const rows = [...document.querySelectorAll<HTMLElement>('[data-admin-user]')]
    expect(rows.map((row) => row.dataset.adminUser)).toEqual(['misaka', 'asuka'])
    expect(rows[0]!.textContent).toContain('you')
    expect(rows[1]!.textContent).toContain('disabled')
    const selects = [...dialog()!.querySelectorAll<HTMLSelectElement>('select')]
    expect(selects.map((select) => select.selectedOptions[0]?.textContent?.trim())).toEqual([
      'Invite only',
      'Admins only',
      '7 days',
    ])
  })

  it('an admin who removes their own admin role lands on Account, and Admin is gone', async () => {
    await page.viewport(1280, 800)
    const router = await openAt('/settings/admin', { admin: true })
    const own = document.querySelector<HTMLElement>('[data-admin-user="misaka"]')!
    own.querySelector<HTMLElement>('.ik-action-menu__trigger')!.click()
    await settle()
    const item = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
      (one) => one.textContent?.trim() === 'Remove admin',
    )
    expect(item, 'Remove admin on your own row').toBeTruthy()
    item!.click()
    await settle()
    const question = document.querySelector<HTMLDialogElement>('dialog.ik-confirm[open]')
    expect(question?.textContent).toMatch(/your own admin role/)
    ;[...question!.querySelectorAll<HTMLButtonElement>('button')]
      .find((one) => one.textContent?.trim() === 'Remove admin')!
      .click()
    await settle()

    expect(requested).toContain(`PATCH /api/admin/users/${users[0]!.id}`)
    expect(router.currentRoute.value.path).toBe('/settings/account')
    expect(navLabels()).not.toContain('Admin')
    expect(useAuthStore().user?.is_admin).toBe(false)
  })

  it('a change to another account, not an admin, keeps the admin on Admin', async () => {
    await page.viewport(1280, 800)
    const router = await openAt('/settings/admin', { admin: true })
    const other = document.querySelector<HTMLElement>('[data-admin-user="asuka"]')!
    other.querySelector<HTMLElement>('.ik-action-menu__trigger')!.click()
    await settle()
    const item = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
      (one) => one.textContent?.trim() === 'Enable',
    )
    expect(item, 'Enable on a disabled account').toBeTruthy()
    item!.click()
    await settle()

    expect(requested).toContain(`POST /api/admin/users/${users[1]!.id}/enable`)
    expect(router.currentRoute.value.path).toBe('/settings/admin')
    expect(navLabels()).toContain('Admin')
  })

  it('is neither listed nor fetched for anyone else, even at its URL', async () => {
    await page.viewport(1280, 800)
    await openAt('/settings/admin', { admin: false })

    expect(navLabels()).not.toContain('Admin')
    expect(document.querySelector('[data-admin-user]')).toBeNull()
    expect(requested.filter((path) => path.startsWith('/api/admin'))).toEqual([])
  })
})

describe('Settings → Invites', () => {
  it('shows a hashed invite masked, and New invite only where the admin allows it', async () => {
    await page.viewport(390, 844)
    await openAt('/settings/invites', { admin: false })
    const row = document.querySelector<HTMLElement>(`[data-invite-id="${hashedInvite.id}"]`)
    expect(row?.textContent).toContain('THING-••••-••••-K7Q2')
    expect(
      [...dialog()!.querySelectorAll('button')].some((one) =>
        /new invite/i.test(one.textContent ?? ''),
      ),
    ).toBe(false)
    wrapper?.unmount()
    document.body.innerHTML = ''

    await openAt('/settings/invites', { admin: true })
    expect(
      [...dialog()!.querySelectorAll('button')].some((one) =>
        /new invite/i.test(one.textContent ?? ''),
      ),
    ).toBe(true)
  })
})
