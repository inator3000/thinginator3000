// Preferences are a section of the Settings dialog (/settings/preferences, in
// its Account group after Account), not a page of the app's sidebar: date
// format, clock, first day of the week and time zone, then the app's own Scan
// group. Settings → Account has no date and time rows. The old address,
// /preferences, opens the section. The app's own router runs; only the
// network under it is replaced.
import { flushPromises } from '@vue/test-utils'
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

it('the old address, /preferences, opens Settings → Preferences', async () => {
  await router.push('/preferences')
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/settings/preferences')
})

it('is a section of Settings, after Account in its Account group', async () => {
  useAuthStore().applyUser(ME as unknown as User)
  ;({ wrapper } = await openSettings('/settings/preferences'))
  const group = [...document.body.querySelectorAll('.ik-settings-dialog__group')].find(
    (one) =>
      one.querySelector('.ik-settings-dialog__group-label')?.textContent?.trim() === 'Account',
  )
  const entries = [...(group?.querySelectorAll<HTMLAnchorElement>('[data-section]') ?? [])]
    .filter((one) => !one.dataset.anchor)
    .map((one) => [one.textContent?.trim(), one.getAttribute('href')])
  expect(entries.slice(0, 2)).toEqual([
    ['Account', '/settings/account'],
    ['Preferences', '/settings/preferences'],
  ])
})

it('has the date format, the clock, the first day of the week and the time zone, then Scan', async () => {
  useAuthStore().applyUser(ME as unknown as User)
  ;({ wrapper } = await openSettings('/settings/preferences'))
  // The section loads as it opens.
  await vi.waitFor(() =>
    expect(rowLabels().some((text) => text.includes('Scanner sound'))).toBe(true),
  )
  const rows = rowLabels()
  for (const label of [
    'Date format',
    'Time',
    'First day of the week',
    'Time zone',
    'Scanner sound',
  ])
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
