// Scan, over a camera the spec fakes (a stream from getUserMedia, and a
// BarcodeDetector that sees the codes `inView` holds): a Thing's QR code or
// a label number opens its Thing as soon as it is found (no Open to press);
// a code that finds none says why; anything else is searched for; What's
// inside puts a card with the Thing and what is in it over its code; Scan
// several gathers the Things scanned into a selection the bar acts on;
// without a camera a number typed does what a code would. The Things found
// are listed under Recent scans, newest first, kept on the device for each
// workspace. The mode is the page's first row and governs the camera and
// Find a label alike. Scan several's selection is kept on the server (a
// fake one here, `server`): there again after a reload, on another device,
// and what another device scans shows up while the page is in view.
import { ApiError } from '@inator3000/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  thingByAsset: vi.fn(),
  getThing: vi.fn(),
  listThings: vi.fn(),
  bulkThings: vi.fn(),
  placeTree: vi.fn(),
  insideCount: vi.fn(),
  scanSession: vi.fn(),
  addToScanSession: vi.fn(),
  removeFromScanSession: vi.fn(),
  removeManyFromScanSession: vi.fn(),
  clearScanSession: vi.fn(),
}))
// The account's Scan several on the server, as every device of it sees it:
// newest first, each Thing once; `known` holds the Things it can find by id.
const server = vi.hoisted(() => ({
  items: [] as { id: string; name: string }[],
  known: new Map<string, { id: string; name: string }>(),
}))
// A cover's thumbnail comes through the API's transport (an <img> cannot send
// the credentials): each answers with a photo's bytes.
const transport = vi.hoisted(() => ({
  request: vi.fn(async () => new Blob(['webp bytes'], { type: 'image/webp' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api }, transport }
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
  server.items = []
  server.known.clear()
  const session = () => ({
    items: server.items.map((one) => ({ thing: one, added_at: '2026-11-25T10:00:00Z' })),
    expires_at: server.items.length ? '2026-11-26T10:00:00Z' : null,
  })
  api.scanSession.mockImplementation(async () => session())
  api.addToScanSession.mockImplementation(async (id: string) => {
    const added = !server.items.some((one) => one.id === id)
    if (added) server.items = [server.known.get(id)!, ...server.items]
    return { added, session: session() }
  })
  api.removeFromScanSession.mockImplementation(async (id: string) => {
    if (!server.items.some((one) => one.id === id))
      throw new ApiError(new Response(null, { status: 404 }), 'Not in it', {}, 'DELETE')
    server.items = server.items.filter((one) => one.id !== id)
    return session()
  })
  api.removeManyFromScanSession.mockImplementation(async (ids: string[]) => {
    server.items = server.items.filter((one) => !ids.includes(one.id))
    return session()
  })
  api.clearScanSession.mockImplementation(async () => {
    server.items = []
  })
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
  it('a Thing’s QR code opens its Thing at once, in its workspace', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    const router = await open()
    inView = [`${origin}/a/000-042?workspace=7`]
    await vi.waitFor(() => expect(where(router)).toBe(`/things/${box().id}?workspace=7`))
    expect(api.thingByAsset).toHaveBeenCalledWith('42')
  })

  it('a code of a label number alone opens the Thing with that number', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    const router = await open()
    inView = ['000042']
    await vi.waitFor(() => expect(where(router)).toBe(`/things/${box().id}?workspace=7`))
  })

  it('while it is looked up the page says so and stays; then it opens', async () => {
    let answer = (_thing: unknown) => {}
    api.thingByAsset.mockReturnValue(new Promise((resolve) => (answer = resolve)))
    api.listThings.mockResolvedValue(inside())
    const router = await open()
    inView = ['000042']
    await vi.waitFor(() => expect(scanned()?.textContent).toContain('Looking it up'))
    expect(where(router)).toBe('/scan')
    answer(box())
    await vi.waitFor(() => expect(where(router)).toBe(`/things/${box().id}?workspace=7`))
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

  it('Scan another puts away a code that found nothing', async () => {
    api.thingByAsset.mockRejectedValue(
      new ApiError(new Response(null, { status: 404 }), 'Thing not found', {}, 'GET'),
    )
    await open()
    inView = ['000077']
    await vi.waitFor(() => expect(scanned()).not.toBeNull())
    button(scanned()!, 'Scan another').click()
    await flushPromises()
    expect(scanned()).toBeNull()
  })

  it('the Thing opened stays under Recent scans, which opens it', async () => {
    api.thingByAsset.mockResolvedValue(box())
    api.listThings.mockResolvedValue(inside())
    let router = await open()
    inView = ['000042']
    await vi.waitFor(() => expect(where(router)).not.toBe('/scan'))
    wrapper!.unmount()
    inView = []
    router = await open()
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
    for (const number of ['41', '42', '41']) {
      const router = await open()
      await typeAndFind(number)
      await vi.waitFor(() => expect(where(router)).not.toBe('/scan'))
      wrapper!.unmount()
    }
    await open()
    expect(recentNames()).toEqual(['Box 41', 'Box 42'])
  })

  it('a slow look-up overtaken by a later scan does not open; the later one does', async () => {
    let clock = 0
    vi.spyOn(Date, 'now').mockImplementation(() => (clock += 1000))
    let answerSlow = () => {}
    api.thingByAsset.mockImplementation((number: string) => {
      const one = { ...thing(`Box ${number}`), asset_label: `000-0${number}` }
      return number === '41'
        ? new Promise((resolve) => {
            answerSlow = () => resolve(one)
          })
        : Promise.resolve(one)
    })
    const router = await open()
    await typeAndFind('41')
    expect(where(router)).toBe('/scan')
    await typeAndFind('42')
    await vi.waitFor(() => expect(where(router)).toBe(`/things/${thing('Box 42').id}?workspace=7`))
    answerSlow()
    await flushPromises()
    expect(where(router)).toBe(`/things/${thing('Box 42').id}?workspace=7`)
    // Both were scanned: the later first.
    wrapper!.unmount()
    await open()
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
    await vi.waitFor(() => expect(where(router)).toBe(`/things/${box().id}?workspace=7`))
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
    const router = await open()
    await vi.waitFor(() => expect(document.querySelector('.t-trouble')).not.toBeNull())
    camera = async () => fakeStream()
    button(document.querySelector('.t-trouble')!, 'Try again').click()
    await vi.waitFor(() => expect(document.querySelector('.t-trouble')).toBeNull())
    inView = ['000042']
    await vi.waitFor(() => expect(where(router)).toBe(`/things/${box().id}?workspace=7`))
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

describe('Scan several', () => {
  const GARAGE = {
    id: thing('Garage').id,
    name: 'Garage',
    parent_id: null,
    cover: null,
    children: [],
  }
  const boxes = (number: string) => {
    const box = { ...thing(`Box ${number}`), asset_label: `000-0${number}` }
    server.known.set(box.id, box)
    return box
  }
  const several = () =>
    (
      [...document.querySelectorAll('[role="radio"]')].find((one) =>
        one.textContent?.includes('Scan several'),
      ) as HTMLElement
    ).click()
  const selectionCard = () =>
    [...document.querySelectorAll<HTMLElement>('section, .ik-card, [class*="card"]')].find(
      (one) => one.querySelector('h2, h3')?.textContent?.trim() === 'Selection',
    )
  const picked = () =>
    [...(selectionCard()?.querySelectorAll<HTMLElement>('.t-line') ?? [])]
      .filter((one) => !one.closest('.t-meta'))
      .map((one) => one.textContent?.trim())
  const took = () => document.querySelector('.t-scan__took')?.textContent?.trim()
  const bar = () => document.querySelector<HTMLElement>('.ik-selection-bar')
  const count = () => bar()?.querySelector('.ik-selection-bar__count strong')?.textContent?.trim()
  const dialog = () => document.querySelector<HTMLElement>('dialog[open]')
  async function settle() {
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 300))
    await flushPromises()
  }
  const outcome = (done: string[], failed: string[] = []) => ({
    done: done.length,
    unchanged: 0,
    failed: failed.length,
    results: [
      ...done.map((id) => ({ id, outcome: 'done', code: null, message: null })),
      ...failed.map((id) => ({
        id,
        outcome: 'failed',
        code: 'thing.move_cycle',
        message: 'A thing cannot be moved into itself or into a thing inside it',
      })),
    ],
  })

  // The clocks the selection's reads run on, moved by hand in the tests of them.
  const TIMERS = ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] as const

  beforeEach(() => {
    api.thingByAsset.mockImplementation(async (number: string) => boxes(number))
    api.placeTree.mockResolvedValue({ items: [GARAGE] })
  })

  it('gathers each Thing scanned once, newest first, and opens none', async () => {
    const router = await open()
    several()
    await flushPromises()
    expect(selectionCard()).toBeTruthy()
    expect(bar()).toBeNull()
    inView = ['000041']
    await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
    expect(took()).toBe('Added “Box 41”')
    inView = ['000042']
    await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
    // The same Thing by another of its codes is in it already.
    inView = [`${origin}/a/000-041?workspace=7`]
    await vi.waitFor(() => expect(took()).toBe('“Box 41” is in the selection already'))
    expect(picked()).toEqual(['Box 42', 'Box 41'])
    expect(where(router)).toBe('/scan')
    expect(count()).toBe('2 selected')
  })

  it('a number typed joins it too; a code that finds no Thing does not, and says why', async () => {
    api.thingByAsset.mockImplementation(async (number: string) => {
      if (number === '77')
        throw new ApiError(new Response(null, { status: 404 }), 'Thing not found', {}, 'GET')
      return boxes(number)
    })
    await open()
    several()
    await typeAndFind('41')
    await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
    inView = ['000077']
    await vi.waitFor(() => expect(took()).toBe('000-077: No thing has this label yet'))
    expect(picked()).toEqual(['Box 41'])
    expect(scanned()).toBeNull()
  })

  it('Remove takes one out of it, and Clear all of them', async () => {
    await open()
    several()
    await typeAndFind('41')
    await typeAndFind('42')
    await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
    const remove = selectionCard()!.querySelector<HTMLButtonElement>(
      'button[aria-label="Remove “Box 41” from the selection"]',
    )
    remove!.click()
    await flushPromises()
    expect(picked()).toEqual(['Box 42'])
    expect(count()).toBe('1 selected')
    bar()!.querySelector<HTMLButtonElement>('button[aria-label="Clear the selection"]')!.click()
    await flushPromises()
    expect(picked()).toEqual([])
    expect(bar()).toBeNull()
  })

  it('Move puts them all into one place; those moved leave it, one that failed stays', async () => {
    api.bulkThings.mockResolvedValue(outcome([boxes('42').id], [boxes('41').id]))
    await open()
    several()
    await typeAndFind('41')
    await typeAndFind('42')
    await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
    ;[...bar()!.querySelectorAll<HTMLButtonElement>('button')]
      .find((one) => one.textContent?.trim() === 'Move')!
      .click()
    await settle()
    const garage = [...(dialog()?.querySelectorAll<HTMLElement>('.ik-row__main') ?? [])].find(
      (one) => one.textContent?.includes('Garage'),
    )
    garage!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
    await settle()
    expect(api.bulkThings).toHaveBeenCalledExactlyOnceWith({
      action: 'move',
      ids: [boxes('42').id, boxes('41').id],
      parent_id: GARAGE.id,
    })
    expect(picked()).toEqual(['Box 41'])
    // The other devices see the same: Box 42 is out of it there too.
    expect(server.items.map((one) => one.name)).toEqual(['Box 41'])
  })

  it('Status sets theirs; all done, the selection is empty', async () => {
    api.bulkThings.mockResolvedValue(outcome([boxes('41').id]))
    await open()
    several()
    await typeAndFind('41')
    await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
    const trigger = [...bar()!.querySelectorAll<HTMLElement>('button')].find(
      (one) => one.textContent?.trim() === 'Status',
    )!
    trigger.click()
    await flushPromises()
    const menu = document.getElementById(trigger.getAttribute('aria-controls') ?? '')
    ;[...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])]
      .find((one) => one.textContent?.trim() === 'Gone')!
      .click()
    await settle()
    expect(api.bulkThings).toHaveBeenCalledExactlyOnceWith({
      action: 'status',
      ids: [boxes('41').id],
      status: 'gone',
    })
    expect(picked()).toEqual([])
    expect(bar()).toBeNull()
    expect(server.items).toEqual([])
  })

  it('is there again after a reload, and Remove and Clear reach the server', async () => {
    await open()
    several()
    await typeAndFind('41')
    await typeAndFind('42')
    await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
    wrapper!.unmount()
    wrapper = undefined
    document.body.innerHTML = ''

    await open()
    await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
    expect(count()).toBe('2 selected')
    selectionCard()!
      .querySelector<HTMLButtonElement>('button[aria-label="Remove “Box 41” from the selection"]')!
      .click()
    await vi.waitFor(() => expect(server.items.map((one) => one.name)).toEqual(['Box 42']))
    bar()!.querySelector<HTMLButtonElement>('button[aria-label="Clear the selection"]')!.click()
    await vi.waitFor(() => expect(server.items).toEqual([]))
    expect(picked()).toEqual([])
  })

  it('a Thing scanned on the account’s other device shows up while the page is in view', async () => {
    vi.useFakeTimers({ toFake: TIMERS })
    try {
      await open()
      several()
      await typeAndFind('41')
      await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
      // The phone adds Box 42; the computer shows it within a few seconds.
      server.items = [boxes('42'), ...server.items]
      vi.advanceTimersByTime(5000)
      await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
      // Cleared on the phone: gone here too.
      server.items = []
      vi.advanceTimersByTime(5000)
      await vi.waitFor(() => expect(picked()).toEqual([]))
      expect(bar()).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })

  it('a slow read is not overtaken: a Thing that showed up does not vanish again', async () => {
    vi.useFakeTimers({ toFake: TIMERS })
    try {
      await open()
      several()
      await typeAndFind('41')
      await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
      // The next read hangs on a slow network, answering what the server held
      // when it was asked; meanwhile the phone adds Box 42.
      let answer: () => void = () => {}
      api.scanSession.mockImplementationOnce(() => {
        const then = server.items.map((one) => ({ thing: one, added_at: '2026-11-25T10:00:00Z' }))
        return new Promise((resolve) => {
          answer = () => resolve({ items: then, expires_at: '2026-11-26T10:00:00Z' })
        })
      })
      const seen: (string | undefined)[][] = []
      vi.advanceTimersByTime(5000)
      await flushPromises()
      server.items = [boxes('42'), ...server.items]
      for (let tick = 0; tick < 3; tick += 1) {
        vi.advanceTimersByTime(5000)
        await flushPromises()
        seen.push(picked())
      }
      answer()
      await flushPromises()
      seen.push(picked())
      vi.advanceTimersByTime(5000)
      await flushPromises()
      seen.push(picked())
      expect(seen.at(-1)).toEqual(['Box 42', 'Box 41'])
      const first = seen.findIndex((names) => names.includes('Box 42'))
      for (const names of seen.slice(first)) expect(names).toContain('Box 42')
    } finally {
      vi.useRealTimers()
    }
  })

  it('a Remove the server refuses while a read is open puts the Thing back at once', async () => {
    vi.useFakeTimers({ toFake: TIMERS })
    try {
      await open()
      several()
      await typeAndFind('41')
      await typeAndFind('42')
      await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
      // A read is open (slow), answering what the server held when asked.
      let answer: () => void = () => {}
      api.scanSession.mockImplementationOnce(() => {
        const then = server.items.map((one) => ({ thing: one, added_at: '2026-11-25T10:00:00Z' }))
        return new Promise((resolve) => {
          answer = () => resolve({ items: then, expires_at: '2026-11-26T10:00:00Z' })
        })
      })
      vi.advanceTimersByTime(5000)
      await flushPromises()
      api.removeFromScanSession.mockRejectedValueOnce(
        new ApiError(new Response(null, { status: 503 }), 'Unavailable', {}, 'DELETE'),
      )
      selectionCard()!
        .querySelector<HTMLButtonElement>(
          'button[aria-label="Remove “Box 41” from the selection"]',
        )!
        .click()
      await flushPromises()
      answer()
      for (let turn = 0; turn < 3; turn += 1) await flushPromises()
      // No tick has passed: the selection is the server's again already.
      expect(picked()).toEqual(['Box 42', 'Box 41'])
    } finally {
      vi.useRealTimers()
    }
  })

  it('a read asked while a slow Remove runs does not bring the Thing back', async () => {
    vi.useFakeTimers({ toFake: TIMERS })
    try {
      await open()
      several()
      await typeAndFind('41')
      await typeAndFind('42')
      await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
      // The Remove hangs on a slow network; the server has not done it yet.
      let removed: () => void = () => {}
      api.removeFromScanSession.mockImplementationOnce(
        (id: string) =>
          new Promise((resolve) => {
            removed = () => {
              server.items = server.items.filter((one) => one.id !== id)
              resolve({
                items: server.items.map((one) => ({
                  thing: one,
                  added_at: '2026-11-25T10:00:00Z',
                })),
                expires_at: '2026-11-26T10:00:00Z',
              })
            }
          }),
      )
      // A poll asked meanwhile answers what the server held then, after the Remove.
      let answer: () => void = () => {}
      api.scanSession.mockImplementationOnce(() => {
        const then = server.items.map((one) => ({ thing: one, added_at: '2026-11-25T10:00:00Z' }))
        return new Promise((resolve) => {
          answer = () => resolve({ items: then, expires_at: '2026-11-26T10:00:00Z' })
        })
      })
      selectionCard()!
        .querySelector<HTMLButtonElement>(
          'button[aria-label="Remove “Box 41” from the selection"]',
        )!
        .click()
      await flushPromises()
      vi.advanceTimersByTime(5000)
      await flushPromises()
      removed()
      await flushPromises()
      answer()
      for (let turn = 0; turn < 3; turn += 1) await flushPromises()
      expect(picked()).toEqual(['Box 42'])
      vi.advanceTimersByTime(5000)
      await flushPromises()
      expect(picked()).toEqual(['Box 42'])
    } finally {
      vi.useRealTimers()
    }
  })

  it('a selection that is full says how many it holds', async () => {
    api.addToScanSession.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 409 }),
        'A scanned selection holds at most 150 Things',
        { detail: { code: 'scan.item_limit', params: { most: 150 } } },
        'POST',
      ),
    )
    await open()
    several()
    await typeAndFind('41')
    await vi.waitFor(() =>
      expect(took()).toBe('“Box 41” is not added: the selection holds 150 things at most'),
    )
    expect(picked()).toEqual([])
  })

  it('asks the server nothing while the page is out of view, and catches up on return', async () => {
    vi.useFakeTimers({ toFake: TIMERS })
    const visibility = Object.getOwnPropertyDescriptor(Document.prototype, 'visibilityState')
    let state: DocumentVisibilityState = 'visible'
    Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => state })
    try {
      await open()
      several()
      await flushPromises()
      state = 'hidden'
      document.dispatchEvent(new Event('visibilitychange'))
      await flushPromises()
      const asked = api.scanSession.mock.calls.length
      server.items = [boxes('43')]
      vi.advanceTimersByTime(60_000)
      await flushPromises()
      expect(api.scanSession.mock.calls.length).toBe(asked)
      expect(picked()).toEqual([])

      state = 'visible'
      document.dispatchEvent(new Event('visibilitychange'))
      await vi.waitFor(() => expect(picked()).toEqual(['Box 43']))
    } finally {
      Reflect.deleteProperty(document, 'visibilityState')
      if (visibility) Object.defineProperty(Document.prototype, 'visibilityState', visibility)
      vi.useRealTimers()
    }
  })

  it('an action takes out what it was done to; what another device added meanwhile stays', async () => {
    let finish: (value: unknown) => void = () => {}
    api.bulkThings.mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    await open()
    several()
    await typeAndFind('41')
    await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
    const trigger = [...bar()!.querySelectorAll<HTMLElement>('button')].find(
      (one) => one.textContent?.trim() === 'Status',
    )!
    trigger.click()
    await flushPromises()
    const menu = document.getElementById(trigger.getAttribute('aria-controls') ?? '')
    ;[...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])]
      .find((one) => one.textContent?.trim() === 'Gone')!
      .click()
    await flushPromises()
    // While it runs, the phone scans Box 44.
    server.items = [boxes('44'), ...server.items]
    finish(outcome([boxes('41').id]))
    await settle()
    expect(api.removeManyFromScanSession).toHaveBeenCalledExactlyOnceWith([boxes('41').id])
    await vi.waitFor(() => expect(picked()).toEqual(['Box 44']))
    expect(server.items.map((one) => one.name)).toEqual(['Box 44'])
  })

  // What a scan sounds and feels like: the browser's vibration and its audio
  // (an oscillator, no sound file), faked; each tone started is heard.
  describe('feedback', () => {
    let tones: number[] = []
    let buzzes: unknown[] = []
    let skew = 0
    class FakeAudio {
      state = 'running'
      currentTime = 0
      destination = {}
      resume = async () => {}
      createOscillator() {
        const node = {
          type: 'sine',
          frequency: {
            value: 440,
            setValueAtTime: (value: number) => {
              node.frequency.value = value
            },
          },
          connect: (next: unknown) => next,
          start: () => tones.push(node.frequency.value),
          stop: () => {},
          addEventListener: () => {},
          disconnect: () => {},
        }
        return node
      }
      createGain() {
        const param = {
          value: 1,
          setValueAtTime: () => {},
          linearRampToValueAtTime: () => {},
          exponentialRampToValueAtTime: () => {},
        }
        return { gain: param, connect: (next: unknown) => next, disconnect: () => {} }
      }
    }
    const rowOf = (name: string) =>
      [...(selectionCard()?.querySelectorAll<HTMLElement>('.ik-row') ?? [])].find(
        (row) => row.querySelector('.t-line')?.textContent?.trim() === name,
      )
    const lit = () =>
      [...(selectionCard()?.querySelectorAll<HTMLElement>('.t-scan__flash') ?? [])].map((row) =>
        row.querySelector('.t-line')?.textContent?.trim(),
      )
    const later = (ms: number) => {
      skew += ms
    }
    // A code read again: first out of the camera's view long enough for the
    // camera to count it as a new read, then back in it.
    async function rescan(code: string) {
      inView = []
      await new Promise((resolve) => setTimeout(resolve, 1300))
      inView = [code]
    }

    beforeEach(() => {
      tones = []
      buzzes = []
      skew = 0
      const now = Date.now.bind(Date)
      vi.spyOn(Date, 'now').mockImplementation(() => now() + skew)
      vi.stubGlobal('AudioContext', FakeAudio)
      Object.defineProperty(navigator, 'vibrate', {
        configurable: true,
        value: (pattern: unknown) => {
          buzzes.push(pattern)
          return true
        },
      })
    })
    afterEach(() => {
      vi.mocked(Date.now).mockRestore()
      Reflect.deleteProperty(navigator, 'vibrate')
    })

    it('a Thing added beeps and buzzes once, and its row lights up for about a second', async () => {
      await open()
      several()
      await flushPromises()
      expect(tones).toEqual([])
      inView = ['000041']
      await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
      await vi.waitFor(() => expect(tones).toHaveLength(1))
      expect(buzzes).toHaveLength(1)
      expect(lit()).toEqual(['Box 41'])
      await vi.waitFor(() => expect(lit()).toEqual([]), { timeout: 1600 })
    })

    it('the same Thing again within 2 s stays quiet; later it plays another tone and says it is in already', async () => {
      await open()
      several()
      await flushPromises()
      inView = ['000041']
      await vi.waitFor(() => expect(tones).toHaveLength(1))
      // The same Thing again straight away (its number typed, or a code that
      // wobbled out of view and back): no second beep, no buzz.
      await typeAndFind('41')
      await vi.waitFor(() => expect(took()).toBe('“Box 41” is in the selection already'))
      await settle()
      expect(tones).toHaveLength(1)
      expect(buzzes).toHaveLength(1)
      // Scanned again later: a tone of its own, the row lit again, in the list once.
      later(2500)
      await rescan(`${origin}/a/000-041?workspace=7`)
      await vi.waitFor(() => expect(tones).toHaveLength(2))
      expect(tones[1]).not.toBe(tones[0])
      // Its buzz is another too (a double one).
      expect(buzzes).toHaveLength(2)
      expect(buzzes[1]).not.toEqual(buzzes[0])
      expect(took()).toBe('“Box 41” is in the selection already')
      expect(lit()).toEqual(['Box 41'])
      expect(picked()).toEqual(['Box 41'])
      // The camera counts a code again only once it has been out of view a while.
    }, 10_000)

    it('a Thing typed in sounds the same; another Thing straight after beeps too', async () => {
      await open()
      several()
      await typeAndFind('41')
      await vi.waitFor(() => expect(tones).toHaveLength(1))
      await typeAndFind('42')
      await vi.waitFor(() => expect(tones).toHaveLength(2))
      expect(tones[1]).toBe(tones[0])
      expect(lit()).toEqual(['Box 42'])
    })

    // The speaker among the page header's actions: pressed, the scanner is
    // quiet (a buzz still says it), on this device until it is pressed again.
    const speaker = () =>
      document.querySelector<HTMLButtonElement>('button[aria-label="Mute scanner sound"]')
    async function reload() {
      // The code taken out of the camera's view first, so it is not read again.
      inView = []
      wrapper!.unmount()
      document.body.innerHTML = ''
      await open()
      several()
      await flushPromises()
    }

    it('the speaker in the page header mutes the beep, for the next visit too; unmuted it beeps again', async () => {
      await open()
      several()
      await flushPromises()
      expect(speaker()!.closest('.ik-page-header__actions')).not.toBeNull()
      expect(speaker()!.getAttribute('aria-pressed')).toBe('false')
      expect(speaker()!.title).toBe('Mute scanner sound')
      speaker()!.click()
      await flushPromises()
      expect(speaker()!.getAttribute('aria-pressed')).toBe('true')
      expect(speaker()!.title).toBe('Unmute scanner sound')
      // A code read now buzzes and lights its row, and plays no tone.
      inView = ['000041']
      await vi.waitFor(() => expect(buzzes).toHaveLength(1))
      expect(tones).toEqual([])
      expect(lit()).toEqual(['Box 41'])
      // Still muted after a reload.
      await reload()
      expect(speaker()!.getAttribute('aria-pressed')).toBe('true')
      speaker()!.click()
      await flushPromises()
      expect(speaker()!.getAttribute('aria-pressed')).toBe('false')
      // Without vibration (a computer) it only beeps.
      Reflect.deleteProperty(navigator, 'vibrate')
      await typeAndFind('42')
      await vi.waitFor(() => expect(tones).toHaveLength(1))
      expect(buzzes).toHaveLength(1)
      await reload()
      expect(speaker()!.getAttribute('aria-pressed')).toBe('false')
    })

    it('the speaker can be pressed in Scan several only, the one mode that beeps', async () => {
      // Elsewhere it keeps its place out of reach (inert), so the header does not change height.
      await open()
      expect(speaker()!.inert).toBe(true)
      lookInside()
      await flushPromises()
      expect(speaker()!.inert).toBe(true)
      several()
      await flushPromises()
      expect(speaker()!.inert).toBe(false)
      expect(speaker()!.closest('.ik-page-header__actions')).not.toBeNull()
    })

    it('without a camera the speaker stays in the page header, and mutes a number typed', async () => {
      camera = async () => {
        throw new DOMException('no', 'NotAllowedError')
      }
      await open()
      several()
      await vi.waitFor(() => expect(document.querySelector('.t-trouble')).not.toBeNull())
      expect(speaker()!.closest('.ik-page-header__actions')).not.toBeNull()
      expect(document.querySelectorAll('button[aria-label="Mute scanner sound"]')).toHaveLength(1)
      speaker()!.click()
      await flushPromises()
      await typeAndFind('41')
      await vi.waitFor(() => expect(buzzes).toHaveLength(1))
      expect(tones).toEqual([])
    })

    // A browser plays a page's sound only once a person has acted on it, and
    // only from inside that act (Safari): audio made or resumed later stays
    // silent. A finger's tap is an act as it lifts (pointerup), not as it
    // lands. Here, a fresh audio that only starts within a tap.
    // A tone started on audio that has not started plays once it does: late,
    // at the next tap, so it is not started at all. A class of its own for
    // each test: the page keeps its audio while the browser's stays the same.
    let tapping = false
    const shyAudio = () =>
      class ShyAudio extends FakeAudio {
        override state = tapping ? 'running' : 'suspended'
        queued: number[] = []
        override resume = async () => {
          if (!tapping) return
          this.state = 'running'
          tones.push(...this.queued.splice(0))
        }
        override createOscillator() {
          const node = super.createOscillator()
          const start = node.start
          node.start = () =>
            this.state === 'running' ? start() : this.queued.push(node.frequency.value)
          return node
        }
      }
    // A finger's tap: it lands (no act yet), then it lifts (the act).
    function tap() {
      document.body.dispatchEvent(
        new PointerEvent('pointerdown', { bubbles: true, pointerType: 'touch' }),
      )
      tapping = true
      document.body.dispatchEvent(
        new PointerEvent('pointerup', { bubbles: true, pointerType: 'touch' }),
      )
      tapping = false
    }

    it('after one tap on the page the first scan is heard', async () => {
      vi.stubGlobal('AudioContext', shyAudio())
      await open()
      several()
      await flushPromises()
      tap()
      inView = ['000041']
      await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
      await vi.waitFor(() => expect(tones).toHaveLength(1))
    })

    it('a scan before any tap is not heard, not even late, at the tap after it', async () => {
      vi.stubGlobal('AudioContext', shyAudio())
      await open()
      several()
      await flushPromises()
      inView = ['000041']
      await vi.waitFor(() => expect(picked()).toEqual(['Box 41']))
      await vi.waitFor(() => expect(buzzes).toHaveLength(1))
      tap()
      await settle()
      expect(tones).toEqual([])
    })

    it('a code that finds no Thing neither beeps nor buzzes', async () => {
      api.thingByAsset.mockImplementation(async () => {
        throw new ApiError(new Response(null, { status: 404 }), 'Thing not found', {}, 'GET')
      })
      await open()
      several()
      await typeAndFind('77')
      await vi.waitFor(() => expect(took()).toBe('000-077: No thing has this label yet'))
      await settle()
      expect(tones).toEqual([])
      expect(buzzes).toEqual([])
      expect(rowOf('Box 77')).toBeUndefined()
    })
  })

  it('a row opens its Thing; Remove takes it out and stays', async () => {
    const router = await open()
    several()
    await typeAndFind('41')
    await typeAndFind('42')
    await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
    selectionCard()!
      .querySelector<HTMLButtonElement>('button[aria-label="Remove “Box 42” from the selection"]')!
      .click()
    await flushPromises()
    expect(picked()).toEqual(['Box 41'])
    expect(where(router)).toBe('/scan')
    const row = [...selectionCard()!.querySelectorAll<HTMLAnchorElement>('a[href]')].find((one) =>
      one.textContent?.includes('Box 41'),
    )!
    row.click()
    await flushPromises()
    expect(where(router)).toBe(`/things/${boxes('41').id}`)
  })

  it('each row shows its Thing’s cover, small; one without a cover a placeholder', async () => {
    vi.spyOn(URL, 'createObjectURL').mockImplementation(() => 'blob:cover')
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    const PHOTO = '019f0000-0000-7000-8000-000000000100'
    api.thingByAsset.mockImplementation(async (number: string) => {
      const one = boxes(number)
      if (number !== '41') return one
      const covered = {
        ...one,
        cover: {
          id: PHOTO,
          thumbnail_url: `/api/things/${one.id}/photos/${PHOTO}/thumbnail`,
          width: 800,
          height: 800,
        },
      }
      server.known.set(one.id, covered)
      return covered
    })
    await open()
    several()
    await typeAndFind('41')
    await typeAndFind('42')
    await vi.waitFor(() => expect(picked()).toEqual(['Box 42', 'Box 41']))
    const leading = (name: string) =>
      [...selectionCard()!.querySelectorAll<HTMLElement>('.ik-row')]
        .find((row) => row.querySelector('.t-line')?.textContent?.trim() === name)!
        .querySelector<HTMLElement>('.ik-row__leading')!
    await vi.waitFor(() => expect(leading('Box 41').querySelector('img')?.src).toBe('blob:cover'))
    expect(transport.request).toHaveBeenCalledWith(
      `/things/${boxes('41').id}/photos/${PHOTO}/thumbnail`,
      expect.objectContaining({ responseType: 'blob' }),
    )
    const photo = leading('Box 41').firstElementChild as HTMLElement
    expect(photo.style.getPropertyValue('--t-thumb-size')).toBe('32px')
    // No cover: a picture's placeholder, the same size, not the Thing's initials.
    expect(leading('Box 42').querySelector('img')).toBeNull()
    expect(leading('Box 42').querySelector('svg')).toBeTruthy()
    expect(leading('Box 42').textContent?.trim()).toBe('')
    expect(
      (leading('Box 42').firstElementChild as HTMLElement).style.getPropertyValue('--t-thumb-size'),
    ).toBe('32px')
    vi.mocked(URL.createObjectURL).mockRestore()
    vi.mocked(URL.revokeObjectURL).mockRestore()
  })
})

describe('Scan’s mode, the page’s first row', () => {
  const modes = () => document.querySelector<HTMLElement>('[aria-label="What a code does"]')!
  const card = (title: string) =>
    [...document.querySelectorAll<HTMLElement>('section, .ik-card, [class*="card"]')].find(
      (one) => one.querySelector('h2, h3')?.textContent?.trim() === title,
    )

  it('stands above the camera and Find a label, in neither card, and governs both', async () => {
    api.thingByAsset.mockResolvedValue(box())
    server.known.set(box().id, box())
    await open()
    const picker = modes()
    expect(picker.closest('.ik-card, [class*="card"]')).toBeNull()
    for (const title of ['Camera', 'Find a label']) {
      const below = card(title)!
      expect(
        picker.compareDocumentPosition(below) & Node.DOCUMENT_POSITION_FOLLOWING,
        title,
      ).toBeTruthy()
    }
    expect(button(document, 'Find')).toBeTruthy()
    ;(
      [...picker.querySelectorAll('[role="radio"]')].find((one) =>
        one.textContent?.includes('Scan several'),
      ) as HTMLElement
    ).click()
    await flushPromises()
    // Find a label now adds to the selection, as the camera does.
    expect(button(document, 'Add')).toBeTruthy()
    await typeAndFind('42')
    await vi.waitFor(() => expect(api.addToScanSession).toHaveBeenCalledOnce())
  })
})
