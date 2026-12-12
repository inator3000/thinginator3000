/**
 * A dashboard write answers with the card it saved, and the page shows that
 * answer: its "Maintenance due" must count from the page's day, as the read
 * did, not from the server's UTC day (east of UTC after midnight). The page's
 * day is the account's zone's (Settings → Account → Preferences), else the
 * browser's.
 */

import { useDateTimePreferences } from '@inator3000/ui-kit/v2'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import { api, setTokensFromResponse } from '../../src/api/client'

const sent: URL[] = []

beforeEach(() => {
  sent.length = 0
  // 22:30 UTC on 20 Nov is 00:30 on 21 Nov in Kyiv, the tests' zone.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-20T22:30:00Z'))
  mocks.fetcher.mockReset()
  mocks.fetcher.mockImplementation(async (input: unknown, init?: RequestInit) => {
    const request = input instanceof Request ? input : new Request(String(input), init)
    sent.push(new URL(request.url))
    return Response.json({ cards: [] })
  })
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
})

afterEach(() => {
  vi.useRealTimers()
  useDateTimePreferences().timeZone.value = null
})

it("sends the browser's day with every write that answers with cards", async () => {
  await api.createDashboardCard('page', {
    query: '',
    aggregate: 'due',
    top_n: 5,
  } as never)
  await api.updateDashboardCard('card', { title: 'Due' })
  await api.duplicateDashboardCard('card')
  await api.saveDashboardLayout('page', { cards: [] })

  expect(sent.map((url) => [url.pathname, url.searchParams.get('today')])).toEqual([
    ['/api/dashboards/page/cards', '2026-11-21'],
    ['/api/dashboard-cards/card', '2026-11-21'],
    ['/api/dashboard-cards/card/duplicate', '2026-11-21'],
    ['/api/dashboards/page/layout', '2026-11-21'],
  ])
})

it("sends the day of the account's zone with every write that answers with cards", async () => {
  // Still 20 Nov in UTC, the zone the account chose.
  useDateTimePreferences().timeZone.value = 'UTC'
  await api.createDashboardCard('page', {
    query: '',
    aggregate: 'due',
    top_n: 5,
  } as never)
  await api.updateDashboardCard('card', { title: 'Due' })
  await api.duplicateDashboardCard('card')
  await api.saveDashboardLayout('page', { cards: [] })

  expect(sent.map((url) => url.searchParams.get('today'))).toEqual([
    '2026-11-20',
    '2026-11-20',
    '2026-11-20',
    '2026-11-20',
  ])
})
