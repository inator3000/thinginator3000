// Scan, in Chromium with the kit's stylesheet and the page's own, over a
// camera the spec fakes for each state the page can be in: starting (a
// camera that never answers), live (a canvas's stream), blocked (refused),
// no camera, and a typed number's result. Every state shows what it says it
// does, and nothing a user reads is cut: the camera card's Open / What's
// inside toggle (cut on a 390 phone, Misaka) and the label field's Find
// button (cut on a desktop, Misaka) show their whole text inside their own
// box, on a desktop (1280) and on phones (390, 360). Chrome on Android zooms
// pages by the system's font size (Settings › Accessibility › Page zoom):
// a 390 phone at 130 % lays the page out 300 px wide, where the toggle's
// longer half was cut while Open's had room to spare.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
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
import { thing } from '../components/lists-support'

type State = 'starting' | 'live' | 'blocked' | 'none' | 'result'
// 300: a 390 phone at Android's 130 % page zoom.
const WIDTHS = [1280, 390, 360, 300] as const

let wrapper: ReturnType<typeof mount> | undefined
const realMediaDevices = Object.getOwnPropertyDescriptor(Navigator.prototype, 'mediaDevices')

// What the fake camera's detector sees: nothing, until a spec holds a code up.
let inView: string[] = []
class Detector {
  static async getSupportedFormats() {
    return ['qr_code']
  }
  async detect() {
    return inView.map((rawValue) => ({
      rawValue,
      format: 'qr_code',
      cornerPoints: [
        { x: 200, y: 120 },
        { x: 440, y: 120 },
        { x: 440, y: 360 },
        { x: 200, y: 360 },
      ],
    }))
  }
}

function canvasStream() {
  const canvas = document.createElement('canvas')
  canvas.width = 640
  canvas.height = 480
  const context = canvas.getContext('2d')!
  context.fillStyle = '#556'
  context.fillRect(0, 0, 640, 480)
  return canvas.captureStream(5)
}

function fakeCamera(state: State) {
  const getUserMedia = (): Promise<MediaStream> => {
    if (state === 'starting') return new Promise(() => {})
    if (state === 'blocked') return Promise.reject(new DOMException('no', 'NotAllowedError'))
    if (state === 'none') return Promise.reject(new DOMException('no', 'NotFoundError'))
    return Promise.resolve(canvasStream())
  }
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: {
      getUserMedia,
      enumerateDevices: async () =>
        state === 'none' ? [] : [{ kind: 'videoinput', deviceId: 'back', label: 'Back' }],
    },
  })
}

beforeEach(() => {
  setActivePinia(createPinia())
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
  } as never)
  localStorage.clear()
  inView = []
  vi.stubGlobal('BarcodeDetector', Detector)
})
afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
  if (realMediaDevices) Object.defineProperty(Navigator.prototype, 'mediaDevices', realMediaDevices)
  document.body.innerHTML = ''
  await page.viewport(800, 600)
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

async function open(state: State, width: number) {
  // A phone's screen: an iPhone 14's or a Pixel's, 844 tall.
  await page.viewport(width, width > 500 ? 900 : 844)
  fakeCamera(state)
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
  const scanner = () => document.querySelector<HTMLElement>('.ik-scanner')
  if (state === 'starting') {
    await vi.waitFor(() => expect(scanner()?.dataset.state).toBe('starting'))
  } else if (state === 'live') {
    await vi.waitFor(() => expect(scanner()?.dataset.state).toBe('live'))
  } else if (state === 'blocked' || state === 'none') {
    await vi.waitFor(() => expect(scanner()?.dataset.state).toBe('problem'))
  } else {
    found()
    const input = document.querySelector<HTMLInputElement>(
      'input[aria-label="Label number or text"]',
    )!
    input.value = '42'
    input.dispatchEvent(new Event('input'))
    await flushPromises()
    input.form!.requestSubmit()
    await vi.waitFor(() =>
      expect(document.querySelector('[aria-label="Scanned"]')?.textContent).toContain(
        'USB-C cable',
      ),
    )
  }
  await document.fonts.ready
  await settle()
  return router
}

function found() {
  api.thingByAsset.mockResolvedValue({
    ...thing('Box of cables'),
    asset_label: '000-042',
    children_count: 2,
  })
  api.listThings.mockResolvedValue({
    items: ['HDMI cable', 'USB-C cable'].map((name) => thing(name)),
    total: 2,
    has_more: false,
    next_cursor: null,
  })
}

/** `inner`'s text is whole (nothing scrolls) and its box lies inside `outer`'s. */
function whole(inner: HTMLElement, outer: HTMLElement) {
  const text = inner.textContent?.trim()
  const box = inner.getBoundingClientRect()
  const room = outer.getBoundingClientRect()
  for (const one of [inner, ...inner.querySelectorAll<HTMLElement>('*')]) {
    expect(one.scrollWidth, `${text}: ${one.className} scrolls`).toBeLessThanOrEqual(
      one.clientWidth,
    )
  }
  expect(box.left, `${text} starts left of its box`).toBeGreaterThanOrEqual(room.left - 0.5)
  expect(box.right, `${text} ends right of its box`).toBeLessThanOrEqual(room.right + 0.5)
  expect(box.top, `${text} starts above its box`).toBeGreaterThanOrEqual(room.top - 0.5)
  expect(box.bottom, `${text} ends below its box`).toBeLessThanOrEqual(room.bottom + 0.5)
}

describe('Scan shows its controls whole', () => {
  for (const width of WIDTHS) {
    it(`the Open / What’s inside toggle at ${width}`, async () => {
      await open('live', width)
      const picker = document.querySelector<HTMLElement>('[aria-label="What a code does"]')!
      const options = [...picker.querySelectorAll<HTMLElement>('[role="radio"]')]
      expect(options.map((one) => one.textContent?.trim())).toEqual(['Open', 'What’s inside'])
      for (const option of options) whole(option, picker)
      whole(picker, picker.closest<HTMLElement>('.v2__camera-card')!)
      expect(picker.getBoundingClientRect().right).toBeLessThanOrEqual(window.innerWidth)
    })

    it(`the label field’s Find button at ${width}`, async () => {
      await open('starting', width)
      const find = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
        (one) => one.textContent?.trim() === 'Find',
      )!
      whole(find, find.form!)
      expect(find.getBoundingClientRect().right).toBeLessThanOrEqual(window.innerWidth)
    })
  }
})

describe('Scan renders each of its states', () => {
  for (const width of [1280, 390] as const) {
    it(`starting at ${width}: the camera starts, the label field works`, async () => {
      await open('starting', width)
      expect(document.querySelector('.ik-scanner')?.textContent).toContain('Starting the camera')
      expect(document.querySelector('input[aria-label="Label number or text"]')).not.toBeNull()
      expect(document.body.textContent).toContain('Recent scans')
    })

    it(`live at ${width}: the picture and what to do with it`, async () => {
      await open('live', width)
      const video = document.querySelector<HTMLVideoElement>('.ik-scanner video')!
      await vi.waitFor(() => expect(video.videoWidth).toBe(640))
      expect(document.body.textContent).toContain('Hold a label’s code in the square')
    })

    it(`blocked at ${width}: how to allow the camera here, and Try again`, async () => {
      await open('blocked', width)
      const trouble = document.querySelector<HTMLElement>('.t-trouble')!
      expect(trouble.textContent).toContain('Camera access is blocked')
      expect(trouble.querySelectorAll('.t-trouble__steps li').length).toBeGreaterThan(0)
      expect(
        [...trouble.querySelectorAll('button')].some((one) => one.textContent?.includes('Try')),
      ).toBe(true)
    })

    it(`no camera at ${width}: one line, the label field does the work`, async () => {
      await open('none', width)
      const trouble = document.querySelector<HTMLElement>('.t-trouble')!
      expect(trouble.textContent).toContain('No camera on this device')
      const card = document.querySelector<HTMLElement>('.v2__camera-card')!
      expect(card.getBoundingClientRect().height).toBeLessThan(260)
    })

    it(`a typed number's result at ${width}: its Thing, place and what is inside`, async () => {
      await open('result', width)
      const result = document.querySelector<HTMLElement>('[aria-label="Scanned"]')!
      expect(result.textContent).toContain('Box of cables')
      expect(result.textContent).toContain('000-042')
      expect(result.textContent).toContain('HDMI cable')
      expect(api.thingByAsset).toHaveBeenCalledWith('42')
      const box = result.getBoundingClientRect()
      expect(box.width).toBeGreaterThan(0)
      expect(box.right).toBeLessThanOrEqual(window.innerWidth)
    })
  }
})

describe('Scan on a phone', () => {
  it('a code the camera reads brings its Thing into view under the camera', async () => {
    await open('live', 390)
    found()
    inView = ['000042']
    await vi.waitFor(() =>
      expect(document.querySelector('[aria-label="Scanned"]')?.textContent).toContain(
        'USB-C cable',
      ),
    )
    await vi.waitFor(() => {
      const box = document.querySelector('[aria-label="Scanned"]')!.getBoundingClientRect()
      expect(box.top).toBeGreaterThanOrEqual(0)
      expect(box.bottom).toBeLessThanOrEqual(window.innerHeight)
    })
  })
})
