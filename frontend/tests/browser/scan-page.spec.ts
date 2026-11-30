// Scan, in Chromium with the kit's stylesheet and the page's own, over a
// camera the spec fakes for each state the page can be in: starting (a
// camera that never answers), live (a canvas's stream), blocked (refused),
// no camera, a typed number no Thing has, and Scan several's selection with
// the bar over it. Every state shows what it says it does, and nothing a
// user reads is cut: the camera card's Open / What's inside / Scan several
// picker (cut on a 390 phone, Misaka) and the label field's Find
// button (cut on a desktop, Misaka) show their whole text inside their own
// box, on a desktop (1280) and on phones (390, 360). Chrome on Android zooms
// pages by the system's font size (Settings › Accessibility › Page zoom):
// a 390 phone at 130 % lays the page out 300 px wide, where the toggle's
// longer half was cut while Open's had room to spare.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { ApiError } from '@inator/ui-kit/api'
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
  insideCount: vi.fn(),
  scanSession: vi.fn(),
  addToScanSession: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ScanView from '../../src/views/things/ScanView.vue'
import { thing } from '../components/lists-support'

type State = 'starting' | 'live' | 'blocked' | 'none' | 'result' | 'several'
// 300: a 390 phone at Android's 130 % page zoom.
const WIDTHS = [1280, 390, 360, 300] as const

let wrapper: ReturnType<typeof mount> | undefined
const realMediaDevices = Object.getOwnPropertyDescriptor(Navigator.prototype, 'mediaDevices')

// What the fake camera's detector sees: nothing, until a spec holds a code up.
let inView: string[] = []
/** The device's cameras: two give the scanner its camera picker under the picture. */
let cameraCount = 1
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
        state === 'none'
          ? []
          : [
              { kind: 'videoinput', deviceId: 'back', label: 'Back' },
              { kind: 'videoinput', deviceId: 'front', label: 'Front' },
            ].slice(0, cameraCount),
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
  cameraCount = 1
  vi.stubGlobal('BarcodeDetector', Detector)
  // Scan several's selection, kept on the server: each Thing added once, newest first.
  known.clear()
  const held: unknown[] = []
  const session = () => ({
    items: held.map((one) => ({ thing: one, added_at: '2026-11-25T10:00:00Z' })),
    expires_at: null,
  })
  api.scanSession.mockImplementation(async () => session())
  api.addToScanSession.mockImplementation(async (id: string) => {
    const one = known.get(id)
    if (one && !held.includes(one)) held.unshift(one)
    return { added: true, session: session() }
  })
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

async function open(state: State, width: number, height = width > 500 ? 900 : 844) {
  await page.viewport(width, height)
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
  } else if (state === 'result') {
    api.thingByAsset.mockRejectedValue(
      new ApiError(new Response(null, { status: 404 }), 'Thing not found', {}, 'GET'),
    )
    await typeNumber('42')
    await vi.waitFor(() =>
      expect(document.querySelector('[aria-label="Scanned"]')?.textContent).toContain(
        'No thing has this label yet',
      ),
    )
  } else {
    found()
    // "Scan several", "Several" by its short name at 300.
    const several = [...document.querySelectorAll<HTMLElement>('[role="radio"]')].find((one) =>
      /several/i.test(one.textContent ?? ''),
    )!
    several.click()
    await flushPromises()
    for (const number of ['41', '42']) await typeNumber(number)
    await vi.waitFor(() => expect(document.querySelector('.ik-selection-bar')).not.toBeNull())
  }
  await document.fonts.ready
  await settle()
  return router
}

async function typeNumber(number: string) {
  const input = document.querySelector<HTMLInputElement>(
    'input[aria-label="Label number or text"]',
  )!
  input.value = number
  input.dispatchEvent(new Event('input'))
  await flushPromises()
  input.form!.requestSubmit()
  await flushPromises()
}

// 41: a box of cables on a shelf, 27 things in it; 42: a serial for a name,
// one word, longer than a phone is wide.
const known = new Map<string, unknown>()
function found() {
  api.thingByAsset.mockImplementation(async (number: string) => {
    const one = {
      ...thing(
        number === '41' ? 'Box of cables' : 'SN-REI:AB12CD34EF56GH78IJ90KL12MN34OP56QR78ST90UV12',
      ),
      asset_label: `000-0${number}`,
      children_count: number === '41' ? 27 : 0,
      path: [
        { id: 'garage', name: 'Garage' },
        { id: 'shelf', name: 'Shelf by the door' },
      ],
    }
    if (!known.has(one.id)) known.set(one.id, one)
    return known.get(one.id)
  })
  api.listThings.mockResolvedValue({
    items: ['HDMI cable 2 m', 'USB-C charger 65 W'].map((name) => thing(name)),
    total: 27,
    has_more: true,
    next_cursor: 'c2',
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

/**
 * `element` can be seen whole: it has a size, and no ancestor that clips
 * (overflow other than visible) cuts any of it off. Where it lies on the
 * page is not asked: the page may scroll to it.
 */
function unclipped(element: HTMLElement) {
  const box = element.getBoundingClientRect()
  const text = element.textContent?.trim().slice(0, 40)
  expect(box.width * box.height, `${text} has no size`).toBeGreaterThan(0)
  for (let up = element.parentElement; up; up = up.parentElement) {
    const style = getComputedStyle(up)
    if (style.overflowX === 'visible' && style.overflowY === 'visible') continue
    const room = up.getBoundingClientRect()
    const where = `${text} inside .${String(up.className).split(' ')[0]}`
    expect(box.top, `${where}: cut at the top`).toBeGreaterThanOrEqual(room.top - 0.5)
    expect(box.bottom, `${where}: cut at the bottom`).toBeLessThanOrEqual(room.bottom + 0.5)
    expect(box.left, `${where}: cut at the left`).toBeGreaterThanOrEqual(room.left - 0.5)
    expect(box.right, `${where}: cut at the right`).toBeLessThanOrEqual(room.right + 0.5)
  }
}

describe('Scan shows its controls whole', () => {
  for (const width of WIDTHS) {
    it(`the Open / What’s inside / Scan several picker at ${width}`, async () => {
      await open('live', width)
      const picker = document.querySelector<HTMLElement>('[aria-label="What a code does"]')!
      const options = [...picker.querySelectorAll<HTMLElement>('[role="radio"]')]
      // At 300 under the header, by their short names.
      expect(options.map((one) => one.textContent?.trim())).toEqual(
        width < 360 ? ['Open', 'Inside', 'Several'] : ['Open', 'What’s inside', 'Scan several'],
      )
      for (const option of options) whole(option, picker)
      expect(picker.getBoundingClientRect().right).toBeLessThanOrEqual(window.innerWidth)
      // The page's first row, as wide as the page's content, its parts equal,
      // above the camera and Find a label alike (on a phone the camera
      // comes first, under it).
      const page = document.querySelector<HTMLElement>('.t-scan')!.getBoundingClientRect()
      const row = picker.getBoundingClientRect()
      expect(Math.abs(row.left - page.left)).toBeLessThanOrEqual(1)
      expect(Math.abs(row.right - page.right)).toBeLessThanOrEqual(1)
      const widths = options.map((one) => one.getBoundingClientRect().width)
      expect(Math.max(...widths) - Math.min(...widths)).toBeLessThanOrEqual(1)
      for (const below of ['.t-scan__camera-card', '.t-scan__side']) {
        const top = document.querySelector<HTMLElement>(below)!.getBoundingClientRect().top
        expect(row.bottom, below).toBeLessThanOrEqual(top)
      }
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
  for (const width of [1280, 390, 300] as const) {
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

    it(`blocked at ${width}: how to allow the camera here, and Try again, all seen`, async () => {
      await open('blocked', width)
      const trouble = document.querySelector<HTMLElement>('.t-trouble')!
      expect(trouble.textContent).toContain('Camera access is blocked')
      // What it says, every step and Try again can be seen: none is cut off
      // in a frame of the camera's height.
      unclipped(trouble.querySelector<HTMLElement>('.t-trouble__title')!)
      // This browser's steps; the other browsers' are behind a disclosure.
      const steps = [
        ...trouble.querySelectorAll<HTMLElement>('.t-trouble__copy > .t-trouble__steps li'),
      ]
      expect(steps.length).toBeGreaterThan(0)
      for (const step of steps) unclipped(step)
      const retry = [...trouble.querySelectorAll<HTMLElement>('button')].find((one) =>
        one.textContent?.includes('Try again'),
      )!
      unclipped(retry)
    })

    it(`no camera at ${width}: one line, seen, the label field does the work`, async () => {
      await open('none', width)
      const trouble = document.querySelector<HTMLElement>('.t-trouble')!
      expect(trouble.textContent).toContain('No camera on this device')
      unclipped(trouble.querySelector<HTMLElement>('.t-trouble__title')!)
      unclipped(trouble.querySelector<HTMLElement>('.t-trouble__text')!)
      // The card is the problem's line, not a camera's frame (the scanner's
      // height on this screen) with a line in it.
      const card = document.querySelector<HTMLElement>('.t-scan__camera-card')!
      const frame =
        width > 900 ? Math.min(0.62 * innerHeight, 560) : Math.min(0.52 * innerHeight, 440)
      expect(card.getBoundingClientRect().height).toBeLessThan(frame)
    })

    it(`a typed number no Thing has at ${width}: says so, Scan another and Open whole`, async () => {
      await open('result', width)
      const result = document.querySelector<HTMLElement>('[aria-label="Scanned"]')!
      expect(result.textContent).toContain('000-042')
      expect(api.thingByAsset).toHaveBeenCalledWith('42')
      for (const button of result.querySelectorAll<HTMLElement>('button')) whole(button, result)
      // The card holds its lines, however long a name inside: nothing
      // scrolls in it and it stays in its column.
      expect(result.scrollWidth).toBeLessThanOrEqual(result.clientWidth)
      const box = result.getBoundingClientRect()
      const column = result.parentElement!.getBoundingClientRect()
      expect(box.width).toBeGreaterThan(0)
      expect(box.right).toBeLessThanOrEqual(column.right + 0.5)
    })

    it(`Scan several at ${width}: each Thing's row and Remove whole, the bar's actions in view`, async () => {
      await open('several', width)
      const card = document.querySelector<HTMLElement>('.t-scan__selection')!
      expect(card.textContent).toContain('Box of cables')
      const removes = [...card.querySelectorAll<HTMLElement>('button[aria-label^="Remove"]')]
      expect(removes).toHaveLength(2)
      for (const remove of removes) whole(remove, card)
      // The long name breaks rather than widen the card past its column.
      expect(card.getBoundingClientRect().right).toBeLessThanOrEqual(
        card.parentElement!.getBoundingClientRect().right + 0.5,
      )
      const bar = document.querySelector<HTMLElement>('.ik-selection-bar')!
      expect(bar.textContent).toContain('2 selected')
      const move = [...bar.querySelectorAll<HTMLElement>('button')].find(
        (one) => one.textContent?.trim() === 'Move',
      )!
      expect(move.getBoundingClientRect().right).toBeLessThanOrEqual(window.innerWidth)
      // The page scrolls clear of the bar: the selection's last row can sit above it.
      const page = document.scrollingElement!
      page.scrollTop = page.scrollHeight
      await settle()
      const last = removes.at(-1)!.getBoundingClientRect()
      expect(last.bottom).toBeLessThanOrEqual(bar.getBoundingClientRect().top + 0.5)
    })
  }
})

// The floating tab bar's reach, as the kit's AppTabBar publishes it on the
// root; the shell is not mounted here. Taller than any phone's, so a margin
// of a fixed size would not clear it.
const TAB_BAR = 140

describe('Scan’s sound switch', () => {
  const speaker = () =>
    document.querySelector<HTMLButtonElement>('button[aria-label="Mute scanner sound"]')!
  // Top right, in the page header's actions as other pages' icon buttons
  // are: on the title's line, at the header's right edge (Misaka), with a
  // camera or without one (a number typed beeps too). In Scan several, the
  // one mode that beeps.
  for (const width of [1280, 390, 300] as const) {
    for (const state of ['live', 'none'] as const) {
      it(`at ${width}, ${state === 'live' ? 'with' : 'without'} a camera: top right, on the title’s line`, async () => {
        if (state === 'live') cameraCount = 2
        await open(state, width)
        // In Open it is not seen, and the mode picker is where it stays in Scan several.
        expect(speaker().checkVisibility({ visibilityProperty: true })).toBe(false)
        const picker = () =>
          document.querySelector<HTMLElement>('.t-scan__modes')!.getBoundingClientRect().top
        const pickerTop = picker()
        // "Scan several", "Several" by its short name at 300.
        ;[...document.querySelectorAll<HTMLElement>('[role="radio"]')]
          .find((one) => /several/i.test(one.textContent ?? ''))!
          .click()
        await flushPromises()
        expect(picker()).toBe(pickerTop)
        expect(speaker().checkVisibility({ visibilityProperty: true })).toBe(true)
        expect(document.querySelectorAll('button[aria-label="Mute scanner sound"]')).toHaveLength(1)
        const header = document.querySelector<HTMLElement>('.ik-page-header')!
        expect(header.querySelector('.ik-page-header__actions')!.contains(speaker())).toBe(true)
        unclipped(speaker())
        const box = speaker().getBoundingClientRect()
        const room = header.getBoundingClientRect()
        expect(Math.abs(room.right - box.right)).toBeLessThanOrEqual(1)
        const title = header
          .querySelector<HTMLElement>('.ik-page-header__title')!
          .getBoundingClientRect()
        const middle = box.top + box.height / 2
        expect(middle).toBeGreaterThanOrEqual(title.top)
        expect(middle).toBeLessThanOrEqual(title.bottom)
        // A tap on it is a tap on it: nothing lies over it.
        const hit = document.elementFromPoint(box.left + box.width / 2, middle)
        expect(hit?.closest('button')).toBe(speaker())
        // Nothing of it is drawn over the camera's picture any more.
        const frame = document.querySelector<HTMLElement>('.ik-scanner__frame')
        if (frame && state === 'live') expect(frame.contains(speaker())).toBe(false)
      })
    }
  }
})

describe('Scan on a phone', () => {
  beforeEach(() =>
    document.documentElement.style.setProperty('--ik-app-tabs-height', `${TAB_BAR}px`),
  )
  afterEach(() => document.documentElement.style.removeProperty('--ik-app-tabs-height'))

  it('a code no Thing has brings its result into view, Scan another and Open too, once it is looked up', async () => {
    // What a 390 × 844 phone shows of a page under Chrome's address bar and
    // the system's bars.
    await open('live', 390, 700)
    // The look-up answers after a moment, as over a network: the result is
    // first a line (Looking it up…), then says no Thing has the label.
    api.thingByAsset.mockImplementation(
      () =>
        new Promise((_, reject) =>
          setTimeout(
            () =>
              reject(
                new ApiError(new Response(null, { status: 404 }), 'Thing not found', {}, 'GET'),
              ),
            300,
          ),
        ),
    )
    inView = ['000042']
    await vi.waitFor(() =>
      expect(document.querySelector('[aria-label="Scanned"]')?.textContent).toContain(
        'No thing has this label yet',
      ),
    )
    await vi.waitFor(() => {
      const result = document.querySelector<HTMLElement>('[aria-label="Scanned"]')!
      const openButton = [...result.querySelectorAll('button')].find(
        (one) => one.textContent?.trim() === 'Open',
      )!
      expect(result.getBoundingClientRect().top).toBeGreaterThanOrEqual(0)
      // Above the app's floating tab bar, by the reach the kit publishes.
      expect(openButton.getBoundingClientRect().bottom).toBeLessThanOrEqual(
        window.innerHeight - TAB_BAR,
      )
    })
  })
})
