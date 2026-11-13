// Settings is a dialog over the page the user is on: opened from the account
// menu's "Manage workspaces" it stands over the open page (which stays), a
// workspace's screen is a URL under it, Tab stays inside, and Escape goes back
// to the page. On a phone it is a sheet over the whole screen with the
// sections as a list, a section's screen with one way back. In Chromium, with
// the kit's stylesheet; the API is answered here.
import '@inator/ui-kit/style/core.css'
import { installModalRoutes, modalRoute } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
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
const office = {
  id: '019f71aa-0000-7000-8000-0000000000a2',
  name: 'Office',
  kind: 'shared',
  role: 'owner',
}

const officeDetail = {
  ...office,
  default_currency: 'EUR',
  created_at: '2026-10-01T10:00:00Z',
  contents: { things: 37, places: 4, classes: 3, photos: 12, documents: 1, file_bytes: 0 },
  members: [
    {
      user_id: '019f71aa-0000-7000-8000-000000000001',
      username: 'misaka',
      role: 'owner',
      joined_at: '2026-10-01T10:00:00Z',
      you: true,
      personal_owner: false,
    },
    {
      user_id: '019f71aa-0000-7000-8000-000000000002',
      username: 'asuka',
      role: 'editor',
      joined_at: '2026-10-02T10:00:00Z',
      you: false,
      personal_owner: false,
    },
  ],
  invites: [],
  leave_blocked: 'last_owner',
  delete_blocked: null,
}

let wrapper: ReturnType<typeof mount> | null = null

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  sessionStorage.clear()
  document.body.innerHTML = ''
})

async function openAt(path: string) {
  mocks.fetcher.mockImplementation(async (input: unknown) => {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href)
    if (url.pathname === `/api/workspaces/${office.id}`) return Response.json(officeDetail)
    if (url.pathname === '/api/tokens' || url.pathname === '/api/invites') return Response.json([])
    return new Response(null, { status: 404 })
  })
  setActivePinia(createPinia())
  useAuthStore().applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'misaka',
    email: 'misaka@example.test',
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [home, office],
    default_workspace_id: home.id,
  } as unknown as User)
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  const pageView = { render: () => h('p', { id: 'the-page' }, 'the things page') }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: pageView },
      { path: '/things', component: pageView },
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push(path)
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return router
}

const settings = () => document.querySelector<HTMLDialogElement>('dialog.ik-settings-dialog[open]')
const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
}

function byText(selector: string, text: string, scope: ParentNode = document): HTMLElement {
  const found = [...scope.querySelectorAll<HTMLElement>(selector)].find(
    (one) => one.textContent?.trim() === text,
  )
  if (!found) throw new Error(`no ${selector} "${text}"`)
  return found
}

describe('Settings on a desktop', () => {
  it('opens over the page from Manage workspaces, a workspace a URL under it, Escape back to the page', async () => {
    await page.viewport(1280, 800)
    const router = await openAt('/things')
    document.querySelector<HTMLElement>('[aria-haspopup="menu"][aria-expanded]')?.click()
    await settle()
    byText('[role="menuitem"]', 'Manage workspaces').click()
    await settle()

    expect(router.currentRoute.value.path).toBe('/settings/workspaces')
    const dialog = settings()
    if (!dialog) throw new Error('Settings did not open')
    // The page stays under the dialog, and the dialog is a card inside the window.
    expect(document.getElementById('the-page')?.textContent).toBe('the things page')
    const box = dialog.querySelector('.ik-settings-dialog__panel')!.getBoundingClientRect()
    expect(box.width).toBeLessThan(1280)
    expect(box.left).toBeGreaterThan(0)
    const current = dialog.querySelector('.ik-settings-dialog__nav [aria-current="page"]')
    expect(current?.textContent?.trim()).toBe('Workspaces')
    expect(
      [...dialog.querySelectorAll('.ik-settings-dialog__nav .ik-settings-dialog__label')].map(
        (one) => one.textContent?.trim(),
      ),
    ).toEqual(['Account', 'Workspaces', 'API tokens', 'Invites'])

    dialog.querySelector<HTMLElement>('a[aria-label="Manage Office"]')?.click()
    await settle()
    expect(router.currentRoute.value.path).toBe(`/settings/workspaces/${office.id}`)
    expect(dialog.querySelector('.ik-settings-dialog__heading')?.textContent).toContain('Office')
    expect(dialog.textContent).toContain('asuka')
    expect(dialog.textContent).toContain('37 things · 4 places · 3 classes')

    // Tab never reaches the page under the dialog: it goes round the dialog's
    // controls (past the last one the browser's own chrome, here the body).
    const visited = new Set<Element>()
    for (let i = 0; i < 40; i += 1) {
      await userEvent.keyboard('{Tab}')
      const active = document.activeElement
      if (active && active !== document.body) {
        expect(dialog.contains(active)).toBe(true)
        visited.add(active)
      }
    }
    expect(visited.size).toBeGreaterThan(5)

    await userEvent.keyboard('{Escape}')
    await settle()
    expect(router.currentRoute.value.path).toBe('/things')
    expect(settings()).toBeNull()
    expect(document.getElementById('the-page')).not.toBeNull()
  })
})

describe('Settings on a phone', () => {
  it('is a sheet over the whole screen: the sections, a section, and back to them', async () => {
    await page.viewport(390, 844)
    const router = await openAt('/settings')
    const dialog = settings()
    if (!dialog) throw new Error('Settings did not open')
    const box = dialog.getBoundingClientRect()
    expect(box.width).toBeGreaterThanOrEqual(389)
    expect(box.left).toBeLessThanOrEqual(1)
    const index = dialog.querySelector('.ik-settings-dialog__index')
    expect(index?.textContent).toContain('Workspaces')

    byText('.ik-settings-dialog__index a', 'Workspaces', dialog).click()
    await settle()
    expect(router.currentRoute.value.path).toBe('/settings/workspaces')
    expect(dialog.textContent).toContain('Your workspaces')

    dialog.querySelector<HTMLElement>('.ik-settings-dialog__back')?.click()
    await settle()
    expect(router.currentRoute.value.path).toBe('/settings')
    expect(dialog.querySelector('.ik-settings-dialog__index')).not.toBeNull()
  })
})
