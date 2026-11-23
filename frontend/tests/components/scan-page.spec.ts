// Scan, over a camera the spec fakes (a stream from getUserMedia, and a
// BarcodeDetector that sees the codes `inView` holds): a Thing's QR code or
// a label number shows its Thing, which Open opens; anything else is
// searched for; What's inside puts a card with the Thing and what is in it
// over its code; without a camera a number typed does what a code would.
// The Things shown are listed under Recent scans, newest first, kept on the
// device for each workspace.
import { ApiError } from '@inator/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  thingByAsset: vi.fn(),
  getThing: vi.fn(),
  listThings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ScanView from '../../src/views/things/ScanView.vue'
import { thing } from './lists-support'

const origin = window.location.origin
let inView: string[] = []
let camera: () => Promise<unknown>
let wrapper: ReturnType<typeof mount> | undefined

class FakeDetector {
  static async getSupportedFormats() {
    return ['qr_code', 'ean_13']
  }
  async detect() {
    return inView.map((rawValue) => ({
      rawValue,
      format: 'qr_code',
      cornerPoints: [
        { x: 10, y: 10 },
        { x: 60, y: 10 },
        { x: 60, y: 60 },
        { x: 10, y: 60 },
      ],
    }))
  }
}
const fakeStream = () => ({
  getTracks: () => [],
  getVideoTracks: () => [{ getSettings: () => ({ deviceId: 'back' }), stop() {} }],
})

beforeEach(() => {
  setActivePinia(createPinia())
  workspaceStore.sync({
    workspaces: [
      { id: '7', name: 'Home', kind: 'personal', role: 'owner' },
      { id: '8', name: 'Office', kind: 'shared', role: 'member' },
    ],
    default_workspace_id: '7',
  } as never)
  inView = []
  camera = async () => fakeStream()
  localStorage.clear()
  vi.stubGlobal('BarcodeDetector', FakeDetector)
  // happy-dom's page is not a secure context; the app's is (HTTPS).
  Object.defineProperty(window, 'isSecureContext', { configurable: true, value: true })
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: {
      getUserMedia: () => camera(),
      enumerateDevices: async () => [{ kind: 'videoinput', deviceId: 'back', label: 'Back' }],
    },
  })
  // happy-dom plays no media: the picture is taken as given.
  Object.defineProperty(HTMLMediaElement.prototype, 'play', {
    configurable: true,
    value: () => Promise.resolve(),
  })
  Object.defineProperty(HTMLMediaElement.prototype, 'srcObject', {
    configurable: true,
    get() {
      return null
    },
    set() {},
  })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  vi.unstubAllGlobals()
  Reflect.deleteProperty(window, 'isSecureContext')
  document.body.innerHTML = ''
})

async function open() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/scan', component: ScanView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push('/scan')
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router] }, attachTo: document.body },
  )
  await flushPromises()
  return router
}
const where = (router: ReturnType<typeof createRouter>) => router.currentRoute.value.fullPath

const scanned = () => document.querySelector<HTMLElement>('[aria-label="Scanned"]')
const button = (root: ParentNode, text: string) =>
  [...root.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text,
  )!
const lookInside = () =>
  (
    [...document.querySelectorAll('[role="radio"]')].find((one) =>
      one.textContent?.includes('What’s inside'),
    ) as HTMLElement
  ).click()
async function typeAndFind(text: string) {
  const input = document.querySelector<HTMLInputElement>(
    'input[aria-label="Label number or text"]',
  )!
  input.value = text
  input.dispatchEvent(new Event('input'))
  await flushPromises()
  input.form!.requestSubmit()
  await flushPromises()
}
const recentCard = () =>
  [...document.querySelectorAll<HTMLElement>('section, .ik-card, [class*="card"]')].find(
    (one) => one.querySelector('h2, h3')?.textContent?.trim() === 'Recent scans',
  )
const recentRows = () => [...(recentCard()?.querySelectorAll<HTMLAnchorElement>('a[href]') ?? [])]
const recentNames = () =>
  recentRows().map((row) => row.querySelector('.t-line')?.textContent?.trim())
const box = () => ({
  ...thing('Box of cables'),
  asset_label: '000-042',
  children_count: 7,
})
const inside = () => ({
  items: ['HDMI cable', 'USB-C cable'].map((name) => thing(name)),
  total: 7,
  has_more: true,
  next_cursor: 'x',
})

describe('Scan, showing what a code leads to', () => {
  it('a Thing’s QR code shows its Thing, and Open opens its label’s page in its workspace', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    const router = await open()
    inView = [`${origin}/a/000-042?workspace=7`]
    await vi.waitFor(() => expect(scanned()?.textContent).toContain('Box of cables'))
    expect(scanned()!.textContent).toContain('000-042')
    expect(scanned()!.textContent).toContain('HDMI cable')
    expect(api.thingByAsset).toHaveBeenCalledWith('42')
    // The camera stays: the page is Scan until Open.
    expect(where(router)).toBe('/scan')
    button(scanned()!, 'Open').click()
    await vi.waitFor(() => expect(where(router)).toBe('/a/000-042?workspace=7'))
  })

  it('a code of a label number alone shows the Thing with that number', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    const router = await open()
    inView = ['000042']
    await vi.waitFor(() => expect(scanned()?.textContent).toContain('Box of cables'))
    button(scanned()!, 'Open').click()
    await vi.waitFor(() => expect(where(router)).toBe('/a/000-042'))
  })

  it('a code it does not know searches the Things for its text', async () => {
    const router = await open()
    inView = ['4006381333931']
    await vi.waitFor(() => expect(where(router)).toBe('/things?q=4006381333931'))
  })

  it('a label no Thing has says so', async () => {
    api.thingByAsset.mockRejectedValue(
      new ApiError(new Response(null, { status: 404 }), 'Thing not found', {}, 'GET'),
    )
    await open()
    inView = ['000077']
    await vi.waitFor(() => expect(scanned()?.textContent).toContain('No thing has this label yet'))
    expect(scanned()!.textContent).toContain('000-077')
  })

  it('Scan another puts the result away; the Thing stays under Recent scans, which opens it', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    const router = await open()
    inView = ['000042']
    await vi.waitFor(() => expect(scanned()).not.toBeNull())
    button(scanned()!, 'Scan another').click()
    await flushPromises()
    expect(scanned()).toBeNull()
    expect(recentNames()).toEqual(['Box of cables'])
    const row = recentRows()[0]!
    expect(row.textContent).toContain('000-042')
    expect(row.getAttribute('href')).toBe(`/things/${box().id}?workspace=7`)
    row.click()
    await vi.waitFor(() => expect(where(router)).toBe(`/things/${box().id}?workspace=7`))
  })

  it('a Thing scanned again comes first again', async () => {
    api.thingByAsset.mockImplementation(async (number: string) => ({
      ...thing(`Box ${number}`),
      asset_label: `000-0${number}`,
    }))
    await open()
    for (const number of ['41', '42', '41']) {
      await typeAndFind(number)
      await vi.waitFor(() => expect(scanned()?.textContent).toContain(`Box ${number}`))
      button(scanned()!, 'Scan another').click()
      await flushPromises()
    }
    expect(recentNames()).toEqual(['Box 41', 'Box 42'])
  })

  it('a slow look-up keeps its place: the list is in the order the Things were shown', async () => {
    // All three showings in one millisecond, as a fast machine gives them.
    vi.spyOn(Date, 'now').mockReturnValue(1_800_000_000_000)
    let answerSlow = () => {}
    api.thingByAsset.mockImplementation((number: string) => {
      const one = { ...thing(`Box ${number}`), asset_label: `000-0${number}` }
      return number === '41'
        ? new Promise((resolve) => {
            answerSlow = () => resolve(one)
          })
        : Promise.resolve(one)
    })
    await open()
    await typeAndFind('42')
    await vi.waitFor(() => expect(recentNames()).toEqual(['Box 42']))
    // 41 is shown and still looking up when 42, known already, is shown again.
    await typeAndFind('41')
    await typeAndFind('42')
    await vi.waitFor(() => expect(recentNames()).toEqual(['Box 42']))
    answerSlow()
    await vi.waitFor(() => expect(recentNames()).toEqual(['Box 42', 'Box 41']))
  })

  it('a Thing shown twice by two codes keeps the later place, whichever look-up answers last', async () => {
    // A clock that moves on at each reading, so every showing has its own time.
    let clock = 0
    vi.spyOn(Date, 'now').mockImplementation(() => (clock += 1000))
    let answerSlow = () => {}
    let first = true
    api.thingByAsset.mockImplementation((number: string) => {
      const one = { ...thing(`Box ${number}`), asset_label: `000-0${number}` }
      if (number !== '42' || !first) return Promise.resolve(one)
      first = false
      return new Promise((resolve) => {
        answerSlow = () => resolve(one)
      })
    })
    await open()
    // 42 typed (slow to answer), then 41, then 42 again by its label number.
    await typeAndFind('42')
    await typeAndFind('41')
    await typeAndFind('000-042')
    await vi.waitFor(() => expect(recentNames()).toEqual(['Box 42', 'Box 41']))
    answerSlow()
    await flushPromises()
    expect(recentNames()).toEqual(['Box 42', 'Box 41'])
  })

  it('a code passing the camera in What’s inside is not a scan', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    await open()
    lookInside()
    inView = ['000042']
    await vi.waitFor(() => expect(document.querySelector('.t-ar')?.textContent).toContain('HDMI'))
    expect(recentNames()).toEqual([])
  })

  it('each workspace has its own recent scans', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    await open()
    await typeAndFind('42')
    await vi.waitFor(() => expect(recentNames()).toEqual(['Box of cables']))
    wrapper!.unmount()
    workspaceStore.setActiveWorkspace('8')
    await open()
    expect(recentNames()).toEqual([])
    wrapper!.unmount()
    workspaceStore.setActiveWorkspace('7')
    await open()
    expect(recentNames()).toEqual(['Box of cables'])
  })
})

describe('Scan, What’s inside', () => {
  it('shows a card with the box’s name and what is in it over its code, which opens it', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    const router = await open()
    lookInside()
    inView = [`${origin}/a/000-042?workspace=7`]
    await vi.waitFor(() =>
      expect(document.querySelector('.t-ar')?.textContent).toContain('HDMI cable'),
    )
    const card = document.querySelector<HTMLButtonElement>('.t-ar')!
    expect(card.textContent).toContain('Box of cables')
    expect(card.textContent).toContain('USB-C cable')
    expect(card.textContent).toContain('and 5 more')
    expect(api.thingByAsset).toHaveBeenCalledWith('42')
    expect(api.listThings).toHaveBeenCalledWith({ parent_id: box().id, limit: 6 })
    // The camera stays on: the page is still Scan until the card is tapped.
    expect(where(router)).toBe('/scan')
    expect(scanned()).toBeNull()
    card.click()
    await vi.waitFor(() => expect(where(router)).toBe('/a/000-042?workspace=7'))
  })

  it('a code of another workspace is not looked up in this one', async () => {
    await open()
    lookInside()
    inView = [`${origin}/a/000-042?workspace=9`]
    await vi.waitFor(() =>
      expect(document.querySelector('.t-ar')?.textContent).toContain('another workspace'),
    )
    expect(api.thingByAsset).not.toHaveBeenCalled()
  })
})

describe('Scan without a camera', () => {
  it('a refused camera says how to allow it, and a number typed finds its Thing', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    camera = async () => {
      throw new DOMException('no', 'NotAllowedError')
    }
    const router = await open()
    await vi.waitFor(() =>
      expect(document.querySelector('.t-trouble')?.textContent).toMatch(/Camera access is blocked/),
    )
    expect(document.querySelector('.t-trouble')!.textContent).toContain('Try again')
    await typeAndFind('42')
    await vi.waitFor(() => expect(scanned()?.textContent).toContain('Box of cables'))
    button(scanned()!, 'Open').click()
    await vi.waitFor(() => expect(where(router)).toBe('/a/000-042'))
  })

  it('a camera refused while Scan is open is told in an alert that was there already', async () => {
    let refuse = () => {}
    camera = () =>
      new Promise((_, reject) => {
        refuse = () => reject(new DOMException('no', 'NotAllowedError'))
      })
    await open()
    // Live regions announce what changes in them, not what comes in with them.
    const alerts = [...document.querySelectorAll('[role="alert"]')]
    refuse()
    await vi.waitFor(() =>
      expect(document.querySelector('.t-trouble')?.textContent).toContain(
        'Camera access is blocked',
      ),
    )
    const told = document.querySelector('.t-trouble')!.closest('[role="alert"]')
    expect(told).not.toBeNull()
    expect(alerts).toContain(told)
  })

  it('Try again, once the camera is allowed, brings the camera back and reads codes', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    camera = async () => {
      throw new DOMException('no', 'NotAllowedError')
    }
    await open()
    await vi.waitFor(() => expect(document.querySelector('.t-trouble')).not.toBeNull())
    camera = async () => fakeStream()
    button(document.querySelector('.t-trouble')!, 'Try again').click()
    await vi.waitFor(() => expect(document.querySelector('.t-trouble')).toBeNull())
    inView = ['000042']
    await vi.waitFor(() => expect(scanned()?.textContent).toContain('Box of cables'))
  })

  it('a page that is not HTTPS says so, and text typed is searched for', async () => {
    Object.defineProperty(window, 'isSecureContext', { configurable: true, value: false })
    const router = await open()
    await vi.waitFor(() =>
      expect(document.querySelector('.t-trouble')?.textContent).toMatch(/https:\/\//),
    )
    await typeAndFind('Winter tyres')
    expect(where(router)).toBe('/things?q=Winter+tyres')
  })
})
