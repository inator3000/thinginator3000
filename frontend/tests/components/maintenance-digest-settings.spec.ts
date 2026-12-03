// Settings → Notifications: every event with a box per channel the server
// delivers (the digest's Push box is the old digest switch), and the time of
// the day's maintenance notices (the kit's row, under Maintenance, with
// Thinginator's words), which saves only the time picked, so a box ticked
// meanwhile stays. The notices have no zone of their own: one line names
// the account's Preferences zone (the server's) and links to Settings →
// Preferences' Time zone, where it changes. The page lists the user's
// devices from the /push/devices route.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

// backend-kit's /notifications routes, as the kit's preferences call them.
const transport = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, transport }
})

import NotificationSettings from '../../src/views/settings/NotificationSettings.vue'

let wrapper: VueWrapper | null = null
let devices: unknown[] = []
let daily = { send_at: '09:00:00', time_zone: 'Europe/Kyiv' }
let digestPush = false

type Put = { daily?: { send_at: string }; events?: Record<string, { push?: boolean }> }

beforeEach(() => {
  devices = []
  daily = { send_at: '09:00:00', time_zone: 'Europe/Kyiv' }
  digestPush = false
  transport.get.mockImplementation(async (path: string) =>
    path === '/push/devices' ? devices : prefs(digestPush),
  )
  // The server saves only what a PUT names and answers all of it.
  transport.put.mockImplementation(async (_path: string, body: Put) => {
    const push = body.events?.['maintenance.digest']?.push
    if (push !== undefined) digestPush = push
    if (body.daily) daily = { ...daily, send_at: `${body.daily.send_at}:00` }
    return prefs(digestPush)
  })
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockReturnValue({
    ...new Intl.DateTimeFormat('en').resolvedOptions(),
    timeZone: 'America/New_York',
  })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.restoreAllMocks()
  transport.get.mockReset()
  transport.put.mockReset()
})

let router: ReturnType<typeof createRouter>

async function open() {
  router = createRouter({
    history: createMemoryHistory(),
    routes: ['/', '/settings/preferences'].map((path) => ({
      path,
      component: { template: '<p />' },
    })),
  })
  await router.push('/')
  wrapper = mount(NotificationSettings, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

function prefs(digestPush: boolean) {
  return {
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
        channels: { inbox: false, push: digestPush },
      },
    ],
    channels: [
      { key: 'inbox', label: 'In app', available: true },
      { key: 'push', label: 'Push', available: true },
    ],
    quiet_hours: { from: null, to: null, time_zone: daily.time_zone },
    daily,
  }
}

const timeSelect = () =>
  document.body.querySelector<HTMLSelectElement>('select[aria-label="Time of the day\'s notices"]')
const chosen = () => {
  const select = timeSelect()
  return select ? select.options[select.selectedIndex]?.textContent?.trim() : undefined
}
async function pick(label: string) {
  const select = timeSelect()
  const option = [...(select?.options ?? [])].find((one) => one.textContent?.trim() === label)
  if (!select || !option) throw new Error(`no time ${label}`)
  select.value = option.value
  select.dispatchEvent(new Event('change', { bubbles: true }))
  await flushPromises()
}

it('shows every event with its channels, and the time of the day’s notices', async () => {
  await open()
  expect(transport.get).toHaveBeenCalledWith('/notifications/preferences')
  expect(document.body.textContent).toContain('Maintenance due')
  expect(document.body.textContent).toContain('Daily maintenance digest')
  expect(document.body.textContent).toContain("Time of the day's notices")
  expect(document.body.textContent).toContain(
    'Due and overdue entries, and the digest, come at this time.',
  )
  expect(chosen()).toBe('09:00')
})

it('keeps a time picked off the half hours on an older page', async () => {
  daily = { send_at: '07:15:00', time_zone: 'Europe/Kyiv' }
  await open()
  expect(chosen()).toBe('07:15')
})

it('has no Time zone of its own: one line names the Preferences zone and links to its Time zone in Settings', async () => {
  daily = { send_at: '09:00:00', time_zone: 'America/New_York' }
  await open()
  const labels = [...document.body.querySelectorAll('.ik-settings-row')].map((row) =>
    row.querySelector('[class*="label"]')?.textContent?.trim(),
  )
  expect(labels).not.toContain('Time zone')
  expect(document.body.querySelector('[aria-label="Time zone"]')).toBeNull()
  const line = document.body.textContent?.replace(/\s+/g, ' ') ?? ''
  expect(line).toContain('Times in America/New York · change in Preferences')
  const link = timeSelect()
    ?.closest('.ik-settings-row')
    ?.querySelector<HTMLAnchorElement>('.ik-settings-row__description a')
  // A link in the row's hint: the kit draws it as the hint (a quiet link).
  expect(link?.closest('.ik-settings-row__description')).not.toBeNull()
  expect(link?.getAttribute('href')).toBe('/settings/preferences#time-zone')
  link?.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe('/settings/preferences')
  expect(router.currentRoute.value.hash).toBe('#time-zone')
})

it('a picked time is saved, alone and without a zone, and shown as the server kept it', async () => {
  daily = { send_at: '08:30:00', time_zone: 'Europe/Kyiv' }
  await open()
  await pick('07:00')
  expect(transport.put).toHaveBeenLastCalledWith('/notifications/preferences', {
    daily: { send_at: '07:00' },
  })
  expect(chosen()).toBe('07:00')
})

it('a digest turned on in the preferences is not turned off by a later time change', async () => {
  await open()
  // The digest's Push box: the old switch, saved through the preferences.
  const push = () =>
    document.body.querySelector<HTMLInputElement>(
      'input[type="checkbox"][aria-label="Daily maintenance digest via Push"]',
    )
  expect(push()).not.toBeNull()
  push()?.click()
  await flushPromises()
  expect(transport.put).toHaveBeenCalledWith('/notifications/preferences', {
    events: { 'maintenance.digest': { push: true } },
  })
  await pick('07:00')
  expect(transport.put).toHaveBeenLastCalledWith('/notifications/preferences', {
    daily: { send_at: '07:00' },
  })
  expect(push()?.checked).toBe(true)
})

it('lists the devices the server sends to, by name', async () => {
  devices = [
    {
      id: 'a1',
      name: 'Chrome · Android',
      created_at: '2026-11-20T08:00:00Z',
      last_sent_at: '2026-11-24T08:00:00Z',
      endpoint_sha256: 'f'.repeat(64),
    },
    {
      id: 'b2',
      name: 'Kitchen laptop',
      created_at: '2026-11-21T08:00:00Z',
      last_sent_at: null,
      endpoint_sha256: 'e'.repeat(64),
    },
  ]
  await open()
  expect(transport.get).toHaveBeenCalledWith('/push/devices')
  const text = document.body.textContent ?? ''
  expect(text).toContain('Devices')
  expect(text).toContain('Chrome · Android')
  expect(text).toContain('Kitchen laptop')
})
