// Preferences are a page of their own (/preferences, a sidebar entry beside
// the sections): date format, clock, first day of the week and time zone,
// with room for the application's own rows. Settings keeps the account, the
// workspace, the tokens and the notifications: Settings → Account has no
// date and time rows any more. The address under Settings
// (/settings/preferences) opens the page. The
// app's own router runs; only the network under it is replaced.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { setTokensFromResponse, type User } from '../../src/api/client'
import { router } from '../../src/router'
import { useAuthStore } from '../../src/stores/auth'
import PreferencesView from '../../src/views/PreferencesView.vue'
import { openSettings } from './settings-support'

const ME = {
  id: '019f71aa-0000-7000-8000-000000000001',
  username: 'misaka',
  email: null,
  avatar_url: null,
  locale: 'en',
  is_admin: false,
  workspaces: [
    { id: '019f71aa-0000-7000-8000-0000000000a1', name: 'Home', kind: 'personal', role: 'owner' },
  ],
  default_workspace_id: '019f71aa-0000-7000-8000-0000000000a1',
}

let wrapper: { unmount(): void } | null = null

beforeEach(() => {
  sessionStorage.clear()
  setActivePinia(createPinia())
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    if (new URL(request.url).pathname.endsWith('/auth/me')) return Response.json(ME)
    return Response.json({ detail: 'Not found' }, { status: 404 })
  })
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  document.body.innerHTML = ''
})

const rowLabels = () =>
  [...document.body.querySelectorAll('.ik-settings-row')].map((row) => row.textContent ?? '')

it('is a page of its own at /preferences, titled Preferences', async () => {
  await router.push('/preferences')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/preferences')
  expect(router.currentRoute.value.meta.title).toBe('Preferences')
})

it('opens the page from the address under Settings, /settings/preferences', async () => {
  await router.push('/settings/preferences')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/preferences')
})

it('has the date format, the clock, the first day of the week and the time zone', async () => {
  useAuthStore().applyUser(ME as unknown as User)
  wrapper = mount(PreferencesView, { attachTo: document.body })
  await flushPromises()
  expect(document.body.querySelector('h1')?.textContent?.trim()).toBe('Preferences')
  const rows = rowLabels()
  for (const label of ['Date format', 'Time', 'First day of the week', 'Time zone'])
    expect(rows.some((text) => text.includes(label))).toBe(true)
})

it('leaves Settings → Account without the date and time rows', async () => {
  useAuthStore().applyUser(ME as unknown as User)
  ;({ wrapper } = await openSettings('/settings/account'))
  const rows = rowLabels()
  expect(rows.some((text) => text.includes('Password'))).toBe(true)
  expect(rows.some((text) => text.includes('Date format'))).toBe(false)
  expect(rows.some((text) => text.includes('First day of the week'))).toBe(false)
})
