// Settings → Notifications: every event with a box per channel the server
// delivers (the digest's Push box is the old digest switch), and the time and
// zone of the day's maintenance notices, which save what is picked without
// undoing a box ticked meanwhile. A server that sends no Web Push says so; one
// that does lists the user's devices from its /push/devices route.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { ComboBox, Select } from '@inator/ui-kit/v2'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  maintenanceDigest: vi.fn(),
  saveMaintenanceDigest: vi.fn(),
}))
// backend-kit's /notifications routes, as the kit's preferences call them.
const transport = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api }, transport }
})

import { timeZoneChoices } from '../../src/lib/maintenanceDigest'
import NotificationSettings from '../../src/views/settings/NotificationSettings.vue'

const OFF = { enabled: false, send_at: '09:00:00', time_zone: 'Europe/Kyiv', push_available: true }
let wrapper: VueWrapper | null = null
let devices: unknown[] = []

beforeEach(() => {
  devices = []
  transport.get.mockImplementation(async (path: string) =>
    path === '/push/devices' ? devices : prefs(false),
  )
  transport.put.mockImplementation(async () => prefs(true))
  api.maintenanceDigest.mockResolvedValue(OFF)
  api.saveMaintenanceDigest.mockImplementation(async (body) => ({ ...body, push_available: true }))
  vi.spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions').mockReturnValue({
    ...new Intl.DateTimeFormat('en').resolvedOptions(),
    timeZone: 'America/New_York',
  })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.restoreAllMocks()
  api.maintenanceDigest.mockReset()
  api.saveMaintenanceDigest.mockReset()
  transport.get.mockReset()
  transport.put.mockReset()
})

async function open() {
  wrapper = mount(NotificationSettings, { attachTo: document.body })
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
    quiet_hours: { from: null, to: null, time_zone: 'Europe/Kyiv' },
  }
}

it('shows every event with its channels, and the time and zone of the day’s notices', async () => {
  await open()
  expect(transport.get).toHaveBeenCalledWith('/notifications/preferences')
  expect(document.body.textContent).toContain('Maintenance due')
  expect(document.body.textContent).toContain('Daily maintenance digest')
  expect(document.body.textContent).toContain("Time of the day's notices")
  expect(wrapper?.findComponent(ComboBox).props('modelValue')).toBe('Europe/Kyiv')
})

it('a picked time and zone are saved, keeping the rest', async () => {
  api.maintenanceDigest.mockResolvedValue({ ...OFF, enabled: true, send_at: '08:30:00' })
  const view = await open()
  view.findComponent(Select).vm.$emit('update:modelValue', '07:00')
  await flushPromises()
  expect(api.saveMaintenanceDigest).toHaveBeenLastCalledWith({
    enabled: true,
    send_at: '07:00',
    time_zone: 'Europe/Kyiv',
  })
  view.findComponent(ComboBox).vm.$emit('update:modelValue', 'Europe/Warsaw')
  await flushPromises()
  expect(api.saveMaintenanceDigest).toHaveBeenLastCalledWith({
    enabled: true,
    send_at: '07:00',
    time_zone: 'Europe/Warsaw',
  })
})

it('a digest turned on in the preferences is not turned off by a later time change', async () => {
  const view = await open()
  // The digest's Push box: the old switch, saved through the preferences.
  api.maintenanceDigest.mockResolvedValue({ ...OFF, enabled: true })
  const push = document.body.querySelector<HTMLInputElement>(
    'input[type="checkbox"][aria-label="Daily maintenance digest via Push"]',
  )
  expect(push).not.toBeNull()
  push?.click()
  await flushPromises()
  expect(transport.put).toHaveBeenCalledWith('/notifications/preferences', {
    events: { 'maintenance.digest': { push: true } },
  })
  view.findComponent(Select).vm.$emit('update:modelValue', '07:00')
  await flushPromises()
  expect(api.saveMaintenanceDigest).toHaveBeenLastCalledWith({
    enabled: true,
    send_at: '07:00',
    time_zone: 'Europe/Kyiv',
  })
})

it('a server without Web Push says so and offers no Push box', async () => {
  api.maintenanceDigest.mockResolvedValue({ ...OFF, push_available: false })
  transport.get.mockResolvedValue({
    ...prefs(false),
    channels: [
      { key: 'inbox', label: 'In app', available: true },
      { key: 'push', label: 'Push', available: false },
    ],
  })
  await open()
  expect(document.body.textContent).toContain('This server does not send notifications.')
  // The App column is there; no Push column, no Push box in any row.
  expect(
    document.body.querySelector('input[aria-label="Daily maintenance digest via App"]'),
  ).not.toBeNull()
  expect(document.body.querySelector('input[aria-label$=" via Push"]')).toBeNull()
  expect(transport.get).not.toHaveBeenCalledWith('/push/devices')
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

it('lists the browser’s zones once each, and the stored one even if the browser lacks it', () => {
  vi.spyOn(Intl, 'supportedValuesOf').mockReturnValue(['Europe/Kiev', 'Europe/Warsaw'])
  expect(timeZoneChoices('Europe/Kiev').map((zone) => zone.value)).toEqual([
    'Europe/Kiev',
    'Europe/Warsaw',
  ])
  expect(timeZoneChoices('Asia/Tokyo').map((zone) => zone.value)).toContain('Asia/Tokyo')
  vi.spyOn(Intl, 'supportedValuesOf').mockImplementation(() => {
    throw new Error('no zones')
  })
  expect(timeZoneChoices().map((zone) => zone.value)).toEqual(['Europe/Kyiv'])
})
