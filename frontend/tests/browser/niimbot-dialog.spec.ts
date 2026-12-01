// Printing on a Niimbot from the Labels page's Print tab, in Chromium with
// the kit's styles, over a fake printer in place of niimbluelib's Bluetooth
// client: a browser without Web Bluetooth gets a notice instead of the
// print; with it, each label's dots show as they print (one canvas pixel a
// printer dot), Print connects first and prints the batch with its progress,
// the connection stays with its battery and a Disconnect, a printer error is
// a toast to act on, and a print that stopped part way (a failure, Cancel)
// says which labels did not print and prints just those again. A label
// size starts with the template last picked for it in the workspace (kept
// by the server), a viewer's pick kept for the visit only. "3 per label"
// prints three Things a label, each copy in a slot of its own, the last
// label's spare slots blank, and says what did not print by Thing.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { clearToasts, ConfirmHost, toasts } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import jsQR from 'jsqr'

// The server's label templates' `defaults`, by workspace.
const server = vi.hoisted(() => ({
  workspace: '7',
  defaults: new Map<string, Record<string, string>>(),
}))
const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  labelTemplates: vi.fn(async () => ({
    items: [],
    defaults: { ...server.defaults.get(server.workspace) },
  })),
  setLabelTemplateDefault: vi.fn(async (key: string, ref: string | null) => {
    const defaults = { ...server.defaults.get(server.workspace) }
    if (ref) defaults[key] = ref
    else delete defaults[key]
    server.defaults.set(server.workspace, defaults)
    return { items: [], defaults }
  }),
  issueAssetIds: vi.fn(async (through: number) => ({ asset_id: through + 1, asset_label: '' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

const printer = vi.hoisted(() => {
  const state = {
    pages: [] as { rows: number; cols: number }[],
    /** How many of each page the printer was asked for. */
    quantities: [] as number[],
    /** Each page's dots as sent: a row a dot along the label, `cols` dots across it. */
    dots: [] as { rows: number; cols: number; data: Uint8Array }[],
    initError: null as Error | null,
    /** The printer's model and its head, as the connected printer reports them. */
    model: 'D11_H',
    dpi: 300,
    printheadPixels: 142,
    /** False: a model niimbluelib does not know, no metadata for it. */
    meta: true,
    /** The name the printer advertises. */
    deviceName: 'D11_H-G613000000',
    /** waitForFinished never settles: printing until cancelled. */
    hang: false,
    /** waitForFinished says this many pages are out, then fails with finishError. */
    failAfter: 0,
    finishError: null as Error | null,
  }
  type Listener = (event: unknown) => void
  class FakeClient {
    private listeners = new Map<string, Set<Listener>>()
    protocol = {
      newPrintTask: (_name: string, options: { totalPages: number }) => ({
        printInit: async () => {
          if (state.initError) throw state.initError
        },
        printPage: async (
          image: {
            rows: number
            cols: number
            rowsData: { dataType: string; repeat: number; rowDataBlack?: Uint8Array }[]
          },
          quantity: number,
        ) => {
          state.pages.push({ rows: image.rows, cols: image.cols })
          state.quantities.push(quantity)
          // The encoder's rows back to dots: a blank or a packed row, repeated.
          const data = new Uint8Array(image.rows * image.cols)
          let row = 0
          for (const one of image.rowsData) {
            if (one.dataType === 'check') continue
            for (let again = 0; again < one.repeat; again++, row++) {
              if (one.dataType !== 'pixels') continue
              for (let col = 0; col < image.cols; col++)
                data[row * image.cols + col] = (one.rowDataBlack![col >> 3]! >> (7 - (col & 7))) & 1
            }
          }
          state.dots.push({ rows: image.rows, cols: image.cols, data })
        },
        waitForPageFinished: async () => {},
        waitForFinished: async () => {
          if (state.finishError) {
            for (let page = 1; page <= state.failAfter; page++) this.emit('printprogress', { page })
            const error = state.finishError
            state.finishError = null
            throw error
          }
          if (state.hang) {
            this.emit('printprogress', { page: 1 })
            return new Promise<void>(() => {})
          }
          for (let page = 1; page <= options.totalPages; page++)
            this.emit('printprogress', { page })
        },
        printEnd: async () => true,
      }),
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
      return { deviceName: state.deviceName, result: 1 }
    }
    async disconnect() {
      this.emit('disconnect', {})
    }
    getModelMetadata() {
      if (!state.meta) return undefined
      return {
        model: state.model,
        dpi: state.dpi,
        printheadPixels: state.printheadPixels,
        printDirection: 'left',
      }
    }
    getPrinterInfo() {
      return { batteryPercents: 75 }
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

import { PrintError } from '@mmote/niimbluelib'
import { workspaceStore } from '../../src/api/client'
import { disconnectNiimbot } from '../../src/lib/niimbot/session'
import { useNiimbotSettings } from '../../src/lib/niimbot/settings'
import LabelsView from '../../src/views/things/LabelsView.vue'

const things = Array.from({ length: 3 }, (_, i) => ({
  id: `019f0000-0000-7000-8000-${String(i).padStart(12, '0')}`,
  name: `Thing ${i + 1}`,
  asset_label: `000-${String(i + 1).padStart(3, '0')}`,
  path: [],
}))
/** The Things on the page: the three, or as many as a test lists. */
let listed = things
let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>

function withBluetooth(on: boolean) {
  Object.defineProperty(navigator, 'bluetooth', { value: on ? {} : undefined, configurable: true })
}

async function labelPage(width = 1280, { workspace = '7', role = 'owner' } = {}) {
  await page.viewport(width, 900)
  server.workspace = workspace
  workspaceStore.sync({
    workspaces: [{ id: workspace, name: 'Home', kind: 'personal', role }],
    default_workspace_id: workspace,
  } as never)
  api.getThing.mockImplementation(async (id: string) => listed.find((one) => one.id === id))
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({
    path: '/labels',
    query: { ids: listed.map((one) => one.id).join(','), out: 'niimbot' },
  })
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await vi.waitFor(() => expect(document.querySelector('.t-labels-print .t-label')).not.toBeNull())
  await flushPromises()
}

const button = (text: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )

const tabNamed = (text: string) =>
  [...document.querySelectorAll<HTMLElement>('[role="tab"]')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )

/** Print waits for a printer: Connect first, as on the page. */
async function connectPrinter() {
  button('Connect')!.click()
  await vi.waitFor(() => expect(button('Print 3 labels')?.disabled).toBe(false))
}

const templateSelect = () =>
  document.querySelector<HTMLSelectElement>('#t-labels-panel select[aria-label="Template"]')!
const templateChosen = () => templateSelect()?.selectedOptions[0]?.textContent?.trim()
// The printer panel is a chunk of its own and its templates come with it,
// after the page's labels: wait for the template asked for, not just a tick.
async function chooseTemplate(label: string) {
  const option = await vi.waitFor(() => {
    const found = [...(templateSelect()?.options ?? [])].find(
      (one) => one.textContent?.trim() === label,
    )
    expect(found, `the template "${label}"`).toBeTruthy()
    return found as HTMLOptionElement
  })
  const select = templateSelect()
  select.value = option.value
  select.dispatchEvent(new Event('change'))
  await flushPromises()
}

async function openDialog() {
  await vi.waitFor(() =>
    expect(document.querySelectorAll('canvas.t-niimbot__label')).toHaveLength(3),
  )
}

afterEach(async () => {
  await disconnectNiimbot()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
  clearToasts()
  listed = things
  Object.assign(printer.state, {
    pages: [],
    quantities: [],
    dots: [],
    initError: null,
    model: 'D11_H',
    dpi: 300,
    printheadPixels: 142,
    meta: true,
    deviceName: 'D11_H-G613000000',
    hang: false,
    failAfter: 0,
    finishError: null,
  })
  document.body.innerHTML = ''
  withBluetooth(false)
  server.defaults.clear()
  api.setLabelTemplateDefault.mockClear()
})

describe('Print on Niimbot', () => {
  it('says what it needs, and prints nothing, in a browser without Bluetooth', async () => {
    withBluetooth(false)
    await labelPage()
    await vi.waitFor(() =>
      expect(document.querySelector('[data-testid="niimbot-unsupported"]')?.textContent).toContain(
        'Web Bluetooth',
      ),
    )
    expect(button('Print 3 labels')?.disabled).toBe(true)
  })

  for (const bluetooth of [true, false]) {
    it(`leaves a 390 phone's label page its width ${bluetooth ? 'with the print' : 'with the notice'}`, async () => {
      withBluetooth(bluetooth)
      await labelPage(390)
      await vi.waitFor(() => expect(button('Print 3 labels')).toBeDefined())
      await flushPromises()
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
      for (const one of document.querySelectorAll('#t-labels-panel button')) {
        expect(one.getBoundingClientRect().right).toBeLessThanOrEqual(390)
      }
    })
  }

  it('starts a label size with the template last picked for it in the workspace, on any device', async () => {
    withBluetooth(true)
    await labelPage(1280, { workspace: '71' })
    await openDialog()
    expect(templateChosen()).toBe('QR + code')
    await chooseTemplate('Big code')
    expect(templateChosen()).toBe('Big code')
    await vi.waitFor(() =>
      expect(api.setLabelTemplateDefault).toHaveBeenCalledWith('12x40', 'builtin:big-code'),
    )

    // Another workspace starts with its own; this one, read anew on a device
    // that kept nothing, with the pick.
    wrapper!.unmount()
    localStorage.clear()
    await labelPage(1280, { workspace: '72' })
    await openDialog()
    expect(templateChosen()).toBe('QR + code')
    wrapper!.unmount()
    await labelPage(1280, { workspace: '71' })
    await openDialog()
    await vi.waitFor(() => expect(templateChosen()).toBe('Big code'))
    expect(api.setLabelTemplateDefault).toHaveBeenCalledTimes(1)
  })

  it('keeps a viewer’s pick for the visit, not for the workspace', async () => {
    withBluetooth(true)
    await labelPage(1280, { workspace: '73', role: 'viewer' })
    await openDialog()
    await chooseTemplate('Big code')
    await new Promise((done) => setTimeout(done, 800))
    expect(templateChosen()).toBe('Big code')
    expect(api.setLabelTemplateDefault).not.toHaveBeenCalled()
  })

  it('puts Copies of each and Template side by side on a wide screen', async () => {
    withBluetooth(true)
    await labelPage(1440)
    await openDialog()
    const copies = [...document.querySelectorAll<HTMLElement>('label, .ik-field')].find((one) =>
      one.textContent?.trim().startsWith('Copies of each'),
    )!
    const template = document.querySelector<HTMLElement>('[aria-label="Template"]')!
    expect(
      Math.abs(
        copies.getBoundingClientRect().top -
          template.closest<HTMLElement>('.ik-field, label')!.getBoundingClientRect().top,
      ),
    ).toBeLessThan(4)
  })

  it('shows every label’s dots, 472 × 142 for the 12 × 40 roll, before printing', async () => {
    withBluetooth(true)
    await labelPage()
    await openDialog()
    const canvases = [...document.querySelectorAll<HTMLCanvasElement>('canvas.t-niimbot__label')]
    expect(canvases.map((one) => [one.width, one.height])).toEqual([
      [472, 142],
      [472, 142],
      [472, 142],
    ])
    // Black dots and white ones only: what the printer gets.
    const pixels = canvases[0]!.getContext('2d')!.getImageData(0, 0, 472, 142).data
    const values = new Set<number>()
    for (let at = 0; at < pixels.length; at += 4) values.add(pixels[at]!)
    expect([...values].sort((a, b) => a - b)).toEqual([0, 255])
    expect(document.querySelector('[data-testid="niimbot-printer"]')?.textContent).toContain(
      'No printer connected',
    )
  })

  it('prints the batch once connected, and stays connected with the battery and a Disconnect', async () => {
    withBluetooth(true)
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(printer.state.pages).toHaveLength(3)
    const status = document.querySelector('[data-testid="niimbot-printer"]')!
    expect(status.textContent).toContain('D11_H')
    expect(status.textContent).toContain('Battery 75%')
    button('Disconnect')!.click()
    await vi.waitFor(() => expect(status.textContent).toContain('No printer connected'))
  })

  it('moves every label it prints by the Print offset: Across 2 two printhead dots in, Along 3 three rows on', async () => {
    withBluetooth(true)
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    const asDrawn = printer.state.dots.slice()
    clearToasts()
    // Printer settings' offset, the one set the page prints with.
    Object.assign(useNiimbotSettings().settings.offset, { across: 2, along: 3 })
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    const moved = printer.state.dots.slice(3)
    expect(moved).toHaveLength(3)
    // The label (x, y) prints at row x, printhead dot 141 - y: down the label
    // is toward dot 0, along it the later rows. What leaves the label is gone,
    // what it uncovers blank.
    moved.forEach((label, at) => {
      const was = asDrawn[at]!
      const dot = (one: typeof label, row: number, col: number) => one.data[row * one.cols + col]
      let ink = 0
      const wrong: string[] = []
      for (let row = 0; row < label.rows; row++) {
        for (let col = 0; col < 142; col++) {
          const expected = row >= 3 && col < 140 ? dot(was, row - 3, col + 2) : 0
          if (dot(label, row, col) !== expected) wrong.push(`${row}:${col}`)
          ink += expected
        }
      }
      expect(ink).toBeGreaterThan(100)
      expect(wrong.slice(0, 5)).toEqual([])
    })
  })

  it('prints for the printer that Print connected, not the head the preview was drawn for', async () => {
    withBluetooth(true)
    // A 203 dpi printer with a 96-dot head: 40 mm is 320 rows of 96 dots.
    Object.assign(printer.state, { dpi: 203, printheadPixels: 96 })
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(printer.state.pages).toEqual([
      { rows: 320, cols: 96 },
      { rows: 320, cols: 96 },
      { rows: 320, cols: 96 },
    ])
  })

  it('prints the labels chosen even when Print follows the choice at once', async () => {
    withBluetooth(true)
    await labelPage()
    await openDialog()
    button('Connect')!.click()
    await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
    // The roll is in Printer settings.
    button('Printer settings')!.click()
    const labels = await vi.waitFor(() => {
      const found = document.querySelector<HTMLSelectElement>('select[aria-label="Labels"]')
      expect(found).not.toBeNull()
      return found!
    })
    // The second roll, 12 × 30 mm (the kit's select holds each option's index).
    labels.value = '1'
    labels.dispatchEvent(new Event('change'))
    button('Done')!.click()
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    // 30 mm at 300 dpi along the tape, the 142-dot head (144 packed) across.
    expect(printer.state.pages).toEqual([
      { rows: 354, cols: 144 },
      { rows: 354, cols: 144 },
      { rows: 354, cols: 144 },
    ])
  })

  it('shows the progress while it prints, and Cancel stops it', async () => {
    withBluetooth(true)
    printer.state.hang = true
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    const bar = await vi.waitFor(() => {
      const found = document.querySelector('[data-testid="niimbot-progress"] [role="progressbar"]')
      expect(found).not.toBeNull()
      return found!
    })
    expect(bar.getAttribute('aria-valuemax')).toBe('3')
    await vi.waitFor(() =>
      expect(document.querySelector('[data-testid="niimbot-progress"]')?.textContent).toContain(
        'Printing 1 of 3',
      ),
    )
    button('Cancel')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printing canceled.'))
    expect(document.querySelector('[data-testid="niimbot-progress"]')).toBeNull()
    // The printer said one was out: the other two did not print.
    const left = document.querySelector('[data-testid="niimbot-unfinished"]')!.textContent
    expect(left).toContain('2 of 3 labels did not print')
    expect(left).toContain('Thing 2 (000-002), Thing 3 (000-003)')
  })

  it('keeps the codes of the blank labels it printed from new Things: all of a whole print, only those out before a Cancel', async () => {
    withBluetooth(true)
    const blank = (code: number) => ({
      id: `blank:${code}`,
      name: '____',
      asset_label: `000-0${code}`,
      path: [],
    })
    listed = [blank(41), blank(42), things[0]!] as typeof things
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(api.issueAssetIds.mock.calls).toEqual([[42]])

    api.issueAssetIds.mockClear()
    clearToasts()
    printer.state.hang = true
    button('Print 3 labels')!.click()
    await vi.waitFor(() =>
      expect(document.querySelector('[data-testid="niimbot-progress"]')?.textContent).toContain(
        'Printing 1 of 3',
      ),
    )
    button('Cancel')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printing canceled.'))
    // The printer said one was out: 000-041 is kept, 000-042 is not.
    expect(api.issueAssetIds.mock.calls).toEqual([[41]])
  })

  it('asks before another tab stops a print: Keep printing goes on, Stop printing stops it', async () => {
    withBluetooth(true)
    printer.state.hang = true
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    await vi.waitFor(() =>
      expect(document.querySelector('[data-testid="niimbot-progress"]')?.textContent).toContain(
        'Printing 1 of 3',
      ),
    )
    tabNamed('Templates')!.click()
    await vi.waitFor(() => expect(document.body.textContent).toContain('Stop printing?'))
    button('Keep printing')!.click()
    await vi.waitFor(() => expect(button('Keep printing')).toBeUndefined())
    expect(router.currentRoute.value.query.tab).toBeUndefined()
    expect(document.querySelector('[data-testid="niimbot-progress"]')?.textContent).toContain(
      'Printing 1 of 3',
    )
    // A reload or closing the tab: the browser asks.
    const unload = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(unload)
    expect(unload.defaultPrevented).toBe(true)
    tabNamed('Templates')!.click()
    await vi.waitFor(() => expect(button('Stop printing')).toBeDefined())
    button('Stop printing')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBe('templates'))
    await vi.waitFor(() => expect(button('Stop printing')).toBeUndefined())
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printing canceled.'))
    // Stopped: back on Print nothing asks, nothing warns, and it prints again.
    tabNamed('Print')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBeUndefined())
    expect(document.body.textContent).not.toContain('Stop printing?')
    const after = new Event('beforeunload', { cancelable: true })
    window.dispatchEvent(after)
    expect(after.defaultPrevented).toBe(false)
    await vi.waitFor(() => expect(button('Print 3 labels')?.disabled).toBe(false))
    expect(button('Clear')?.disabled).toBe(false)
  })

  it('says which labels did not print when the printer stops part way, through a look at Templates, until the list changes', async () => {
    withBluetooth(true)
    printer.state.finishError = new PrintError('Print error 2: LackPaper', 2)
    printer.state.failAfter = 1
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    const left = await vi.waitFor(() => {
      const found = document.querySelector('[data-testid="niimbot-unfinished"]')
      expect(found).not.toBeNull()
      return found!
    })
    expect(left.textContent).toContain('2 of 3 labels did not print')
    expect(left.textContent).toContain('out of labels')
    expect(left.textContent).toContain('Not printed: Thing 2 (000-002), Thing 3 (000-003)')
    expect(printer.state.pages).toHaveLength(3)
    // A look at Templates and back: no print running, no
    // question, and the report is still there.
    tabNamed('Templates')!.click()
    await vi.waitFor(() => expect(router.currentRoute.value.query.tab).toBe('templates'))
    expect(document.body.textContent).not.toContain('Stop printing?')
    tabNamed('Print')!.click()
    await vi.waitFor(() =>
      expect(document.querySelector('[data-testid="niimbot-unfinished"]')?.textContent).toContain(
        'Not printed: Thing 2 (000-002), Thing 3 (000-003)',
      ),
    )

    // Sheets & PDF, a label taken off there, and back: that report no longer says.
    const output = (name: string) =>
      [...document.querySelectorAll<HTMLElement>('[aria-label="Print on"] [role="radio"]')]
        .find((one) => one.textContent?.trim() === name)!
        .click()
    output('Sheets & PDF')
    await vi.waitFor(() => expect(router.currentRoute.value.query.out).toBe('sheets'))
    document.querySelector<HTMLButtonElement>('button[aria-label="Remove Thing 2"]')!.click()
    await vi.waitFor(() =>
      expect(String(router.currentRoute.value.query.ids).split(',')).toHaveLength(2),
    )
    output('Niimbot')
    await vi.waitFor(() => expect(button('Print 2 labels')).toBeDefined())
    expect(document.querySelector('[data-testid="niimbot-unfinished"]')).toBeNull()
  })

  it('prints just those a stopped print did not, again', async () => {
    withBluetooth(true)
    printer.state.finishError = new PrintError('Print error 2: LackPaper', 2)
    printer.state.failAfter = 1
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    await vi.waitFor(() =>
      expect(document.querySelector('[data-testid="niimbot-unfinished"]')).not.toBeNull(),
    )
    button('Print the 2 not printed')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 2 labels.'))
    expect(printer.state.pages).toHaveLength(5)
    expect(document.querySelector('[data-testid="niimbot-unfinished"]')).toBeNull()
  })

  it('says a busy printer is held by the NIIMBOT app', async () => {
    withBluetooth(true)
    printer.state.initError = new PrintError('Print error 9: PrinterBusy', 9)
    await labelPage()
    await openDialog()
    await connectPrinter()
    button('Print 3 labels')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text).join(' ')).toContain('Close the NIIMBOT app'),
    )
    expect(toasts.find((one) => one.text.includes('NIIMBOT'))?.tone).toBe('error')
  })
})

// Seven Things, each label number's link its QR code (the page's own).
const seven = Array.from({ length: 7 }, (_, i) => ({
  id: `019f0000-0000-7000-8001-${String(i).padStart(12, '0')}`,
  name: `Box ${i + 1}`,
  asset_label: `000-${String(i + 1).padStart(3, '0')}`,
  path: [],
}))
const linkOf = (label: string) => `${window.location.origin}/A/${label}`.toUpperCase()

/** A printed page's three slots along the label: each one's QR code read back (null: none), and its dark dots. */
function slotsOf(page: { rows: number; cols: number; data: Uint8Array }, repeat = 3) {
  return Array.from({ length: repeat }, (_, at) => {
    const from = Math.round((at * page.rows) / repeat)
    const to = Math.round(((at + 1) * page.rows) / repeat)
    const data = page.data.slice(from * page.cols, to * page.cols)
    const pixels = new Uint8ClampedArray(data.length * 4).fill(255)
    data.forEach((dot, i) => {
      if (dot) pixels[i * 4] = pixels[i * 4 + 1] = pixels[i * 4 + 2] = 0
    })
    // Past the slot's first rows, where the dashed cut after the Thing before it runs.
    const ink = data.slice(3 * page.cols).reduce((sum, dot) => sum + dot, 0)
    const read = jsQR(pixels, page.cols, to - from, { inversionAttempts: 'dontInvert' })
    return { link: read?.data ?? null, ink }
  })
}

/** Connect, once the page shows it. */
async function connectOnce() {
  const connect = await vi.waitFor(() => {
    const found = button('Connect')
    expect(found).toBeDefined()
    return found!
  })
  connect.click()
}

async function setCopies(value: number) {
  const field = [...document.querySelectorAll<HTMLElement>('.ik-field')].find((one) =>
    one.textContent?.trim().startsWith('Copies of each'),
  )!
  const input = field.querySelector('input')!
  input.value = String(value)
  input.dispatchEvent(new Event('input'))
  input.dispatchEvent(new Event('change'))
  input.dispatchEvent(new Event('blur'))
  await flushPromises()
}

describe('3 per label', () => {
  it('prints 7 Things on 3 labels, each slot its Thing in order, the last label’s 2 spare slots blank', async () => {
    withBluetooth(true)
    listed = seven
    await labelPage()
    await vi.waitFor(() =>
      expect(document.querySelectorAll('canvas.t-niimbot__label')).toHaveLength(7),
    )
    await chooseTemplate('3 per label · QR + code')
    // The preview: the labels as they come out, three Things on each.
    await vi.waitFor(() =>
      expect(document.querySelectorAll('canvas.t-niimbot__label')).toHaveLength(3),
    )
    const shown = [...document.querySelectorAll<HTMLCanvasElement>('canvas.t-niimbot__label')]
    expect(shown.map((one) => [one.width, one.height])).toEqual([
      [472, 142],
      [472, 142],
      [472, 142],
    ])
    expect(shown.map((one) => one.getAttribute('aria-label'))).toEqual([
      'Label of Box 1, Box 2, Box 3',
      'Label of Box 4, Box 5, Box 6',
      'Label of Box 7',
    ])
    await connectOnce()
    await vi.waitFor(() => expect(button('Print 7 labels on 3')?.disabled).toBe(false))
    button('Print 7 labels on 3')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text)).toContain('Printed 7 labels on 3.'),
    )
    // Three pages, each printed once: 40 mm along, the 142-dot head across.
    expect(printer.state.pages).toEqual([
      { rows: 472, cols: 144 },
      { rows: 472, cols: 144 },
      { rows: 472, cols: 144 },
    ])
    expect(printer.state.quantities).toEqual([1, 1, 1])
    const slots = printer.state.dots.map((one) => slotsOf(one))
    expect(slots.flat().map((one) => one.link)).toEqual([
      ...seven.map((one) => linkOf(one.asset_label)),
      null,
      null,
    ])
    expect(slots[2]!.map((one) => one.ink > 0)).toEqual([true, false, false])
  })

  it('gives each copy a slot of its own: 2 Things, 2 copies each, on 2 labels', async () => {
    withBluetooth(true)
    listed = seven.slice(0, 2)
    await labelPage()
    await chooseTemplate('3 per label · QR + code')
    await setCopies(2)
    await connectOnce()
    await vi.waitFor(() => expect(button('Print 4 labels on 2')?.disabled).toBe(false))
    button('Print 4 labels on 2')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text)).toContain('Printed 4 labels on 2.'),
    )
    // Two labels, each once: the copies are in the slots, not the printer's.
    expect(printer.state.quantities).toEqual([1, 1])
    const [a, b] = seven.map((one) => linkOf(one.asset_label))
    expect(printer.state.dots.flatMap((one) => slotsOf(one).map((slot) => slot.link))).toEqual([
      a,
      a,
      b,
      b,
      null,
      null,
    ])
  })

  it('says by Thing what a stopped print did not print, and prints just those again', async () => {
    withBluetooth(true)
    listed = seven
    printer.state.finishError = new PrintError('Print error 2: LackPaper', 2)
    printer.state.failAfter = 1
    await labelPage()
    await chooseTemplate('3 per label · QR + code')
    await connectOnce()
    await vi.waitFor(() => expect(button('Print 7 labels on 3')?.disabled).toBe(false))
    button('Print 7 labels on 3')!.click()
    const left = await vi.waitFor(() => {
      const found = document.querySelector('[data-testid="niimbot-unfinished"]')
      expect(found).not.toBeNull()
      return found!
    })
    // One label out: its three Things printed, the other four not.
    expect(left.textContent).toContain('4 of 7 labels did not print')
    expect(left.textContent).toContain('Not printed: Box 4 (000-004), Box 5 (000-005)')
    button('Print the 4 not printed')!.click()
    await vi.waitFor(() =>
      expect(toasts.map((one) => one.text)).toContain('Printed 4 labels on 2.'),
    )
    expect(
      printer.state.dots.slice(3).flatMap((one) => slotsOf(one).map((slot) => slot.link)),
    ).toEqual([...seven.slice(3).map((one) => linkOf(one.asset_label)), null, null])
  })
})

describe('the label size', () => {
  // A workspace of its own each: each label a Thing ("QR + code"), whatever
  // an earlier test picked for the size in its workspace.
  let workspace = 300
  const sizePage = () => labelPage(1280, { workspace: String(++workspace) })
  beforeEach(() => {
    useNiimbotSettings().settings.templates = {}
  })
  /** Types `value` in the field `label` (Printer settings' custom size) and leaves it. */
  async function typeInto(label: string, value: number) {
    const field = [...document.querySelectorAll<HTMLElement>('.ik-field')].find((one) =>
      one.textContent?.trim().startsWith(label),
    )!
    const input = field.querySelector('input')!
    input.value = String(value)
    input.dispatchEvent(new Event('input'))
    input.dispatchEvent(new Event('change'))
    input.dispatchEvent(new Event('blur'))
    await flushPromises()
  }
  afterEach(() => {
    Object.assign(useNiimbotSettings().settings, {
      sizeId: '12x40',
      customAcross: 12,
      customAlong: 40,
    })
  })
  const tooWide = () =>
    document.querySelector('[data-testid="niimbot-too-wide"]')?.textContent?.trim()
  /** Each preview's dots: along the label, across it. */
  const drawn = () =>
    [...document.querySelectorAll<HTMLCanvasElement>('canvas.t-niimbot__label')].map((one) => [
      one.width,
      one.height,
    ])
  /** The last row of a preview with a black dot in it. */
  function lastDarkRow(canvas: HTMLCanvasElement) {
    const { width, height } = canvas
    const pixels = canvas.getContext('2d')!.getImageData(0, 0, width, height).data
    for (let y = height - 1; y >= 0; y--)
      for (let x = 0; x < width; x++) if (pixels[(y * width + x) * 4]! < 128) return y
    return -1
  }

  it('previews a 60 × 40 mm label whole with no printer connected, its template laid out across all 60 mm, and says nothing', async () => {
    withBluetooth(true)
    Object.assign(useNiimbotSettings().settings, {
      sizeId: 'custom',
      customAcross: 60,
      customAlong: 40,
    })
    await sizePage()
    await openDialog()
    // No printer to say how far it prints: 60 mm across at 300 dpi, 709 dots.
    await vi.waitFor(() =>
      expect(drawn()).toEqual([
        [472, 709],
        [472, 709],
        [472, 709],
      ]),
    )
    // "QR + code" fills the label across, not a 12 mm head's 142 dots of it.
    const canvas = document.querySelector<HTMLCanvasElement>('canvas.t-niimbot__label')!
    expect(lastDarkRow(canvas)).toBeGreaterThan(600)
    expect(tooWide()).toBeUndefined()
    // A printer connected: the preview is what it prints, its own head, and it says so.
    await connectOnce()
    await vi.waitFor(() =>
      expect(drawn()).toEqual([
        [472, 142],
        [472, 142],
        [472, 142],
      ]),
    )
    expect(tooWide()).toBe(
      'D11_H prints 12 mm across: the outer 48 mm of this 60 mm label are not printed.',
    )
  })

  it('previews a label wider than any printer here prints only as wide as the widest, with no printer connected', async () => {
    withBluetooth(true)
    // 300 mm across: drawn whole it would be 3543 dots; a 1000 mm square, 11,811 a side.
    Object.assign(useNiimbotSettings().settings, {
      sizeId: 'custom',
      customAcross: 300,
      customAlong: 40,
    })
    await sizePage()
    await openDialog()
    // The ET10's 200.2 mm head, the widest the app drives, at 300 dpi: 2365 dots.
    await vi.waitFor(() =>
      expect(drawn()).toEqual([
        [472, 2365],
        [472, 2365],
        [472, 2365],
      ]),
    )
    expect(tooWide()).toBeUndefined()
  })

  it('says of a printer whose model the app does not know that it prints for a D11_H, and previews what it sends', async () => {
    withBluetooth(true)
    Object.assign(printer.state, { meta: false, deviceName: 'N9-4021' })
    Object.assign(useNiimbotSettings().settings, {
      sizeId: 'custom',
      customAcross: 20,
      customAlong: 40,
    })
    await sizePage()
    await openDialog()
    await connectOnce()
    await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
    await vi.waitFor(() =>
      expect(tooWide()).toBe(
        'This app does not know N9-4021’s model and prints for a D11_H, 12 mm across: the outer 8 mm of this 20 mm label are not printed.',
      ),
    )
    // The D11_H's 142 dots across, previewed as sent.
    expect(drawn()).toEqual([
      [472, 142],
      [472, 142],
      [472, 142],
    ])
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(printer.state.pages).toEqual([
      { rows: 472, cols: 144 },
      { rows: 472, cols: 144 },
      { rows: 472, cols: 144 },
    ])
  })

  it('takes a custom size of 100 × 1000 mm, and previews and prints the 1000 mm at the printer’s dots', async () => {
    withBluetooth(true)
    await sizePage()
    await openDialog()
    await connectOnce()
    await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
    button('Printer settings')!.click()
    const labels = await vi.waitFor(() => {
      const found = document.querySelector<HTMLSelectElement>('select[aria-label="Labels"]')
      expect(found).not.toBeNull()
      return found!
    })
    // Custom size, after the four rolls (the kit's select holds each option's index).
    labels.value = '4'
    labels.dispatchEvent(new Event('change'))
    await flushPromises()
    await typeInto('Across the tape', 100)
    await typeInto('Along the tape', 1000)
    expect(useNiimbotSettings().size.value).toMatchObject({ across: 100, along: 1000 })
    button('Done')!.click()
    // 1000 mm at 300 dpi along, drawn without a canvas error; across, the 142-dot head.
    await vi.waitFor(() =>
      expect(
        [...document.querySelectorAll<HTMLCanvasElement>('canvas.t-niimbot__label')].map((one) => [
          one.width,
          one.height,
        ]),
      ).toEqual([
        [11811, 142],
        [11811, 142],
        [11811, 142],
      ]),
    )
    expect(document.body.textContent).not.toContain('could not be drawn')
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(printer.state.pages).toEqual([
      { rows: 11811, cols: 144 },
      { rows: 11811, cols: 144 },
      { rows: 11811, cols: 144 },
    ])
  })

  it('warns once a printer is connected that prints less across than the label, by its own printhead', async () => {
    withBluetooth(true)
    Object.assign(useNiimbotSettings().settings, {
      sizeId: 'custom',
      customAcross: 20,
      customAlong: 40,
    })
    await sizePage()
    await openDialog()
    // No printer connected: the app does not guess which, and says nothing.
    expect(tooWide()).toBeUndefined()
    await connectOnce()
    await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
    await vi.waitFor(() =>
      expect(tooWide()).toBe(
        'D11_H prints 12 mm across: the outer 8 mm of this 20 mm label are not printed.',
      ),
    )
    // Printer settings, where the size is chosen, say it too.
    button('Printer settings')!.click()
    await vi.waitFor(() =>
      expect(document.querySelector('dialog.ik-modal[open]')?.textContent).toContain(
        'the outer 8 mm of this 20 mm label are not printed',
      ),
    )
    button('Done')!.click()
    await disconnectNiimbot()
    await vi.waitFor(() => expect(tooWide()).toBeUndefined())
  })

  it('says nothing of a label the connected printer’s wider head prints whole, and names that printer past it', async () => {
    withBluetooth(true)
    // A 203 dpi printer with a 384-dot head: 48 mm across.
    Object.assign(printer.state, { model: 'B21', dpi: 203, printheadPixels: 384 })
    Object.assign(useNiimbotSettings().settings, {
      sizeId: 'custom',
      customAcross: 40,
      customAlong: 60,
    })
    await sizePage()
    await openDialog()
    await connectOnce()
    await vi.waitFor(() => expect(button('Disconnect')).toBeDefined())
    expect(tooWide()).toBeUndefined()
    useNiimbotSettings().settings.customAcross = 60
    await vi.waitFor(() =>
      expect(tooWide()).toBe(
        'B21 prints 48 mm across: the outer 12 mm of this 60 mm label are not printed.',
      ),
    )
  })
})
