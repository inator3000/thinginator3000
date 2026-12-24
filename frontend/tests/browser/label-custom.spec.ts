// Custom labels: a text of one's own printed once, no Thing and no template.
// In Chromium with the kit's styles, over a fake API and a fake Niimbot: the
// text fills its label on both print paths whatever it is (long, many lines,
// one huge word, a tiny label), the dialog adds and edits it, the text stays
// off the address and the server, and it prints beside Things and blanks.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { clearToasts, ConfirmHost, toasts } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [], defaults: {} as Record<string, string> })),
  blankNextAssetId: vi.fn(),
  blanksPrinted: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

const printer = vi.hoisted(() => {
  const state = { pages: [] as { copies: number }[], error: null as Error | null, errorAfter: 0 }
  type Listener = (event: unknown) => void
  class FakeClient {
    private listeners = new Map<string, Set<Listener>>()
    protocol = {
      newPrintTask: (_name: string, options: { totalPages: number }) => ({
        printInit: async () => {},
        printPage: async (_image: unknown, copies: number) => {
          state.pages.push({ copies })
        },
        waitForPageFinished: async () => {},
        waitForFinished: async () => {
          const out = state.error ? state.errorAfter : options.totalPages
          for (let at = 1; at <= out; at++) this.emit('printprogress', { page: at })
          if (state.error) throw state.error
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
      return { model: 'D11_H', dpi: 300, printheadPixels: 142, printDirection: 'left' }
    }
    getPrinterInfo() {
      return { batteryPercents: 75 }
    }
    getRfidInfo() {
      return {}
    }
    getHeartbeatData() {
      return { paperInserted: true, lidClosed: true }
    }
    getPrintTaskType() {
      return 'D110M_V4'
    }
    async fetchPrinterInfo() {}
    startHeartbeat() {}
    stopHeartbeat() {}
    setDebug() {}
  }
  return { state, FakeClient }
})
vi.mock('@mmote/niimbluelib', async (original) => ({
  ...(await original<typeof import('@mmote/niimbluelib')>()),
  NiimbotBluetoothClient: printer.FakeClient,
}))

import { PrintError } from '@mmote/niimbluelib'
import { workspaceStore } from '../../src/api/client'
import ThingLabel from '../../src/components/ThingLabel.vue'
import type { CustomLabel } from '../../src/lib/customLabels'
import { cutFormat, type LabelFormat, labelFormat } from '../../src/lib/labels'
import { fitOnSheet, renderCustom } from '../../src/lib/niimbot/customText'
import { type Bitmap, D11_H, loadLabelFonts } from '../../src/lib/niimbot/label'
import { disconnectNiimbot } from '../../src/lib/niimbot/session'
import { applyLabelTemplates } from '../../src/lib/niimbot/templateStore'
import LabelsView from '../../src/views/things/LabelsView.vue'

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter>
beforeAll(loadLabelFonts)
afterEach(async () => {
  await disconnectNiimbot()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
  clearToasts()
  applyLabelTemplates({ items: [], defaults: {} } as never)
  printer.state.pages = []
  printer.state.error = null
  Object.defineProperty(navigator, 'bluetooth', { value: undefined, configurable: true })
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

const custom = (text: string, more: Partial<CustomLabel> = {}): CustomLabel => ({
  text,
  align: 'center',
  copies: 1,
  ...more,
})

const TEXTS = {
  short: 'Router',
  Ukrainian: 'Їжак, ґанок і щось іще',
  symbols: '5 °C × 10 µm → ±2 ₴',
  long: 'Assorted HDMI, DisplayPort and USB-C cables with their adapters, chargers and a spare hub',
  'many lines': 'one\ntwo\nthree\nfour\nfive',
  'one huge word': 'Donaudampfschifffahrtselektrizitätenhauptbetriebswerkbauunterbeamten',
}

/** The black dots' bounds. */
function ink({ width, height, data }: Bitmap) {
  let [left, top, right, bottom] = [width, height, -1, -1]
  for (let y = 0; y < height; y++)
    for (let x = 0; x < width; x++)
      if (data[y * width + x]) {
        left = Math.min(left, x)
        right = Math.max(right, x)
        top = Math.min(top, y)
        bottom = Math.max(bottom, y)
      }
  return { left, top, right: width - 1 - right, bottom: height - 1 - bottom, wide: right - left }
}

describe('a custom label’s text on a Niimbot label', () => {
  for (const [across, along] of [
    [12, 40],
    [12, 22],
    // Wider than the 12 mm printhead.
    [15, 30],
  ] as const)
    for (const [what, text] of Object.entries(TEXTS))
      it(`${across} × ${along} mm: ${what}, whole and inside what is printed`, () => {
        const { bitmap, cut } = renderCustom(custom(text), { across, along }, D11_H)
        expect(cut).toBe(false)
        expect(bitmap.height).toBe(142)
        const left = ink(bitmap)
        expect(left.wide).toBeGreaterThan(0)
        for (const side of ['left', 'top', 'right', 'bottom'] as const)
          expect(left[side], side).toBeGreaterThanOrEqual(3)
      })

  it('is as large as fits: one short word reaches both ends, or fills the height', () => {
    const { bitmap } = renderCustom(custom('Router'), { across: 12, along: 22 })
    const { left, right } = ink(bitmap)
    expect(left + right).toBeLessThan(bitmap.width * 0.2)
    const tall = ink(renderCustom(custom('Ї'), { across: 12, along: 40 }).bitmap)
    expect(142 - tall.top - tall.bottom).toBeGreaterThan(142 * 0.6)
  })

  it('stands in the middle, or at the side asked for', () => {
    const at = (align: CustomLabel['align']) =>
      ink(renderCustom(custom('ab\nabcdef\nab\nab', { align }), { across: 12, along: 40 }).bitmap)
    const middle = at('center')
    expect(Math.abs(middle.left - middle.right)).toBeLessThan(12)
    for (const side of ['left', 'right'] as const) {
      expect(at(side)[side]).toBeGreaterThanOrEqual(3)
      expect(at(side)[side]).toBeLessThan(20)
    }
  })

  it('says when even its smallest text does not fit, and cuts the end inside the label', () => {
    const { bitmap, cut } = renderCustom(custom(TEXTS.long.repeat(5)), { across: 12, along: 22 })
    expect(cut).toBe(true)
    expect(ink(bitmap).bottom).toBeGreaterThanOrEqual(3)
  })
})

describe('a custom label’s text on a sheet’s label', () => {
  const formats: [string, LabelFormat][] = [
    ['62 × 29 mm roll', labelFormat('62x29')],
    ['A4 4 × 10', labelFormat('a4-4x10')],
    ['tiny, cut by hand', cutFormat(20, 10)],
  ]
  // More than 20 × 10 mm holds at 5 pt: its end is cut, and that is said.
  const TOO_MUCH = ['long', 'many lines', 'one huge word']
  for (const [stock, format] of formats)
    for (const [what, text] of Object.entries(TEXTS))
      it(`${stock}: ${what}, inside its blank edge`, () => {
        wrapper = mount(ThingLabel, {
          props: {
            slots: [null],
            custom: custom(text),
            format,
            // A template it ignores: 3 a label, of another shape.
            template: { size: { across: 12, along: 40 }, items: [], repeat: 3 },
          },
          attachTo: document.body,
        })
        const label = wrapper.element as HTMLElement
        const words = label.querySelector('text')!
        const cut = format.width === 20 && TOO_MUCH.includes(what)
        expect(fitOnSheet(custom(text), format, true).cut).toBe(cut)
        const said = words.textContent!.replace(/\s/g, '')
        if (cut) expect(said.endsWith('…')).toBe(true)
        expect(text.replace(/\s/g, '').startsWith(cut ? said.slice(0, -1) : said)).toBe(true)
        if (!cut) expect(said).toBe(text.replace(/\s/g, ''))
        const outer = label.getBoundingClientRect()
        const mm = 96 / 25.4
        for (const line of label.querySelectorAll('tspan')) {
          const wide = (line as SVGTSpanElement).getComputedTextLength() / 100
          expect(wide, line.textContent!).toBeLessThanOrEqual(format.width - 2 + 0.1)
        }
        const box = words.getBoundingClientRect()
        expect(box.left).toBeGreaterThanOrEqual(outer.left + mm / 2)
        expect(box.right).toBeLessThanOrEqual(outer.right - mm / 2)
        expect(box.height).toBeGreaterThan(outer.height * 0.2)
        expect(box.height).toBeLessThanOrEqual(outer.height)
      })

  it('breaks a word only where whole it would be hardly readable', () => {
    const lines = (text: string) => fitOnSheet(custom(text), cutFormat(20, 10), true).lines
    expect(lines('Screwdrivers')).toEqual(['Screwdrivers'])
    expect(lines(TEXTS['one huge word']).length).toBeGreaterThan(1)
  })
})

const things = Array.from({ length: 4 }, (_, at) => ({
  id: `019f0000-0000-7000-8000-00000000000${at + 1}`,
  name: `Thing ${at + 1}`,
  asset_label: `000-00${at + 1}`,
  path: [],
  cover: null,
}))
const idsOf = (count: number) =>
  things
    .slice(0, count)
    .map((one) => one.id)
    .join(',')
async function labels(query: Record<string, string> = {}, width = 1280, role = 'owner') {
  await page.viewport(width, 900)
  api.getThing.mockImplementation(async (id: string) => things.find((one) => one.id === id))
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role }],
    default_workspace_id: '7',
  } as never)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({ path: '/labels', query: { format: '62x29', out: 'sheets', ...query } })
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}
const button = (text: string) =>
  [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )
const dialog = () =>
  document.querySelector<HTMLElement>('dialog[open][data-testid="labels-custom"]')
async function type(text: string, by = 'Add custom') {
  await vi.waitFor(() => expect(button(by)).toBeDefined())
  button(by)!.click()
  const area = await vi.waitFor(() => {
    const found = dialog()?.querySelector('textarea')
    expect(found).toBeTruthy()
    return found!
  })
  await userEvent.fill(area, text)
  return area
}
const rows = () =>
  [...document.querySelectorAll('[aria-label="To print"] [role="listitem"]')].map(
    (one) => one.querySelector('strong')!.textContent,
  )
/** What each printed label says. */
const printed = () =>
  [...document.querySelectorAll('.t-labels-print .t-label')].map((one) =>
    [...one.querySelectorAll('tspan')].map((line) => line.textContent),
  )
const onDevice = () => Object.values(localStorage).join('\n')

describe('Add custom on the Labels page', () => {
  it('Enter adds a text of one line as typed; it prints, survives a reload, and is said nowhere else', async () => {
    await labels()
    const area = await type('Tea {name}')
    area.focus()
    await userEvent.keyboard('{Enter}')
    await vi.waitFor(() => expect(dialog()).toBeNull())
    expect(rows()).toEqual(['Tea {name}'])
    expect(printed().map((one) => one.join(' '))).toEqual(['Tea {name}'])
    expect(button('Print 1 label')?.disabled).toBe(false)
    const { fullPath } = router.currentRoute.value
    expect(decodeURIComponent(fullPath)).not.toContain('Tea')

    // A reload, by its address and opened bare.
    for (const query of [router.currentRoute.value.query as Record<string, string>, {}]) {
      wrapper!.unmount()
      await labels(query)
      await vi.waitFor(() => expect(rows()).toEqual(['Tea {name}']))
    }
    for (const call of Object.values(api))
      expect(JSON.stringify(call.mock.calls)).not.toContain('Tea')
    expect(api.getThing).not.toHaveBeenCalled()
  })

  it('Shift+Enter starts another line, and Enter then does too; Ctrl+Enter adds it', async () => {
    await labels()
    const area = await type('Top')
    area.focus()
    await userEvent.keyboard('{Shift>}{Enter}{/Shift}Middle{Enter}End')
    expect(area.value).toBe('Top\nMiddle\nEnd')
    expect(dialog()!.textContent).toContain('Ctrl+Enter adds it.')
    await userEvent.keyboard('{Control>}{Enter}{/Control}')
    await vi.waitFor(() => expect(printed()).toEqual([['Top', 'Middle', 'End']]))
  })

  it('edits a row’s text and copies, each copy a label; removed, its text is forgotten', async () => {
    await labels({ ids: idsOf(1) })
    await type('Fuses')
    button('Add')!.click()
    await vi.waitFor(() => expect(rows()).toEqual(['Thing 1', 'Fuses']))

    await type('Spare fuses', 'Edit custom label Fuses')
    const copies = dialog()!.querySelector<HTMLInputElement>('input[role="spinbutton"]')!
    await userEvent.fill(copies, '3')
    button('Save')!.click()
    await vi.waitFor(() => expect(rows()).toEqual(['Thing 1', 'Spare fuses']))
    expect(printed().filter((one) => one.join(' ') === 'Spare fuses')).toHaveLength(3)
    expect(button('Print 4 labels')).toBeDefined()
    expect(onDevice()).toContain('Spare fuses')

    button('Remove custom label Spare fuses')!.click()
    await vi.waitFor(() => expect(rows()).toEqual(['Thing 1']))
    expect(onDevice()).not.toContain('fuses')
  })

  it('takes no more copies than the 500 leave room for, and says how many', async () => {
    const full = Array.from({ length: 5 }, (_, at) => `custom:${at}`)
    localStorage.setItem('thinginator.labels.queue.7', JSON.stringify(full))
    localStorage.setItem(
      'thinginator.labels.custom.7',
      JSON.stringify(Object.fromEntries(full.map((one) => [one, custom(one, { copies: 99 })]))),
    )
    await labels()
    await type('Six more')
    const copies = dialog()!.querySelector<HTMLInputElement>('input[role="spinbutton"]')!
    await userEvent.fill(copies, '6')
    await vi.waitFor(() => expect(dialog()!.textContent).toContain('At most 5'))
    expect(button('Add')!.disabled).toBe(true)
    await userEvent.fill(copies, '5')
    await vi.waitFor(() => expect(button('Add')!.disabled).toBe(false))
    button('Add')!.click()
    await vi.waitFor(() => expect(button('Print 500 labels')).toBeDefined())
    expect(button('Add custom')!.disabled).toBe(true)
  })

  it('has a whole label with a template of three Things a label, in its place in the list', async () => {
    applyLabelTemplates({ items: [], defaults: { 'sheet:62x29': 'builtin:qr-code-3' } } as never)
    api.labelTemplates.mockResolvedValue({
      items: [],
      defaults: { 'sheet:62x29': 'builtin:qr-code-3' },
    })
    await labels({ ids: idsOf(4) })
    await type('Fuses')
    button('Add')!.click()
    await vi.waitFor(() => expect(rows()).toHaveLength(5))
    // Moved up between the second and the third Thing.
    for (const _ of [1, 2]) {
      const edit = button('Edit custom label Fuses')!
      edit.focus()
      edit.dispatchEvent(
        new KeyboardEvent('keydown', { key: 'ArrowUp', altKey: true, bubbles: true }),
      )
      await flushPromises()
    }
    expect(rows()).toEqual(['Thing 1', 'Thing 2', 'Fuses', 'Thing 3', 'Thing 4'])
    expect(printed()).toEqual([['000-001', '000-002'], ['Fuses'], ['000-003', '000-004']])
    api.labelTemplates.mockResolvedValue({ items: [], defaults: {} })
  })

  it('goes where its row is dragged, and prints there', async () => {
    await labels({ ids: idsOf(2) })
    await type('Fuses')
    button('Add')!.click()
    await vi.waitFor(() => expect(rows()).toHaveLength(3))
    const list = [...document.querySelectorAll('[aria-label="To print"] [role="listitem"]')]
    const [first, last] = [list[0]!, list[2]!].map((one) => one.getBoundingClientRect())
    const mouse = (name: string, x: number, y: number) => {
      const init = { bubbles: true, cancelable: true, pointerId: 1, pointerType: 'mouse' }
      const pressed = { isPrimary: true, button: 0, buttons: name === 'pointerup' ? 0 : 1 }
      const target = name === 'pointerdown' ? list[2]!.querySelector('strong')! : window
      target.dispatchEvent(new PointerEvent(name, { ...init, ...pressed, clientX: x, clientY: y }))
    }
    const x = last!.left + 80
    mouse('pointerdown', x, last!.top + 20)
    for (const y of [last!.top + 5, first!.top + 20, first!.top + 5]) {
      mouse('pointermove', x, y)
      await new Promise((resolve) => setTimeout(resolve, 60))
    }
    mouse('pointerup', x, first!.top + 5)
    await vi.waitFor(() => expect(rows()).toEqual(['Fuses', 'Thing 1', 'Thing 2']))
    expect(printed()[0]).toEqual(['Fuses'])
    expect(dialog()).toBeNull()
  })

  it('is a viewer’s too, who has no Add blank', async () => {
    await labels({}, 1280, 'viewer')
    await type('Mine')
    button('Add')!.click()
    await vi.waitFor(() => expect(rows()).toEqual(['Mine']))
    expect(button('Add blank')).toBeUndefined()
  })

  it('says a text is too long for the label under Print on', async () => {
    localStorage.setItem('thinginator.labels.cutSize', JSON.stringify({ width: 30, height: 20 }))
    await labels({ format: 'a4-cut' })
    await type(TEXTS.long)
    const said = () => dialog()!.querySelector('[data-testid="labels-custom-cut"]')
    expect(said()).toBeNull()
    await userEvent.fill(dialog()!.querySelector('textarea')!, TEXTS.long.repeat(5))
    await vi.waitFor(() => expect(said()).not.toBeNull())
  })

  it('keeps both buttons and Clear on the title’s line on a phone', async () => {
    await labels({ ids: idsOf(1) }, 390)
    await vi.waitFor(() => expect(button('Clear')).toBeDefined())
    const boxes = ['Add blank', 'Add custom', 'Clear'].map((one) =>
      button(one)!.getBoundingClientRect(),
    )
    expect(new Set(boxes.map((one) => Math.round(one.top))).size).toBe(1)
    expect(boxes[1]!.left).toBeGreaterThanOrEqual(boxes[0]!.right)
    expect(boxes[2]!.left).toBeGreaterThanOrEqual(boxes[1]!.right)
    expect(boxes[2]!.right).toBeLessThanOrEqual(390)
    const title = [...document.querySelectorAll('h2')].find(
      (one) => one.textContent === 'To print',
    )!
    expect(title.scrollWidth).toBeLessThanOrEqual(title.clientWidth)
  })
})

describe('custom labels on the Niimbot', () => {
  async function ready(count: string) {
    Object.defineProperty(navigator, 'bluetooth', { value: {}, configurable: true })
    await labels({ ids: idsOf(1), out: 'niimbot' })
    await type('Fuses')
    const copies = dialog()!.querySelector<HTMLInputElement>('input[role="spinbutton"]')!
    await userEvent.fill(copies, '3')
    await vi.waitFor(() =>
      expect(dialog()!.querySelector<HTMLCanvasElement>('canvas')?.width).toBe(472),
    )
    button('Add')!.click()
    await vi.waitFor(() => expect(button('Connect')).toBeDefined())
    button('Connect')!.click()
    await vi.waitFor(() => expect(button(count)?.disabled).toBe(false))
    button(count)!.click()
  }

  it('prints each copy, and leaves the blank codes alone', async () => {
    await ready('Print 4 labels')
    await vi.waitFor(() => expect(toasts.map((one) => one.text)).toContain('Printed 4 labels.'))
    expect(printer.state.pages.reduce((sum, one) => sum + one.copies, 0)).toBe(4)
    expect(api.blankNextAssetId).not.toHaveBeenCalled()
    expect(api.blanksPrinted).not.toHaveBeenCalled()
  })

  it('counts as not printed until its last copy is out', async () => {
    printer.state.error = new PrintError('Print error 2: LackPaper', 2)
    printer.state.errorAfter = 3
    await ready('Print 4 labels')
    const said = await vi.waitFor(() => {
      const found = document.querySelector('[data-testid="niimbot-unfinished"]')
      expect(found).not.toBeNull()
      return found!
    })
    expect(said.textContent).toContain('Not printed: Fuses.')
  })
})
