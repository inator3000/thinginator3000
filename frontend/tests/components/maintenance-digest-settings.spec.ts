// Settings → Account: the daily maintenance digest is off until the account
// turns it on; turning it on saves the browser's time zone and 09:00, and the
// time and zone it then shows save what is picked. A server that sends no
// Web Push says so and cannot turn it on.
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { ComboBox, Select } from '@inator/ui-kit/v2'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  maintenanceDigest: vi.fn(),
  saveMaintenanceDigest: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { timeZoneChoices } from '../../src/lib/maintenanceDigest'
import MaintenanceDigestRows from '../../src/views/settings/MaintenanceDigestRows.vue'

const OFF = { enabled: false, send_at: '09:00:00', time_zone: 'Europe/Kyiv', push_available: true }
let wrapper: VueWrapper | null = null

beforeEach(() => {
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
})

async function open() {
  wrapper = mount(MaintenanceDigestRows, { attachTo: document.body })
  await flushPromises()
  return wrapper
}

// The switch its label names, as a screen reader and a click on the name find it.
function digestSwitch(): HTMLElement {
  const label = [...document.body.querySelectorAll('label')].find(
    (el) => el.textContent?.trim() === 'Daily maintenance digest',
  )
  const found = label?.htmlFor ? document.getElementById(label.htmlFor) : null
  if (found?.getAttribute('role') !== 'switch') throw new Error('no digest switch')
  return found
}

it('is off until turned on, and shows no time or zone while off', async () => {
  await open()
  expect(digestSwitch().getAttribute('aria-checked')).toBe('false')
  expect(document.body.textContent).not.toContain('Digest time')
  expect(document.body.textContent).not.toContain('Time zone')
})

it('turning it on saves the browser’s zone and 09:00', async () => {
  await open()
  digestSwitch().click()
  await flushPromises()
  expect(api.saveMaintenanceDigest).toHaveBeenCalledWith({
    enabled: true,
    send_at: '09:00',
    time_zone: 'America/New_York',
  })
  expect(document.body.textContent).toContain('Digest time')
  expect(wrapper?.findComponent(ComboBox).props('modelValue')).toBe('America/New_York')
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

it('turning it off keeps the time and zone it had', async () => {
  api.maintenanceDigest.mockResolvedValue({
    ...OFF,
    enabled: true,
    send_at: '18:30:00',
    time_zone: 'Asia/Tokyo',
  })
  await open()
  digestSwitch().click()
  await flushPromises()
  expect(api.saveMaintenanceDigest).toHaveBeenCalledWith({
    enabled: false,
    send_at: '18:30',
    time_zone: 'Asia/Tokyo',
  })
})

it('a server without Web Push says so and cannot turn it on', async () => {
  api.maintenanceDigest.mockResolvedValue({ ...OFF, push_available: false })
  await open()
  const note = document.getElementById(digestSwitch().getAttribute('aria-describedby') ?? '')
  expect(note?.textContent?.trim()).toBe('This server does not send notifications.')
  expect(document.body.textContent).not.toContain('Notifications on this device')
  digestSwitch().click()
  await flushPromises()
  expect(api.saveMaintenanceDigest).not.toHaveBeenCalled()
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
