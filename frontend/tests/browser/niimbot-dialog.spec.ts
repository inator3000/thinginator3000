// Printing on a Niimbot from the Labels page's Print tab, in Chromium with
// the kit's styles, over a fake printer in place of niimbluelib's Bluetooth
// client: a browser without Web Bluetooth gets a notice instead of the
// print; with it, each label's dots show as they print (one canvas pixel a
// printer dot), Print connects first and prints the batch with its progress,
// the connection stays with its battery and a Disconnect, a printer error is
// a toast to act on, and a print that stopped part way (a failure, Cancel)
// says which labels did not print and prints just those again. A label
// size starts with the template last picked for it in the workspace (kept
// by the server), a viewer's pick kept for the visit only.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { clearToasts, ConfirmHost, toasts } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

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
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

const printer = vi.hoisted(() => {
  const state = {
    pages: [] as { rows: number; cols: number }[],
    initError: null as Error | null,
    /** The printer's head, as the connected printer reports it. */
    dpi: 300,
    printheadPixels: 142,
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
        printPage: async (image: { rows: number; cols: number }) => {
          state.pages.push({ rows: image.rows, cols: image.cols })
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
      return { deviceName: 'D11_H-G613000000', result: 1 }
    }
    async disconnect() {
      this.emit('disconnect', {})
    }
    getModelMetadata() {
      return {
        model: 'D11_H',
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
import LabelsView from '../../src/views/things/LabelsView.vue'
import NiimbotPrintModal from '../../src/components/NiimbotPrintModal.vue'

const things = Array.from({ length: 3 }, (_, i) => ({
  id: `019f0000-0000-7000-8000-${String(i).padStart(12, '0')}`,
  name: `Thing ${i + 1}`,
  asset_label: `000-${String(i + 1).padStart(3, '0')}`,
  path: [],
}))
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
  api.getThing.mockImplementation(async (id: string) => things.find((one) => one.id === id))
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({
    path: '/labels',
    query: { ids: things.map((one) => one.id).join(','), out: 'niimbot' },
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
async function chooseTemplate(label: string) {
  const select = templateSelect()
  select.value = [...select.options].find((one) => one.textContent?.trim() === label)!.value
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
  Object.assign(printer.state, {
    pages: [],
    initError: null,
    dpi: 300,
    printheadPixels: 142,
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
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printing cancelled.'))
    expect(document.querySelector('[data-testid="niimbot-progress"]')).toBeNull()
    // The printer said one was out: the other two did not print.
    const left = document.querySelector('[data-testid="niimbot-unfinished"]')!.textContent
    expect(left).toContain('2 of 3 labels did not print')
    expect(left).toContain('Thing 2 (000-002), Thing 3 (000-003)')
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
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printing cancelled.'))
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

  it('shows the quick print’s Print in the dialog’s footer, and it prints', async () => {
    withBluetooth(true)
    router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
    })
    await router.push('/things/x')
    wrapper = mount(NiimbotPrintModal, {
      props: {
        show: true,
        items: things,
        urlOf: (one: { id: string }) => `https://t.test/${one.id}`,
      },
      global: { plugins: [router, createPinia()] },
      attachTo: document.body,
    })
    await openDialog()
    const footer = () =>
      [...document.querySelectorAll('.ik-modal__footer button')].map((one) =>
        one.textContent?.trim(),
      )
    await vi.waitFor(() => expect(footer()).toEqual(['Close', 'Print 3 labels']))
    expect(
      [...document.querySelectorAll('.ik-modal__body button')].map((one) =>
        one.textContent?.trim(),
      ),
    ).not.toContain('Print 3 labels')
    // Print waits for a printer.
    expect(button('Print 3 labels')?.disabled).toBe(true)
    await connectPrinter()
    button('Print 3 labels')!.click()
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 3 labels.'))
    expect(printer.state.pages).toHaveLength(3)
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
