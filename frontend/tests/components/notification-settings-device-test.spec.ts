// Settings → Notifications on a browser that gets notifications: a test is sent
// from the device list, where every device has Send test, this one included.
// "Notifications on this device" above it offers no test of its own, so the
// page has one Send test per device and no second one for this device.
import { createHash } from 'node:crypto'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  maintenanceDigest: vi.fn(),
  saveMaintenanceDigest: vi.fn(),
}))
const transport = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), put: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api }, transport }
})

import NotificationSettings from '../../src/views/settings/NotificationSettings.vue'

const SERVER_KEY = new Uint8Array(65).map((_, index) => (index === 0 ? 4 : index))
const ENDPOINT = 'https://fcm.googleapis.com/fcm/send/this-browser'
const sha256 = (text: string) => createHash('sha256').update(text).digest('hex')
const DEVICES = [
  {
    id: 'kitchen',
    name: 'Kitchen laptop',
    created_at: '2026-11-21T08:00:00Z',
    last_sent_at: null,
    endpoint_sha256: 'e'.repeat(64),
  },
  {
    id: 'phone',
    name: 'Chrome · Android',
    created_at: '2026-11-20T08:00:00Z',
    last_sent_at: '2026-11-24T08:00:00Z',
    endpoint_sha256: sha256(ENDPOINT),
  },
]

// This browser: notifications allowed and already subscribed with the server's key.
const subscription = {
  endpoint: ENDPOINT,
  options: { applicationServerKey: SERVER_KEY.buffer, userVisibleOnly: true },
  toJSON: () => ({
    endpoint: ENDPOINT,
    expirationTime: null,
    keys: { p256dh: 'BPublic', auth: 'secret' },
  }),
  unsubscribe: async () => true,
}
const registration = {
  pushManager: {
    getSubscription: async () => subscription,
    subscribe: async () => subscription,
  },
}

let wrapper: VueWrapper | null = null

beforeEach(() => {
  vi.stubGlobal('Notification', { permission: 'granted', requestPermission: async () => 'granted' })
  vi.stubGlobal('PushManager', function PushManager() {})
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: {
      register: async () => registration,
      ready: Promise.resolve(registration),
      addEventListener: () => undefined,
    },
  })
  api.maintenanceDigest.mockResolvedValue({
    enabled: false,
    send_at: '09:00:00',
    time_zone: 'Europe/Kyiv',
    push_available: true,
  })
  transport.get.mockImplementation(async (path: string) => {
    if (path === '/push/devices') return DEVICES.map((device) => ({ ...device }))
    if (path === '/push/vapid-public-key')
      return { public_key: Buffer.from(SERVER_KEY).toString('base64url') }
    return {
      events: [],
      channels: [{ key: 'inbox', label: 'In app', available: true }],
      quiet_hours: { from: null, to: null, time_zone: 'Europe/Kyiv' },
    }
  })
  transport.post.mockImplementation(async (path: string) =>
    path.endsWith('/test') ? { delivered: 1, failed: 0 } : undefined,
  )
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'serviceWorker')
  api.maintenanceDigest.mockReset()
  transport.get.mockReset()
  transport.post.mockReset()
})

async function open() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: ['/', '/settings/preferences'].map((path) => ({
      path,
      component: { template: '<p />' },
    })),
  })
  await router.push('/')
  wrapper = mount(NotificationSettings, { attachTo: document.body, global: { plugins: [router] } })
  await vi.waitFor(() => {
    // The switch is on once this browser's subscription is re-sent, and the list has loaded.
    expect(document.body.querySelector<HTMLInputElement>('[role="switch"]')?.checked).toBe(true)
    expect(document.body.textContent).toContain('Kitchen laptop')
  })
  await flushPromises()
}

const testButtons = () =>
  [...document.body.querySelectorAll('button')].filter((button) =>
    /^send (a )?test$/i.test(button.textContent?.trim() ?? ''),
  )

/** The device whose row holds `element`: the nearest ancestor naming one device. */
function deviceOf(element: Element): string | undefined {
  for (let node: Element | null = element; node; node = node.parentElement) {
    const named = DEVICES.filter((device) => node?.textContent?.includes(device.name))
    if (named.length === 1) return named[0].name
    if (named.length > 1) return undefined
  }
  return undefined
}

it('offers one Send test per device and none beside the switch', async () => {
  await open()
  expect(document.body.textContent).toContain('Notifications on this device')
  expect(testButtons().map(deviceOf)).toEqual(['Chrome · Android', 'Kitchen laptop'])
})

it("sends this device's test from its row in the list", async () => {
  await open()
  const own = testButtons().find((button) => deviceOf(button) === 'Chrome · Android')
  own?.click()
  await flushPromises()
  expect(transport.post).toHaveBeenCalledWith('/push/devices/phone/test')
  expect(transport.post).not.toHaveBeenCalledWith('/push/test', expect.anything())
  expect(document.body.textContent).toContain('Sent.')
})
