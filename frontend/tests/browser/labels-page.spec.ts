// The Labels page in Chromium with the kit's styles, over a fake API and a
// fake Niimbot in place of niimbluelib's Bluetooth client: two tabs (Print,
// Templates), the tab in the address, and no Back. Print is a workspace: what
// to print (each Thing with its cover photo, else its icon) and one "Print
// on" card holding where it goes, the printer (Connect, what it says of its
// battery and roll, Disconnect), the settings and the one Print with the
// count. Test label previews and prints a calibration label for the size; a
// browser without Web Bluetooth says so in the card; a 390 phone and a 1280
// screen keep the page their width, nothing in it cut at the edge.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { clearToasts, ConfirmHost, toasts } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} })),
  // The workspace's Things are numbered up to 000-040.
  blankNextAssetId: vi.fn(async () => ({ asset_id: 41, asset_label: '000-041' })),
  freeAssetIds: vi.fn(async (start: number, count: number) => ({
    items: Array.from({ length: count }, (_, at) => ({
      asset_id: start + at,
      asset_label: `000-${String(start + at).padStart(3, '0')}`,
    })),
  })),
  blanksPrinted: vi.fn(async () => ({ asset_id: 50, asset_label: '000-050' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

const printer = vi.hoisted(() => {
  const state = {
    tasks: [] as { density: number; totalPages: number }[],
    pages: [] as {
      rows: number
      cols: number
      rowsData: { rowNumber: number; rowDataBlack?: Uint8Array }[]
    }[],
    /** waitForFinished fails after the printer said this many pages were out. */
    finishError: null as Error | null,
    finishErrorAfter: 0,
    /** waitForFinished says this many pages are out, then waits until the print is canceled. */
    hangAfter: 0,
  }
  type Listener = (event: unknown) => void
  class FakeClient {
    private listeners = new Map<string, Set<Listener>>()
    protocol = {
      newPrintTask: (_name: string, options: { totalPages: number; density: number }) => {
        state.tasks.push({ density: options.density, totalPages: options.totalPages })
        return {
          printInit: async () => {},
          printPage: async (image: (typeof state.pages)[number]) => {
            state.pages.push({ rows: image.rows, cols: image.cols, rowsData: image.rowsData })
          },
          waitForPageFinished: async () => {},
          waitForFinished: async () => {
            if (state.hangAfter) {
              for (let page = 1; page <= state.hangAfter; page++)
                this.emit('printprogress', { page })
              return new Promise<void>(() => {})
            }
            const out = state.finishError ? state.finishErrorAfter : options.totalPages
            for (let page = 1; page <= out; page++) this.emit('printprogress', { page })
            if (state.finishError) throw state.finishError
          },
          printEnd: async () => true,
        }
      },
    }
    on(name: string, listener: Listener) {
      if (!this.listeners.has(name)) this.listeners.set(name, new Set())
      this.listeners.get(name)!.add(listener)
    }
    off(name: string, listener: Listener) {
      this.listeners.get(name)?.delete(listener)
    }
    emit(name: string, event: unknown) {
      for (const listener of this.listeners.get(name) ?? []) listener(event)
    }
    async connect() {
      return { deviceName: 'D11_H-G613000000', result: 1 }
    }
    async disconnect() {
      this.emit('disconnect', {})
    }
    getModelMetadata() {
      return { model: 'D11_H', dpi: 300, printheadPixels: 142, printDirection: 'left' }
    }
    getPrinterInfo() {
      return { batteryPercents: 75 }
    }
    getRfidInfo() {
      return { labelRfidInfo: { tagPresent: true, allPaper: 155, usedPaper: 35 } }
    }
    getHeartbeatData() {
      return { paperInserted: true, lidClosed: true }
    }
    getPrintTaskType() {
      return 'D110M_V4'
    }
  }
  return { state, FakeClient }
})
vi.mock('@mmote/niimbluelib', async (original) => ({
  ...(await original<typeof import('@mmote/niimbluelib')>()),
  NiimbotBluetoothClient: printer.FakeClient,
}))

import { CodeEditor } from '@inator3000/ui-kit/code-editor'
import { PrintError } from '@mmote/niimbluelib'
import { transport, workspaceStore } from '../../src/api/client'
import { clearImageCache } from '../../src/lib/files'
import { loadLabelFonts } from '../../src/lib/niimbot/label'
import { disconnectNiimbot } from '../../src/lib/niimbot/session'
import LabelsView from '../../src/views/things/LabelsView.vue'

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>

function withBluetooth(on: boolean) {
  Object.defineProperty(navigator, 'bluetooth', { value: on ? {} : undefined, configurable: true })
}
const button = (text: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )
const tabNamed = (text: string) =>
  [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )

async function labels(query: Record<string, string> = {}, width = 1280) {
  await page.viewport(width, 900)
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
  } as never)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/labels', query })
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

afterEach(async () => {
  vi.restoreAllMocks()
  clearImageCache()
  api.getThing.mockReset()
  await disconnectNiimbot()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
  clearToasts()
  printer.state.tasks = []
  printer.state.pages = []
  printer.state.finishError = null
  printer.state.hangAfter = 0
  api.blankNextAssetId.mockClear()
  api.blanksPrinted.mockClear()
  document.body.innerHTML = ''
  withBluetooth(false)
})

const things = ['Makita DHP482 cordless drill with a long name', 'Hex keys', 'Toolbox'].map(
  (name, at) => ({
    id: `019f0000-0000-7000-8000-00000000000${at + 1}`,
    name,
    asset_label: `000-00${at + 1}`,
    path: [{ id: '019f0000-0000-7000-8000-000000000100', name: 'Garage' }],
    children_count: at === 2 ? 3 : 0,
    // The first has a photo.
    cover:
      at === 0
        ? {
            id: 'p1',
            thumbnail_url: `/api/things/019f0000-0000-7000-8000-00000000000${at + 1}/photos/p1/thumbnail`,
            width: 40,
            height: 40,
          }
        : null,
  }),
)
const ids = things.map((one) => one.id).join(',')
function withThings() {
  api.getThing.mockImplementation(async (id: string) => things.find((one) => one.id === id))
}
async function photo() {
  const canvas = new OffscreenCanvas(40, 40)
  const context = canvas.getContext('2d')!
  context.fillStyle = '#c33'
  context.fillRect(0, 0, 40, 40)
  return canvas.convertToBlob({ type: 'image/png' })
}
const printCard = () => document.querySelector<HTMLElement>('aside[aria-label="Print"]')!
const buttonsIn = (root: ParentNode, text: string) =>
  [...root.querySelectorAll<HTMLButtonElement>('button')].filter(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )

/** A canvas's dots: black where darker than mid-grey. */
function dotsOf(canvas: HTMLCanvasElement) {
  const { width, height } = canvas
  const pixels = canvas.getContext('2d')!.getImageData(0, 0, width, height).data
  const black = (x: number, y: number) => pixels[(y * width + x) * 4]! < 128
  return { width, height, black }
}
/**
 * Each corner's square: how far in from the side edge and from the top or
 * bottom edge, and its side, read from the dots inward from that corner.
 */
function cornerSquares({ width, height, black }: ReturnType<typeof dotsOf>) {
  return (
    [
      [false, false],
      [true, false],
      [false, true],
      [true, true],
    ] as const
  ).map(([right, bottom]) => {
    const at = (x: number, y: number) =>
      black(right ? width - 1 - x : x, bottom ? height - 1 - y : y)
    let diagonal = 2
    while (diagonal < 60 && !at(diagonal, diagonal)) diagonal++
    let x = 2
    while (x < 60 && !at(x, diagonal + 1)) x++
    let y = 2
    while (y < 60 && !at(diagonal + 1, y)) y++
    let side = 0
    while (at(x + side, diagonal + 1)) side++
    return { x, y, side }
  })
}
/** The lengths of the black runs along row `y`, inside the frame. */
function runsAlong({ width, black }: ReturnType<typeof dotsOf>, y: number) {
  const runs: number[] = []
  let run = 0
  for (let x = 1; x < width - 1; x++) {
    if (black(x, y)) run++
    else if (run) {
      runs.push(run)
      run = 0
    }
  }
  return runs
}
async function testLabel(width: number) {
  return vi.waitFor(() => {
    const canvas = document.querySelector<HTMLCanvasElement>('canvas[data-testid="test-label"]')
    expect(canvas?.width).toBe(width)
    return canvas!
  })
}
/** What inside the page reaches past the screen's sides (cut, or the page scrolled sideways). */
function pastTheEdge(width: number) {
  const past: string[] = []
  for (const one of document.querySelectorAll<HTMLElement>('main *, #t-labels-panel *')) {
    const box = one.getBoundingClientRect()
    if (!box.width || !box.height) continue
    if (box.right > width + 0.5 || box.left < -0.5)
      past.push(`${one.tagName.toLowerCase()}.${one.className} ${Math.round(box.right)}`)
  }
  return past
}

it('the labels’ fonts, once loaded, have the Ukrainian letters and the symbols too', async () => {
  await loadLabelFonts()
  for (const text of ['Їґє', '°µ×→₴'])
    expect(document.fonts.check('600 24px Inter', text)).toBe(true)
})

describe('the Labels page', () => {
  it('opens on Print, its tabs Print and Templates, saying how to pick Things when none were named', async () => {
    withBluetooth(true)
    await labels()
    expect(
      [...document.querySelectorAll('[role="tab"]')].map((one) => one.textContent?.trim()),
    ).toEqual(['Print', 'Templates'])
    expect(tabNamed('Print')?.getAttribute('aria-selected')).toBe('true')
    expect(document.body.textContent).toContain('Nothing to print yet')
    tabNamed('Templates')!.click()
    await vi.waitFor(() => expect(document.body.textContent).toContain('Label templates'))
    expect(router.currentRoute.value.query.tab).toBe('templates')
    tabNamed('Print')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBeUndefined())
  })

  it('Add blank closed with Escape has the focus back on its button', async () => {
    // The next code takes a moment to read: the button was off meanwhile and lost the focus.
    const next = await api.blankNextAssetId()
    api.blankNextAssetId.mockImplementationOnce(async () => {
      await new Promise((resolve) => setTimeout(resolve, 120))
      return next
    })
    await labels()
    await vi.waitFor(() => expect(button('Add blank')).toBeDefined())
    button('Add blank')!.focus()
    await userEvent.keyboard('{Enter}')
    const open = () => document.querySelector('dialog[open][data-testid="labels-blanks"]')
    await vi.waitFor(() => expect(open()).not.toBeNull())
    await userEvent.keyboard('{Escape}')
    await vi.waitFor(() => expect(open()).toBeNull())
    expect(document.activeElement).toBe(button('Add blank'))
  })

  it('puts a row, a Thing’s or a blank label’s, where it is dragged, or moved with Alt+↑', async () => {
    withThings()
    await labels({ ids: `${things[0]!.id},${things[1]!.id},blank:41`, out: 'sheets' })
    const rows = () => [...document.querySelectorAll('[aria-label="To print"] [role="listitem"]')]
    const names = () => rows().map((one) => one.querySelector('strong')!.textContent)
    await vi.waitFor(() => expect(rows()).toHaveLength(3))
    const drag = async (from: number, to: number) => {
      const [start, end] = [from, to].map((at) => rows()[at]!.getBoundingClientRect())
      const mouse = (name: string, y: number, target: EventTarget = window) =>
        target.dispatchEvent(
          new PointerEvent(name, {
            bubbles: true,
            cancelable: true,
            pointerId: 1,
            pointerType: 'mouse',
            isPrimary: true,
            button: 0,
            clientX: start!.left + 80,
            clientY: y,
          }),
        )
      mouse('pointerdown', start!.top + 20, rows()[from]!.querySelector('strong')!)
      for (const y of [start!.top + 5, end!.top + 20, end!.top + 5]) {
        mouse('pointermove', y)
        await new Promise((resolve) => setTimeout(resolve, 60))
      }
      mouse('pointerup', end!.top + 5)
    }
    const [drill, keys] = [things[0]!.name, things[1]!.name]
    await drag(2, 0)
    await vi.waitFor(() => expect(names()).toEqual(['____', drill, keys]))
    await drag(2, 1)
    await vi.waitFor(() => expect(names()).toEqual(['____', keys, drill]))
    expect(router.currentRoute.value.query.ids).toBe(`blank:41,${things[1]!.id},${things[0]!.id}`)
    // The arrow alone scrolls the page; with Alt it moves the row, the focus staying on it.
    const link = () => rows()[names().indexOf(keys)]!.querySelector('a')!
    link().focus()
    await userEvent.keyboard('{ArrowUp}')
    await flushPromises()
    expect(names()).toEqual(['____', keys, drill])
    await userEvent.keyboard('{Alt>}{ArrowUp}{/Alt}')
    await vi.waitFor(() => expect(names()).toEqual([keys, '____', drill]))
    await vi.waitFor(() => expect(document.activeElement).toBe(link()))
  })

  it('has no Back, opened for some Things or from the menu', async () => {
    withBluetooth(true)
    withThings()
    await labels({ ids, out: 'niimbot' })
    await vi.waitFor(() => expect(document.body.textContent).toContain('Hex keys'))
    expect(button('Back')).toBeUndefined()
    expect(document.querySelector('[aria-label="Back"]')).toBeNull()
  })

  it('an old link to the Printer tab opens Print, the printer in its card', async () => {
    withBluetooth(true)
    await labels({ tab: 'printer' })
    expect(tabNamed('Print')?.getAttribute('aria-selected')).toBe('true')
    await vi.waitFor(() => expect(buttonsIn(printCard(), 'Connect')).toHaveLength(1))
  })

  it('shows each Thing to print with its cover photo, and its icon without one', async () => {
    withBluetooth(true)
    withThings()
    vi.spyOn(transport, 'request').mockResolvedValue((await photo()) as never)
    await labels({ ids, out: 'niimbot' })
    const rowsNow = () => [
      ...document.querySelectorAll<HTMLElement>('[aria-label="To print"] [role="listitem"]'),
    ]
    await vi.waitFor(
      () => {
        expect(rowsNow()).toHaveLength(3)
        const img = rowsNow()[0]!.querySelector('img')
        expect(img?.getAttribute('src')).toMatch(/^blob:/)
        expect(img?.naturalWidth).toBe(40)
      },
      { timeout: 3000 },
    )
    const rows = rowsNow()
    expect(transport.request).toHaveBeenCalled()
    // No photo: the icon, a Thing's or a place's.
    for (const row of rows.slice(1)) {
      expect(row.querySelector('img')).toBeNull()
      expect(row.querySelector('svg')).not.toBeNull()
    }
  })

  it('has one Print, the count in it alone, for the Niimbot and for sheets', async () => {
    withBluetooth(true)
    withThings()
    const browserPrint = vi.spyOn(window, 'print').mockImplementation(() => {})
    await labels({ ids, out: 'niimbot' })
    // Print waits for a printer: disabled until Connect.
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    expect(button('Print 3 labels')?.disabled).toBe(true)
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Print 3 labels')?.disabled).toBe(false))
    const prints = () =>
      [...document.querySelectorAll<HTMLButtonElement>('#t-labels-panel button')].filter(
        (one) => one.checkVisibility() && /^Print\b/.test(one.textContent?.trim() ?? ''),
      )
    expect(prints()).toHaveLength(1)
    // The count is said once: in the button.
    const saying = (text: RegExp) =>
      [...document.querySelectorAll<HTMLElement>('#t-labels-panel *')].filter(
        (one) => !one.children.length && one.checkVisibility() && text.test(one.textContent ?? ''),
      )
    expect(saying(/\b3 labels\b/)).toHaveLength(1)

    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(printer.state.pages).toHaveLength(3)

    const sheets = [...printCard().querySelectorAll<HTMLElement>('button, [role="radio"]')].find(
      (one) => one.textContent?.trim() === 'Sheets & PDF',
    )!
    sheets.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.out).toBe('sheets'))
    await flushPromises()
    expect(prints().map((one) => one.textContent?.trim())).toEqual(['Print 3 labels'])
    expect(saying(/\b3 labels\b/)).toHaveLength(1)
    button('Print 3 labels')!.click()
    expect(browserPrint).toHaveBeenCalledOnce()
  })

  it('prints blank labels on the Niimbot and has the server start the next Add blank past the highest printed', async () => {
    withBluetooth(true)
    await labels({ ids: 'blank:41,blank:42,blank:43', out: 'niimbot' })
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Print 3 labels')?.disabled).toBe(false))
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(printer.state.pages).toHaveLength(3)
    await vi.waitFor(() => expect(api.blanksPrinted.mock.calls).toEqual([[43]]))
  })

  it('a Niimbot print that stops part way has the server start past the blank labels that came out', async () => {
    withBluetooth(true)
    printer.state.finishError = new PrintError('Print error 2: LackPaper', 2)
    printer.state.finishErrorAfter = 2
    await labels({ ids: 'blank:41,blank:42,blank:43', out: 'niimbot' })
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Print 3 labels')?.disabled).toBe(false))
    button('Print 3 labels')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text)).toContain(
        'The printer is out of labels. Put in a new roll.',
      ),
    )
    await vi.waitFor(() => expect(api.blanksPrinted.mock.calls).toEqual([[42]]))
  })

  it('a Niimbot print canceled part way has the server start past the blank labels that came out', async () => {
    withBluetooth(true)
    printer.state.hangAfter = 1
    await labels({ ids: 'blank:41,blank:42,blank:43', out: 'niimbot' })
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Print 3 labels')?.disabled).toBe(false))
    button('Print 3 labels')!.click()
    const progress = await vi.waitFor(() => {
      const found = document.querySelector<HTMLElement>('[data-testid="niimbot-progress"]')
      expect(found).not.toBeNull()
      return found!
    })
    await vi.waitFor(() => expect(progress.textContent).toMatch(/1 of 3|Printing/))
    buttonsIn(progress, 'Cancel')[0]!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printing canceled.'))
    await vi.waitFor(() => expect(api.blanksPrinted.mock.calls).toEqual([[41]]))
  })

  it('checks the blank labels again before the Niimbot prints the rest of a print that stopped', async () => {
    withBluetooth(true)
    printer.state.finishError = new PrintError('Print error 2: LackPaper', 2)
    printer.state.finishErrorAfter = 2
    await labels({ ids: 'blank:41,blank:42,blank:43', out: 'niimbot' })
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Print 3 labels')?.disabled).toBe(false))
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(api.blanksPrinted.mock.calls).toEqual([[42]]))
    printer.state.finishError = null
    // Meanwhile another device printed 000-043: Add blank is at 000-044.
    api.blankNextAssetId.mockResolvedValueOnce({ asset_id: 44, asset_label: '000-044' })
    const pages = printer.state.pages.length
    await vi.waitFor(() => expect(button('Print the 1 not printed')).toBeDefined())
    button('Print the 1 not printed')!.click()
    const asked = await vi.waitFor(() => {
      const found = document.querySelector<HTMLElement>(
        'dialog[open][data-testid="labels-blanks-out"]',
      )
      expect(found).not.toBeNull()
      return found!
    })
    expect(asked.textContent).toContain('000-043 is below 000-044, the next blank code')
    buttonsIn(asked, 'Cancel')[0]!.click()
    await flushPromises()
    expect(printer.state.pages).toHaveLength(pages)
  })

  it('connects the printer in the Print on card, says which it is, its battery and labels left, and disconnects', async () => {
    withBluetooth(true)
    withThings()
    await labels({ ids, out: 'niimbot' })
    const card = printCard()
    await vi.waitFor(() => expect(buttonsIn(card, 'Connect')).toHaveLength(1))
    // Connect is in the card alone.
    expect(buttonsIn(document, 'Connect')).toHaveLength(1)
    expect(card.textContent).toContain('Print on')
    expect(card.querySelector('[data-testid="niimbot-printer"]')?.textContent).toContain(
      'No printer connected',
    )
    buttonsIn(card, 'Connect')[0]!.click()
    await vi.waitFor(() => expect(buttonsIn(card, 'Disconnect')).toHaveLength(1))
    const status = card.querySelector('[data-testid="niimbot-printer"]')!.textContent
    expect(status).toContain('D11_H')
    expect(status).toContain('D11_H-G613000000')
    expect(status).toContain('Battery 75%')
    expect(status).toContain('120/155 labels')
    expect(buttonsIn(document, 'Disconnect')).toHaveLength(1)
    // The labels and density are out of the card, behind Printer settings.
    expect(document.querySelectorAll('[aria-label="Density"]')).toHaveLength(0)
    expect(card.querySelectorAll('[aria-label="Labels"]')).toHaveLength(0)
    buttonsIn(card, 'Printer settings')[0]!.click()
    await vi.waitFor(() =>
      expect(document.querySelectorAll('[aria-label="Density"]')).toHaveLength(1),
    )
    expect(document.querySelectorAll('select[aria-label="Labels"]')).toHaveLength(1)
    // Include workspace too, off by default: the smaller code.
    const include = [...document.querySelectorAll('label')].find(
      (one) => one.textContent?.trim() === 'Include workspace',
    )!
    expect(document.getElementById(include.htmlFor)!.getAttribute('aria-checked')).toBe('false')
    button('Done')!.click()
    buttonsIn(card, 'Disconnect')[0]!.click()
    await vi.waitFor(() =>
      expect(card.querySelector('[data-testid="niimbot-printer"]')?.textContent).toContain(
        'No printer connected',
      ),
    )
  })

  it('Test label shows the calibration label for the size before it prints it with the density', async () => {
    withBluetooth(true)
    await labels({ out: 'niimbot' })
    // Test label and Printer settings are there only once a printer is connected.
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    expect(button('Test label')).toBeUndefined()
    expect(button('Printer settings')).toBeUndefined()
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
    button('Printer settings')!.click()
    const density = await vi.waitFor(() => {
      const found = document.querySelector('[aria-label="Density"]')
      expect(found).not.toBeNull()
      return found!
    })
    ;[...density.querySelectorAll<HTMLElement>('button, [role="radio"]')]
      .find((one) => one.textContent?.trim() === '5')!
      .click()
    await flushPromises()
    button('Done')!.click()
    await flushPromises()
    button('Test label')!.click()
    // 40 × 12 mm at 300 dpi: 472 × 142 dots.
    const canvas = await testLabel(472)
    expect(canvas.height).toBe(142)
    const dots = dotsOf(canvas)
    // A frame at the very edge, all round.
    expect([
      dots.black(0, 71),
      dots.black(471, 71),
      dots.black(236, 0),
      dots.black(236, 141),
    ]).toEqual([true, true, true, true])
    // A square in each corner, the same size and the same distance in from both edges at all four.
    const corners = cornerSquares(dots)
    const first = corners[0]!
    expect(first.x).toBeGreaterThan(2)
    expect(first.side).toBeGreaterThanOrEqual(8)
    for (const one of corners) expect(one).toEqual({ x: first.x, y: first.x, side: first.side })
    // Down the middle, lines 1, 2, 3 and 4 dots wide first.
    expect(runsAlong(dots, 71).slice(0, 4)).toEqual([1, 2, 3, 4])

    button('Print test label')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text)).toContain('Printed the test label.'),
    )
    expect(printer.state.tasks).toEqual([{ density: 5, totalPages: 1 }])
    // One 40 mm label: 472 rows of dots.
    expect(printer.state.pages.map((one) => one.rows)).toEqual([472])
  })

  it('Print offset in Printer settings moves the test label, as previewed and as printed, and is kept', async () => {
    withBluetooth(true)
    await labels({ out: 'niimbot' })
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
    button('Printer settings')!.click()
    const across = await vi.waitFor(() => {
      const found = document.querySelector<HTMLInputElement>('input[aria-label="Across"]')
      expect(found).not.toBeNull()
      return found!
    })
    expect(across.value).toBe('0')
    expect(document.body.textContent).toContain('Frame cut off at the top? Increase Across.')
    across.value = '2'
    across.dispatchEvent(new Event('input', { bubbles: true }))
    across.dispatchEvent(new Event('change', { bubbles: true }))
    await flushPromises()
    button('Done')!.click()
    await flushPromises()
    button('Test label')!.click()
    const dots = dotsOf(await testLabel(472))
    // The frame's top line two dots down, the rows above it blank; its
    // bottom line moved off the label.
    expect([dots.black(236, 0), dots.black(236, 1), dots.black(236, 2)]).toEqual([
      false,
      false,
      true,
    ])
    expect(dots.black(236, 141)).toBe(false)
    expect([dots.black(0, 71), dots.black(471, 71)]).toEqual([true, true])
    // The corner squares two dots further from the top edge than from the
    // side, and two nearer the bottom: the first run of 8 dots or more each way.
    const square = (cells: boolean[]) => {
      let at = 0
      while (at < cells.length) {
        let run = 0
        while (cells[at + run]) run++
        if (run >= 8) return at
        at += run + 1
      }
      return -1
    }
    const column = (x: number) => Array.from({ length: 142 }, (_, y) => dots.black(x, y))
    const inset = square(Array.from({ length: 60 }, (_, x) => dots.black(x, 30)))
    expect(inset).toBeGreaterThan(2)
    expect(square(column(inset + 2))).toBe(inset + 2)
    expect(square(column(inset + 2).reverse())).toBe(inset - 2)

    button('Print test label')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text)).toContain('Printed the test label.'),
    )
    // As printed: the label turned for the printhead, a row of it each 40 mm
    // dot; the frame's top line at printhead dot 139 (two in from 141), none at 141.
    const row = printer.state.pages[0]!.rowsData.find((one) => one.rowNumber === 236)!
    const dot = (at: number) => !!(row.rowDataBlack![at >> 3]! & (0x80 >> (at & 7)))
    expect([dot(141), dot(140), dot(139)]).toEqual([false, false, true])

    // Kept on the device: the next visit opens with it.
    wrapper!.unmount()
    wrapper = undefined
    document.body.innerHTML = ''
    await labels({ out: 'niimbot' })
    await vi.waitFor(() => expect(button('Printer settings')).toBeDefined())
    button('Printer settings')!.click()
    await vi.waitFor(() =>
      expect(document.querySelector<HTMLInputElement>('input[aria-label="Across"]')?.value).toBe(
        '2',
      ),
    )
  })

  it('draws the test label for the label size chosen', async () => {
    withBluetooth(true)
    localStorage.setItem('thinginator.niimbot.settings', JSON.stringify({ sizeId: '12x22' }))
    await labels({ out: 'niimbot' })
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Test label')).toBeDefined())
    button('Test label')!.click()
    // 22 mm at 300 dpi: 260 dots.
    const dots = dotsOf(await testLabel(260))
    const corners = cornerSquares(dots)
    for (const one of corners) expect(one).toEqual(corners[0])
    expect(document.body.textContent).toContain('22 × 12 mm')
  })

  it('draws the test label whole across once the printer is gone, at 300 dpi', async () => {
    withBluetooth(true)
    localStorage.setItem(
      'thinginator.niimbot.settings',
      JSON.stringify({ sizeId: 'custom', customAcross: 20, customAlong: 40 }),
    )
    await labels({ out: 'niimbot' })
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Test label')).toBeDefined())
    button('Test label')!.click()
    // The D11_H connected: its 142-dot head of the 20 mm.
    expect((await testLabel(472)).height).toBe(142)
    // None now: all 20 mm, 236 dots, for whichever printer connects next.
    await disconnectNiimbot()
    await vi.waitFor(() =>
      expect(
        document.querySelector<HTMLCanvasElement>('canvas[data-testid="test-label"]')?.height,
      ).toBe(236),
    )
    expect(document.body.textContent).toContain('40 × 20 mm · 300 dpi')
  })

  it('draws the built-in templates for a 60 × 40 mm label whole with no printer connected', async () => {
    withBluetooth(true)
    localStorage.setItem(
      'thinginator.niimbot.settings',
      JSON.stringify({ sizeId: 'custom', customAcross: 60, customAlong: 40 }),
    )
    await labels({ tab: 'templates' })
    const rows = () =>
      [...document.querySelectorAll('.t-templates__copy')].map((row) => ({
        name: row.querySelector('strong')?.textContent?.trim(),
        canvas: row.querySelector('canvas'),
      }))
    await vi.waitFor(() =>
      expect(rows().find((one) => one.name === 'QR + code')?.canvas).toBeTruthy(),
    )
    const { canvas } = rows().find((one) => one.name === 'QR + code')!
    // 60 mm across at 300 dpi, and "QR + code" laid out across all of it.
    expect([canvas!.width, canvas!.height]).toEqual([472, 709])
    const dots = dotsOf(canvas!)
    const lowest = Array.from({ length: 709 }, (_, y) => y).filter((y) =>
      Array.from({ length: 472 }, (_, x) => x).some((x) => dots.black(x, y)),
    )
    expect(lowest.at(-1)).toBeGreaterThan(600)
  })

  it('in a browser without Web Bluetooth, the Print on card says so for the Niimbot; sheets still print', async () => {
    withBluetooth(false)
    withThings()
    await labels({ ids, out: 'niimbot' })
    await vi.waitFor(() =>
      expect(
        printCard().querySelector('[data-testid="niimbot-unsupported"]')?.textContent,
      ).toContain('Web Bluetooth'),
    )
    expect(button('Connect')).toBeUndefined()
    expect(button('Print 3 labels')?.disabled).toBe(true)
  })

  it('asks before another tab, Labels in the menu, another page or a reload drops a template’s changes not saved', async () => {
    withBluetooth(true)
    await labels({ tab: 'templates' })
    const newTemplate = await vi.waitFor(() => {
      const found = button('New template')
      expect(found).toBeDefined()
      return found!
    })
    newTemplate.click()
    const editor = await vi.waitFor(() => {
      const found = wrapper!.findComponent(CodeEditor)
      expect(found.exists()).toBe(true)
      return found
    })
    editor.vm.$emit('update:modelValue', 'name: Box\nsize: 12x40\nitems: []\n')
    await flushPromises()
    // The menu's Labels: the same page, the query alone changes.
    void router.push('/labels')
    await vi.waitFor(() => expect(document.body.textContent).toContain('Discard changes?'))
    button('Keep editing')!.click()
    await vi.waitFor(() => expect(button('Keep editing')).toBeUndefined())
    expect(router.currentRoute.value.query.tab).toBe('templates')
    expect(wrapper!.findComponent(CodeEditor).props('modelValue')).toContain('name: Box')
    // A reload or closing the tab: the browser asks.
    const unload = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(unload)
    expect(unload.defaultPrevented).toBe(true)
    // Another page.
    void router.push('/things')
    await vi.waitFor(() => expect(document.body.textContent).toContain('Discard changes?'))
    button('Keep editing')!.click()
    await vi.waitFor(() => expect(button('Keep editing')).toBeUndefined())
    expect(router.currentRoute.value.path).toBe('/labels')
    expect(wrapper!.findComponent(CodeEditor).props('modelValue')).toContain('name: Box')
    tabNamed('Print')!.click()
    await vi.waitFor(() => expect(button('Discard')).toBeDefined())
    button('Discard')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBeUndefined())
  })

  it('keeps the labels being printed when the Templates tab opens from the Niimbot print', async () => {
    withBluetooth(true)
    api.getThing.mockImplementation(async (id: string) => ({
      id,
      name: 'Drill',
      asset_label: '000-001',
      path: [],
    }))
    const id = '019f0000-0000-7000-8000-000000000001'
    await labels({ ids: id, format: 'a4-3x8', out: 'niimbot' })
    await vi.waitFor(() => expect(document.querySelector('[aria-label="Template"]')).not.toBeNull())
    // The print card has no Templates… of its own: the tab above is the way there.
    expect(button('Templates…')).toBeUndefined()
    tabNamed('Templates')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBe('templates'))
    expect(router.currentRoute.value.query).toMatchObject({ ids: id, format: 'a4-3x8' })
  })

  for (const width of [390, 1280]) {
    it(`opens each Thing to print from its row, Remove beside the link, not in it, on a ${width} screen`, async () => {
      withThings()
      await labels({ ids, out: 'sheets' }, width)
      await vi.waitFor(() => expect(document.body.textContent).toContain('Hex keys'))
      const rows = [
        ...document.querySelectorAll<HTMLElement>('[aria-label="To print"] [role="listitem"]'),
      ]
      expect(rows).toHaveLength(3)
      for (const [at, row] of rows.entries()) {
        const link = row.querySelector<HTMLAnchorElement>('a')!
        expect(link.getAttribute('href')).toBe(`/things/${things[at]!.id}`)
        expect(link.textContent).toContain(things[at]!.name.slice(0, 20))
        const remove = buttonsIn(row, `Remove ${things[at]!.name}`)[0]!
        expect(link.contains(remove)).toBe(false)
        // A finger on the row's text opens it; the × is its own target, apart from the link.
        const [linkBox, removeBox] = [link.getBoundingClientRect(), remove.getBoundingClientRect()]
        expect(removeBox.left).toBeGreaterThanOrEqual(linkBox.right - 0.5)
        expect(removeBox.width).toBeGreaterThanOrEqual(28)
      }
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
      if (import.meta.env.VITE_SHOT)
        await page.screenshot({ path: `${import.meta.env.VITE_SHOT}/queue-rows-${width}.png` })
    })

    it(`adds blank labels to To print on a ${width} screen: their codes shown first, their rows open nothing, each removable`, async () => {
      withThings()
      await labels({ ids: things[1]!.id, out: 'sheets' }, width)
      await vi.waitFor(() => expect(button('Add blank')).toBeDefined())
      button('Add blank')!.click()
      const dialog = await vi.waitFor(() => {
        const open = document.querySelector<HTMLElement>(
          'dialog[open][data-testid="labels-blanks"]',
        )
        expect(open).not.toBeNull()
        return open!
      })
      const count = [...dialog.querySelectorAll<HTMLElement>('.ik-field')]
        .find((one) => one.querySelector('.ik-field__label')?.textContent?.trim() === 'How many')!
        .querySelector('input')!
      count.focus()
      count.value = '2'
      count.dispatchEvent(new Event('input', { bubbles: true }))
      count.dispatchEvent(new Event('change', { bubbles: true }))
      count.blur()
      await vi.waitFor(() =>
        expect(dialog.querySelector('[data-testid="labels-blanks-codes"]')?.textContent).toContain(
          'Codes 000-041, 000-042',
        ),
      )
      await new Promise((done) => setTimeout(done, 300))
      for (const one of dialog.querySelectorAll('button, input')) {
        const box = one.getBoundingClientRect()
        expect(box.left).toBeGreaterThanOrEqual(0)
        expect(box.right).toBeLessThanOrEqual(width)
        expect(box.bottom).toBeLessThanOrEqual(900)
      }
      if (import.meta.env.VITE_SHOT)
        await page.screenshot({ path: `${import.meta.env.VITE_SHOT}/blanks-dialog-${width}.png` })
      buttonsIn(dialog, 'Add 2 blank labels')[0]!.click()

      const rows = await vi.waitFor(() => {
        const found = [
          ...document.querySelectorAll<HTMLElement>('[aria-label="To print"] [role="listitem"]'),
        ]
        expect(found).toHaveLength(3)
        return found
      })
      expect(rows[0]!.querySelector('a')?.getAttribute('href')).toBe(`/things/${things[1]!.id}`)
      for (const [at, row] of rows.slice(1).entries()) {
        const label = `000-04${at + 1}`
        expect(row.querySelector('a')).toBeNull()
        expect(row.textContent).toContain('____')
        expect(row.textContent).toContain(label)
        expect(row.textContent).toContain('Blank label')
        const remove = buttonsIn(row, `Remove blank label ${label}`)[0]!
        const box = remove.getBoundingClientRect()
        expect(box.width).toBeGreaterThanOrEqual(28)
        expect(box.right).toBeLessThanOrEqual(width)
      }
      expect(button('Print 3 labels')).toBeDefined()
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
      if (import.meta.env.VITE_SHOT)
        await page.screenshot({ path: `${import.meta.env.VITE_SHOT}/blanks-rows-${width}.png` })
    })

    it(`says the most under How many on a ${width} screen when more is typed: letters and a fourth digit are not taken, Add waits`, async () => {
      withThings()
      await labels({ ids: things[1]!.id, out: 'sheets' }, width)
      await vi.waitFor(() => expect(button('Add blank')).toBeDefined())
      button('Add blank')!.click()
      const dialog = await vi.waitFor(() => {
        const open = document.querySelector<HTMLElement>(
          'dialog[open][data-testid="labels-blanks"]',
        )
        expect(open).not.toBeNull()
        return open!
      })
      const count = dialog.querySelector<HTMLInputElement>('[data-testid="labels-blanks-count"]')!
      await userEvent.fill(count, '')
      // Typed key by key, like a fumbled 324324234: only digits, and no more than 499 has.
      await userEvent.type(count, '8x4.3-324')
      expect(count.value).toBe('843')
      await userEvent.tab()
      expect(count.value).toBe('843')
      const error = dialog.querySelector<HTMLElement>('.ik-field__error')!
      expect(error.textContent?.trim()).toBe('At most 499: the list holds 500 labels and has 1.')
      expect(count.getAttribute('aria-invalid')).toBe('true')
      const add = buttonsIn(dialog, 'Add')[0]!
      expect(add.disabled).toBe(true)
      expect(dialog.querySelector('[data-testid="labels-blanks-codes"]')).toBeNull()
      // Measured where the sheet comes to rest, not while it still slides up.
      await Promise.all(document.getAnimations().map((one) => one.finished))
      for (const one of [error, count, add]) {
        const box = one.getBoundingClientRect()
        expect(box.left).toBeGreaterThanOrEqual(0)
        expect(box.right).toBeLessThanOrEqual(width)
        expect(box.bottom).toBeLessThanOrEqual(900)
      }
      if (import.meta.env.VITE_SHOT)
        await page.screenshot({ path: `${import.meta.env.VITE_SHOT}/blanks-over-${width}.png` })
    })

    it(`asks, on a ${width} screen, whether Things arriving are added to the ones remembered`, async () => {
      withThings()
      localStorage.setItem(
        'thinginator.labels.queue.7',
        JSON.stringify([things[0]!.id, things[1]!.id]),
      )
      await labels({ ids: things[2]!.id, out: 'sheets' }, width)
      const dialog = await vi.waitFor(() => {
        const open = document.querySelector<HTMLElement>(
          'dialog[open][data-testid="labels-arriving"]',
        )
        expect(open?.textContent).toContain('You already have 2 labels to print')
        return open!
      })
      await new Promise((done) => setTimeout(done, 300))
      const answers = ['Keep', 'Replace', 'Add'].map((text) => buttonsIn(dialog, text)[0]!)
      for (const one of answers) {
        const box = one.getBoundingClientRect()
        expect(box.width).toBeGreaterThan(0)
        expect(box.left).toBeGreaterThanOrEqual(0)
        expect(box.right).toBeLessThanOrEqual(width)
        expect(box.bottom).toBeLessThanOrEqual(900)
      }
      if (import.meta.env.VITE_SHOT)
        await page.screenshot({ path: `${import.meta.env.VITE_SHOT}/queue-dialog-${width}.png` })
      answers[2]!.click()
      await vi.waitFor(() =>
        expect(router.currentRoute.value.query.ids).toBe(things.map((one) => one.id).join(',')),
      )
    })

    for (const [state, query] of [
      ['Niimbot, the printer connected', { ids, out: 'niimbot' }],
      ['nothing to print yet', { out: 'niimbot' }],
      ['Sheets & PDF', { ids, out: 'sheets' }],
      ['Templates', { tab: 'templates' }],
    ] as const) {
      it(`keeps a ${width} screen's page its width, nothing cut at its side: ${state}`, async () => {
        withBluetooth(true)
        withThings()
        await labels({ ...query }, width)
        await vi.waitFor(() =>
          expect(document.querySelector('#t-labels-panel')?.textContent?.length).toBeGreaterThan(
            40,
          ),
        )
        if (state.startsWith('Niimbot')) {
          await vi.waitFor(() => expect(button('Connect')).toBeDefined())
          button('Connect')!.click()
          await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
          await vi.waitFor(() =>
            expect(document.querySelectorAll('canvas.t-niimbot__label')).toHaveLength(3),
          )
        }
        await flushPromises()
        // The sheets' preview fits itself to the card once the card is measured.
        await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
        expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
        expect(pastTheEdge(width)).toEqual([])
      })
    }
  }
})
