import { flushPromises, type mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

// Notifications are a Settings page of their own, in the Account group right
// after Account: the device's notifications and the daily digest live there,
// Account keeps the profile and the sign-in, and the search finds the page by
// what it holds. The real API client runs; only the network under it is
// replaced.
const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { setTokensFromResponse, type User } from '../../src/api/client'
import { useAuthStore } from '../../src/stores/auth'
import { openSettings } from './settings-support'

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
const DIGEST = {
  enabled: true,
  push_available: false,
  send_at: '09:00:00',
  time_zone: 'Europe/Kyiv',
}
const PREFS = {
  events: [
    {
      key: 'maintenance.due',
      label: 'Maintenance due',
      description: '',
      channels: { inbox: true, push: false },
    },
    {
      key: 'maintenance.digest',
      label: 'Daily maintenance digest',
      description: '',
      channels: { inbox: false, push: true },
    },
  ],
  channels: [
    { key: 'inbox', label: 'In app', available: true },
    { key: 'push', label: 'Push', available: false },
  ],
  quiet_hours: { from: null, to: null, time_zone: 'Europe/Kyiv' },
}

function path(input: unknown): string {
  const url = input instanceof Request ? input.url : String(input)
  return new URL(url, 'https://thing.example.test').pathname
}
const digestRequests = () =>
  mocks.fetcher.mock.calls.filter(([input]) => path(input).endsWith('/account/maintenance-digest'))

/** The Settings nav's entries, by their names, in their order. */
function navEntries(): string[] {
  const nav = document.body.querySelector('dialog[open] nav')
  return [...(nav?.querySelectorAll('li') ?? [])].map((one) => one.textContent?.trim() ?? '')
}

async function search(query: string) {
  const input = document.body.querySelector<HTMLInputElement>(
    'dialog[open] input[type="search"], dialog[open] input[aria-label="Search settings"]',
  )
  if (!input) throw new Error('no settings search')
  input.value = query
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('Settings → Notifications', () => {
  let wrapper: ReturnType<typeof mount> | null = null

  beforeEach(() => {
    document.body.innerHTML = ''
    mocks.fetcher.mockReset()
    mocks.fetcher.mockImplementation(async (input: unknown) =>
      path(input).endsWith('/account/maintenance-digest')
        ? Response.json(DIGEST)
        : path(input).includes('/notifications/preferences')
          ? Response.json(PREFS)
          : path(input).includes('/notifications')
            ? Response.json({ unread: 0, items: [], next_cursor: null })
            : Response.json([]),
    )
    setActivePinia(createPinia())
    useAuthStore().applyUser(misaka)
    setTokensFromResponse({ access_token: 'this-tab-access-token' })
  })

  afterEach(() => {
    wrapper?.unmount()
    wrapper = null
  })

  it('is listed right after Account and holds the events, the digest, its time and zone', async () => {
    ;({ wrapper } = await openSettings('/settings/notifications'))
    const entries = navEntries()
    expect(entries[entries.indexOf('Account') + 1]).toBe('Notifications')
    const text = document.body.querySelector('dialog[open]')?.textContent ?? ''
    expect(text).toContain('Maintenance due')
    expect(text).toContain('Daily maintenance digest')
    expect(text).toContain("Time of the day's notices")
    expect(text).toContain('Time zone')
  })

  it('leaves Account with the profile and the sign-in, without asking for the digest', async () => {
    ;({ wrapper } = await openSettings('/settings/account'))
    const text = document.body.querySelector('dialog[open]')?.textContent ?? ''
    expect(text).toContain('Change password')
    expect(text).not.toContain('Daily maintenance digest')
    expect(digestRequests()).toHaveLength(0)
  })

  for (const query of ['notifications', 'digest', 'push', 'time zone']) {
    it(`is found by “${query}”`, async () => {
      ;({ wrapper } = await openSettings('/settings/account'))
      await search(query)
      expect(navEntries()).toContain('Notifications')
    })
  }
})
