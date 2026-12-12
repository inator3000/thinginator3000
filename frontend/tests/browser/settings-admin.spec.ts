// Settings → Instance (Users, Registration) is an admin's: listed and filled
// from /api/admin for an admin, absent for anyone else, who does not reach
// /api/admin even by its URL. Invites follow what the admin allowed
// (can_create) and show a hashed invite masked with Thinginator's prefix. In
// Chromium, with the kit's stylesheet; the API is answered here.
import '@inator3000/ui-kit/style/core.css'
import { installModalRoutes, modalRoute } from '@inator3000/ui-kit/v2'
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
    username: 'jordan',
    created: '2026-09-01T10:00:00Z',
    last_seen: '2026-11-13T10:00:00Z',
    is_admin: true,
    disabled: false,
    can_disable: false,
    can_delete: false,
    can_change_admin: false,
    can_reset_password: true,
    reasons: {
      disable: 'That’s you: another admin can do this',
      change_admin: 'That’s you: another admin can do this',
    },
  },
  {
    id: '019f71aa-0000-7000-8000-000000000002',
    username: 'casey',
    created: '2026-10-02T10:00:00Z',
    last_seen: null,
    is_admin: false,
    disabled: true,
    can_disable: true,
    can_delete: false,
    can_change_admin: true,
    can_reset_password: false,
    reasons: { reset_password: 'Enable the account first' },
  },
]
const adminSettings = {
  registration_mode: 'invite',
  invite_creators: 'admins',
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
  const me = () => ({
    id: users[0]!.id,
    username: 'jordan',
    email: 'jordan@example.test',
    avatar_url: null,
    locale: 'en',
    is_admin: admin,
    workspaces: [home],
    default_workspace_id: home.id,
  })
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href)
    const method = ((input instanceof Request ? input.method : init?.method) ?? 'GET').toUpperCase()
    requested.push(method === 'GET' ? url.pathname : `${method} ${url.pathname}`)
    if (url.pathname === '/api/auth/me') return Response.json(me())
    if (url.pathname === '/api/admin/users') return Response.json(users)
    if (url.pathname === '/api/admin/settings') return Response.json(adminSettings)
    if (url.pathname === '/api/invites') return Response.json([hashedInvite])
    if (url.pathname === '/api/invites/settings') {
      return Response.json({ can_create: admin })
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

const groupLabels = () =>
  [...(dialog()?.querySelectorAll('.ik-settings-dialog__group-label') ?? [])].map((one) =>
    one.textContent?.trim(),
  )

describe('Settings → Instance', () => {
  it('is an admin’s: Users from /api/admin/users and Registration from /api/admin/settings', async () => {
    await page.viewport(1280, 800)
    const router = await openAt('/settings/users', { admin: true })

    expect(groupLabels()).toEqual(['Account', 'Security', 'Workspace', 'Instance'])
    expect(navLabels().slice(-2)).toEqual(['Users', 'Registration'])
    const table = dialog()!.querySelector('.ik-settings-users table')
    expect(table?.textContent).toContain('jordan')
    expect(requested).toContain('/api/admin/users')

    await router.push('/settings/registration')
    await settle()
    const selects = [...dialog()!.querySelectorAll<HTMLSelectElement>('select')]
    expect(selects.map((select) => select.selectedOptions[0]?.textContent?.trim())).toEqual([
      'Invite only',
      'Admins only',
    ])
  })

  it('Users: All / Admins / Disabled, a Role column, and each ⋮ holds every action, the refused ones off with their reason', async () => {
    await page.viewport(1280, 800)
    await openAt('/settings/users', { admin: true })

    const filters = [...dialog()!.querySelectorAll('.ik-settings-users .ik-segments__option')].map(
      (one) => one.getAttribute('aria-label'),
    )
    expect(filters).toEqual(['All, 2', 'Admins, 1', 'Disabled, 1'])
    const heads = [...dialog()!.querySelectorAll('.ik-settings-users thead th')].map((one) =>
      one.textContent?.trim(),
    )
    expect(heads.slice(0, 2)).toEqual(['Name', 'Role'])

    const menuOf = async (id: string) => {
      const trigger = document.querySelector<HTMLElement>(
        `[data-row-id="${id}"] .ik-action-menu__trigger`,
      )!
      trigger.click()
      await settle()
      const items = [
        ...document.querySelectorAll(`[data-row-id="${id}"] .ik-action-menu [role="menuitem"]`),
      ]
      // [label, null when it can be chosen, else the reason shown under it]
      const rows = items.map((item) => {
        const reason = item.querySelector('.ik-action-menu__reason')?.textContent?.trim()
        const label = item.querySelector('.ik-action-menu__label')?.textContent?.trim() ?? ''
        const off = item.matches(':disabled')
        return [reason ? label.slice(0, -reason.length) : label, off ? (reason ?? 'off') : null]
      })
      trigger.click()
      await settle()
      return rows
    }
    // Your own row: the server's reasons, and no reset code even though the row allows one.
    expect(await menuOf(users[0].id)).toEqual([
      ['Remove admin', 'That’s you: another admin can do this'],
      ['Reset password', 'Your own password: change it under Account → Change password'],
      ['Disable', 'That’s you: another admin can do this'],
    ])
    // A disabled account: what the server allows is on, its reset code off with the reason.
    expect(await menuOf(users[1].id)).toEqual([
      ['Make admin', null],
      ['Reset password', 'Enable the account first'],
      ['Enable', null],
    ])
  })

  it('is neither listed nor fetched for anyone else, even at its URL', async () => {
    await page.viewport(1280, 800)
    await openAt('/settings/users', { admin: false })

    expect(groupLabels()).not.toContain('Instance')
    expect(navLabels()).not.toContain('Users')
    expect(navLabels()).not.toContain('Registration')
    expect(dialog()?.querySelector('.ik-settings-users')).toBeNull()
    expect(requested.filter((path) => path.startsWith('/api/admin'))).toEqual([])
  })
})

describe('Settings → Invites', () => {
  it('shows a hashed invite masked, and New invite only where the admin allows it', async () => {
    await page.viewport(390, 844)
    await openAt('/settings/invites', { admin: false })
    const row = document.querySelector<HTMLElement>(`[data-row-id="${hashedInvite.id}"]`)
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
