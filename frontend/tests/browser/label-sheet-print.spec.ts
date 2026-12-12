// The label page as the printer gets it (print media, in Chromium with the
// kit's and the app's styles): each A4 sheet a page of A4 with its labels in
// the stock's cells, from its margins, a sheet's worth to a page; a label
// maker's label a page of its own size; and every label's code and words
// inside its label, however long the name. Each label is drawn with the
// template chosen for the stock: any built-in or workspace one, its fields
// filled per Thing, the place on it only where the template names it; a
// stock starts with the template last picked for it in the workspace (kept
// by the server). On screen the sheets fit a phone.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cdp, page } from 'vitest/browser'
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
  labelTemplates: vi.fn(async () => ({ items: [] as unknown[], defaults: {} })),
  // The workspace's Things are numbered up to 000-040 (blank labels start past them).
  blankNextAssetId: vi.fn(async () => ({ asset_id: 41, asset_label: '000-041' })),
  freeAssetIds: vi.fn(async (start: number, count: number) => ({
    items: Array.from({ length: count }, (_, at) => ({
      asset_id: start + at,
      asset_label: `000-${String(start + at).padStart(3, '0')}`,
    })),
  })),
  blanksPrinted: vi.fn(async () => ({ asset_id: 50, asset_label: '000-050' })),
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

import { workspaceStore } from '../../src/api/client'
import { applyLabelTemplates } from '../../src/lib/niimbot/templateStore'
import LabelsView from '../../src/views/things/LabelsView.vue'
import { decodeSvgQr } from '../components/qr-support'

const MM = 96 / 25.4
const LONG = 'Assorted HDMI, DisplayPort and USB-C cables with their adapters and chargers'
const PATH = [{ name: 'Garage' }, { name: 'Shelf by the door, top' }, { name: 'Blue box' }]
let wrapper: ReturnType<typeof mount> | undefined

const things = (count: number, name = (i: number) => `Thing ${i + 1}`) =>
  Array.from({ length: count }, (_, i) => ({
    id: `019f0000-0000-7000-8000-${String(i).padStart(12, '0')}`,
    name: name(i),
    asset_label: `000-${String(i + 1).padStart(3, '0')}`,
    path: PATH,
  }))

async function labels(
  items: ReturnType<typeof things>,
  format: string,
  width = 1280,
  workspace = '7',
) {
  await page.viewport(width, 900)
  server.workspace = workspace
  // Each visit prints just `items`: no list remembered from the visit before to ask about.
  localStorage.removeItem(`thinginator.labels.queue.${workspace}`)
  workspaceStore.sync({
    workspaces: [{ id: workspace, name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: workspace,
  } as never)
  api.getThing.mockImplementation(async (id: string) => items.find((one) => one.id === id))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/labels', component: LabelsView },
      { path: '/:p(.*)*', component: { render: () => null } },
    ],
  })
  await router.push({
    path: '/labels',
    query: { ids: items.map((one) => one.id).join(','), format, out: 'sheets' },
  })
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await vi.waitFor(() => expect(document.querySelector('.t-labels-print .t-label')).not.toBeNull())
  await flushPromises()
}
/** The workspace's templates, as the server lists them. */
function withTemplates(items: unknown[]) {
  api.labelTemplates.mockImplementation(async () => ({
    items,
    defaults: { ...server.defaults.get(server.workspace) },
  }))
  applyLabelTemplates({ items, defaults: {} } as never)
}
const print = () => cdp().send('Emulation.setEmulatedMedia', { media: 'print' })

afterEach(async () => {
  await cdp().send('Emulation.setEmulatedMedia', { media: '' })
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
  server.defaults.clear()
  api.setLabelTemplateDefault.mockClear()
  withTemplates([])
  document.body.innerHTML = ''
})

const pages = () => [...document.querySelectorAll<HTMLElement>('.t-labels-print .t-label-page')]
const rect = (el: Element) => el.getBoundingClientRect()
const near = (actual: number, expected: number, what: string) =>
  expect(Math.abs(actual - expected), `${what}: ${actual} vs ${expected}`).toBeLessThan(0.75)

function expectInside(label: HTMLElement) {
  const box = rect(label)
  const parts = [...label.querySelectorAll('svg[role="img"], .t-label__text')]
  expect(parts.length).toBeGreaterThan(0)
  for (const part of parts) {
    const inner = rect(part)
    const what = part.getAttribute('aria-label') ?? part.textContent ?? ''
    expect(inner.left, what).toBeGreaterThanOrEqual(box.left - 0.5)
    expect(inner.top, what).toBeGreaterThanOrEqual(box.top - 0.5)
    expect(inner.right, what).toBeLessThanOrEqual(box.right + 0.5)
    expect(inner.bottom, what).toBeLessThanOrEqual(box.bottom + 0.5)
  }
  // The words do not run past their own box either: cut, not spilled.
  for (const part of label.querySelectorAll('.t-label__text')) {
    const words = part.querySelector('text')
    if (words) expect(rect(words).width).toBeLessThanOrEqual(rect(part).width + 1)
  }
}
const code = (label: Element) => label.querySelector<SVGSVGElement>('svg[role="img"]')!

describe('labels on an A4 sheet, printed', () => {
  it('3 × 8: a sheet a page of A4, each label in its cell from the sheet’s margins', async () => {
    await labels(things(25), 'a4-3x8')
    await print()
    const sheets = pages()
    expect(sheets).toHaveLength(2)
    for (const sheet of sheets) {
      near(rect(sheet).width, 210 * MM, 'sheet width')
      near(rect(sheet).height, 297 * MM, 'sheet height')
    }
    expect(getComputedStyle(sheets[0]!).breakAfter).toBe('page')
    const cells = [...sheets[0]!.querySelectorAll<HTMLElement>('.t-label')]
    expect(cells).toHaveLength(24)
    expect(sheets[1]!.querySelectorAll('.t-label')).toHaveLength(1)
    const origin = rect(sheets[0]!)
    cells.forEach((cell, i) => {
      const col = i % 3
      const row = Math.floor(i / 3)
      const box = rect(cell)
      near(box.left - origin.left, (7.25 + col * 66) * MM, `cell ${i} left`)
      near(box.top - origin.top, (12.9 + row * 33.9) * MM, `cell ${i} top`)
      near(box.width, 63.5 * MM, `cell ${i} width`)
      near(box.height, 33.9 * MM, `cell ${i} height`)
      expectInside(cell)
    })
    // The last cell ends inside the sheet, by its bottom margin.
    near(origin.bottom - rect(cells[23]!).bottom, 12.9 * MM, 'bottom margin')
  })

  it('4 × 10: a long name and a deep path stay inside their 45.7 × 25.4 mm label, the code at full height', async () => {
    await labels(
      things(40, () => LONG),
      'a4-4x10',
    )
    await print()
    expect(pages()).toHaveLength(1)
    const cells = [...pages()[0]!.querySelectorAll<HTMLElement>('.t-label')]
    expect(cells).toHaveLength(40)
    near(
      rect(cells[39]!).right - rect(pages()[0]!).left,
      (9.85 + 3 * 48.2 + 45.7) * MM,
      'last right',
    )
    for (const cell of cells) {
      expectInside(cell)
      // As high as the label less its blank edges, beside the text.
      const qr = rect(code(cell))
      near(qr.height, (25.4 - 2 - 0.8) * MM, 'code size')
      near(qr.width, qr.height, 'code square')
      expect(cell.textContent).toContain('…')
    }
  })

  it('prints the sheets alone: the app around them is not on paper, and the page is A4 without margins', async () => {
    await labels(things(3), 'a4-3x8')
    await print()
    const others = [...document.body.children].filter(
      (one) => !one.classList.contains('t-labels-print'),
    )
    expect(others.length).toBeGreaterThan(0)
    for (const one of others) expect(getComputedStyle(one).display).toBe('none')
    expect(document.querySelector('style[data-labels]')?.textContent).toBe(
      '@page { size: 210mm 297mm; margin: 0; }',
    )
  })
})

describe('labels on a label maker’s roll, printed', () => {
  it('each label is a page of its own size: 62 × 29 mm', async () => {
    await labels(things(3), '62x29')
    await print()
    const rolls = pages()
    expect(rolls).toHaveLength(3)
    for (const one of rolls) {
      near(rect(one).width, 62 * MM, 'width')
      near(rect(one).height, 29 * MM, 'height')
      const label = one.querySelector<HTMLElement>('.t-label')!
      near(rect(label).width, rect(one).width, 'label fills its page')
      expectInside(label)
    }
    expect(getComputedStyle(rolls[2]!).breakAfter).not.toBe('page')
    expect(document.querySelector('style[data-labels]')?.textContent).toBe(
      '@page { size: 62mm 29mm; margin: 0; }',
    )
  })

  it('29 × 90 mm: a long name still fits', async () => {
    await labels(
      things(1, () => LONG),
      '29x90',
    )
    await print()
    near(rect(pages()[0]!).width, 90 * MM, 'width')
    expectInside(pages()[0]!.querySelector<HTMLElement>('.t-label')!)
  })
})

describe('blank labels printed with the Things', () => {
  it('prints a Thing and 2 blank labels as 3 labels: the blanks a free code each, one after the other, a line across the name’s box to write it on', async () => {
    await labels(things(1), '62x29')
    ;[...document.querySelectorAll<HTMLButtonElement>('button')]
      .find((one) => one.textContent?.trim() === 'Add blank')!
      .click()
    const dialog = await vi.waitFor(() => {
      const open = document.querySelector<HTMLElement>('dialog[open][data-testid="labels-blanks"]')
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
        '000-041, 000-042',
      ),
    )
    ;[...dialog.querySelectorAll<HTMLButtonElement>('button')]
      .find((one) => one.textContent?.trim() === 'Add 2 blank labels')!
      .click()
    await vi.waitFor(() =>
      expect(document.querySelectorAll('.t-labels-print .t-label-page')).toHaveLength(3),
    )
    await flushPromises()

    await print()
    const printed = pages()
    expect(printed).toHaveLength(3)
    const [first, ...blanks] = printed.map((one) => one.querySelector<HTMLElement>('.t-label')!)
    expect(first!.textContent).toContain('Thing 1')
    expect(decodeSvgQr(code(first!).outerHTML)).toMatch(/\/000-001$/)
    // The name's box, where the Thing's name is: the same place on each label.
    const art = (label: Element) => rect(label.querySelector('.t-label__art')!)
    const nameBox = [...first!.querySelectorAll('.t-label__text')].find((one) =>
      one.textContent?.includes('Thing 1'),
    )!
    const name = rect(nameBox)
    const room = { x: name.left - art(first!).left, y: name.top - art(first!).top }
    // The Thing's name is words: no line across its box.
    expect(await longestInk(first!, { ...room, w: name.width, h: name.height })).toBeLessThan(
      name.width * 0.5,
    )
    for (const [at, blank] of blanks.entries()) {
      const label = `000-04${at + 1}`
      expect(blank.textContent).not.toContain('____')
      expect(blank.textContent).toContain(label)
      expect(blank.textContent).not.toContain('Thing')
      expect(decodeSvgQr(code(blank).outerHTML)).toMatch(new RegExp(`/${label}$`))
      // Its code is said by its label, not by the name it has none of.
      expect(code(blank).getAttribute('aria-label')).toBe(`QR code of blank label ${label}`)
      expectInside(blank)
      // Its name is a line to write on, across the whole of the name's box.
      expect(await longestInk(blank, { ...room, w: name.width, h: name.height })).toBeGreaterThan(
        name.width * 0.9,
      )
    }
  })
})

/**
 * The longest run of dark pixels in one row of `box` (CSS pixels from the
 * label's drawing's corner) of `label`'s drawing as painted, in CSS pixels.
 */
async function longestInk(label: Element, box: { x: number; y: number; w: number; h: number }) {
  const SCALE = 4
  const svg = label.querySelector<SVGSVGElement>('.t-label__art')!
  const { width, height } = rect(svg)
  const copy = svg.cloneNode(true) as SVGSVGElement
  copy.setAttribute('width', String(width * SCALE))
  copy.setAttribute('height', String(height * SCALE))
  const image = new Image()
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`
  await image.decode()
  const canvas = document.createElement('canvas')
  canvas.width = Math.ceil(width * SCALE)
  canvas.height = Math.ceil(height * SCALE)
  const context = canvas.getContext('2d')!
  context.drawImage(image, 0, 0)
  const [x0, y0] = [Math.floor(box.x * SCALE), Math.floor(box.y * SCALE)]
  const [w, h] = [Math.ceil(box.w * SCALE), Math.ceil(box.h * SCALE)]
  const { data } = context.getImageData(x0, y0, w, h)
  let longest = 0
  for (let y = 0; y < h; y++) {
    let run = 0
    for (let x = 0; x < w; x++) {
      const at = (y * w + x) * 4
      run = data[at + 3]! > 128 && data[at]! < 128 ? run + 1 : 0
      longest = Math.max(longest, run)
    }
  }
  return longest / SCALE
}

describe('the label page on screen', () => {
  it('on a phone the A4 sheets are shrunk to the column, and the print copy is not shown', async () => {
    await labels(things(30), 'a4-3x8', 390)
    const sheet = document.querySelector<HTMLElement>('#t-labels-panel .t-label-page')!
    expect(rect(sheet).right).toBeLessThanOrEqual(390)
    expect(rect(sheet).width).toBeGreaterThan(250)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
    expect(getComputedStyle(document.querySelector('.t-labels-print')!).display).toBe('none')
  })
})

describe('a sheet’s labels drawn with a template', () => {
  const template = (id: string, name: string, size: string, items: unknown[]) => ({
    id,
    name,
    size,
    definition: { name, size, items },
  })
  const SERIAL = template('019f0000-0000-7000-8000-0000000000e1', 'Serial tag', '12x40', [
    { qrcode: { x: 0, y: 0, size: 12 } },
    { text: 'S/N {field:Serial}', x: 13, y: 2, font: 9 },
  ])
  const WHERE = template('019f0000-0000-7000-8000-0000000000e2', 'With the path', '30x60', [
    { qrcode: { x: 0, y: 0, size: 20 } },
    { text: '{name}', x: 22, y: 1, font: 9 },
    { text: '{path}', x: 1, y: 22, width: 58, font: 6, lines: 2 },
  ])
  const withSerials = (count: number) =>
    things(count).map((one, i) => ({
      ...one,
      applied_classes: [{ fields: [{ name: 'Serial', value: `SN-${i + 1}` }] }],
    }))
  const cells = () => [...document.querySelectorAll<HTMLElement>('#t-labels-panel .t-label')]
  const words = (cell: Element) =>
    [...cell.querySelectorAll('tspan')].map((one) => one.textContent).join(' ')
  const chosen = () =>
    document
      .querySelector<HTMLSelectElement>('aside[aria-label="Print"] select[aria-label="Template"]')
      ?.selectedOptions[0]?.textContent?.trim()
  async function choose(label: string) {
    const select = document.querySelector<HTMLSelectElement>(
      'aside[aria-label="Print"] select[aria-label="Template"]',
    )!
    const option = [...select.options].find((one) => one.textContent?.trim() === label)!
    select.value = option.value
    select.dispatchEvent(new Event('change'))
    await flushPromises()
  }

  it('fills each label with three Things for “3 per label”, a slot each, the last label’s spare slots blank', async () => {
    await labels(things(7), 'a4-3x8')
    await choose('3 per label · QR + code')
    await vi.waitFor(() => expect(cells()).toHaveLength(3))
    const slots = cells().map((cell) =>
      [...cell.querySelectorAll('[data-testid="label-slot"]')].map(
        (slot) => slot.querySelector('svg[role="img"]')?.getAttribute('aria-label') ?? null,
      ),
    )
    expect(slots).toEqual([
      ['QR code of Thing 1', 'QR code of Thing 2', 'QR code of Thing 3'],
      ['QR code of Thing 4', 'QR code of Thing 5', 'QR code of Thing 6'],
      ['QR code of Thing 7', null, null],
    ])
    // Each code whole under its QR code; a dashed cut after each Thing.
    expect(cells().map(words)).toEqual([
      '000-001 000-002 000-003',
      '000-004 000-005 000-006',
      '000-007',
    ])
    expect(cells().map((cell) => cell.querySelectorAll('[data-testid="slot-cut"]').length)).toEqual(
      [2, 2, 1],
    )
    expect(document.querySelector('.t-labels__sum')?.textContent?.trim()).toBe('1 sheet of A4')
    await print()
    const printed = [...pages()[0]!.querySelectorAll<HTMLElement>('.t-label')]
    expect(printed).toHaveLength(3)
    for (const cell of printed) expectInside(cell)
  })

  it('draws every label with the template chosen, its field per Thing; another template redraws them all', async () => {
    withTemplates([SERIAL])
    localStorage.setItem(
      'thinginator.labels.sheetTemplates',
      JSON.stringify({ 'a4-3x8': SERIAL.id }),
    )
    await labels(withSerials(5), 'a4-3x8')
    await vi.waitFor(() => expect(words(cells()[0]!)).toBe('S/N SN-1'))
    expect(cells().map(words)).toEqual(['S/N SN-1', 'S/N SN-2', 'S/N SN-3', 'S/N SN-4', 'S/N SN-5'])
    // Its 12 × 40 mm scaled to the 63.5 mm label, the code still one that reads.
    for (const [i, cell] of cells().entries()) {
      expect(decodeSvgQr(code(cell).outerHTML)).toMatch(new RegExp(`/000-00${i + 1}$`))
      expect(rect(code(cell)).width / rect(cell).width).toBeGreaterThan(0.25)
    }

    await choose('QR + name + code')
    expect(cells().map(words)).toEqual([1, 2, 3, 4, 5].map((n) => `Thing ${n} 000-00${n}`))
    // Printed as shown, and kept for this stock in the workspace.
    expect([...document.querySelectorAll('.t-labels-print .t-label')].map(words)).toEqual(
      cells().map(words),
    )
    await vi.waitFor(() =>
      expect(api.setLabelTemplateDefault).toHaveBeenCalledWith(
        'sheet:a4-3x8',
        'builtin:qr-name-code',
      ),
    )
  })

  it('starts a stock with the template last picked for it in the workspace, on any device', async () => {
    withTemplates([SERIAL])
    await labels(withSerials(2), 'a4-cut', 1280, '81')
    expect(chosen()).toBe('QR + name + code')
    await choose('Big code')
    await vi.waitFor(() =>
      expect(api.setLabelTemplateDefault).toHaveBeenCalledWith('sheet:a4-cut', 'builtin:big-code'),
    )

    // Another workspace starts with its own; this one, read anew on a device
    // that kept nothing, with the pick, for that stock only.
    wrapper!.unmount()
    localStorage.clear()
    await labels(withSerials(2), 'a4-cut', 1280, '82')
    expect(chosen()).toBe('QR + name + code')
    wrapper!.unmount()
    await labels(withSerials(2), 'a4-cut', 1280, '81')
    await vi.waitFor(() => expect(chosen()).toBe('Big code'))
    wrapper!.unmount()
    await labels(withSerials(2), 'a4-3x8', 1280, '81')
    expect(chosen()).toBe('QR + name + code')
  })

  it('has no "Where it lives": the place is on a label only where its template names it', async () => {
    withTemplates([WHERE])
    await labels(things(2), 'a4-3x8')
    expect(document.body.textContent).not.toContain('Where it lives')
    // QR + name + code, until another is chosen: no place on it.
    for (const cell of cells()) expect(words(cell)).not.toMatch(/Garage|Blue box/)

    await vi.waitFor(() =>
      expect(document.querySelector('select[aria-label="Template"]')?.textContent).toContain(
        'With the path, 30 × 60 mm',
      ),
    )
    await choose('With the path, 30 × 60 mm')
    for (const cell of cells()) {
      expect(words(cell)).toContain('Garage › Shelf by the door, top ›')
      expect(words(cell)).toContain('Blue box')
      expectInside(cell)
    }
  })

  for (const width of [390, 1280]) {
    it(`puts Label stock and Template on one line at ${width}, the page its width`, async () => {
      await labels(things(3), 'a4-4x10', width)
      const field = (name: string) =>
        document
          .querySelector<HTMLElement>(`aside[aria-label="Print"] select[aria-label="${name}"]`)!
          .getBoundingClientRect()
      expect(Math.abs(field('Label stock').top - field('Template').top)).toBeLessThan(2)
      expect(field('Label stock').right).toBeLessThanOrEqual(field('Template').left)
      expect(field('Template').right).toBeLessThanOrEqual(width)
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
    })
  }
})

describe('an A4 sheet cut by hand, labels at a size typed in', () => {
  const field = (name: string) =>
    [...document.querySelectorAll<HTMLElement>('aside[aria-label="Print"] .ik-field')].find(
      (one) => one.querySelector('.ik-field__label')?.textContent?.trim() === name,
    )
  const input = (name: string) => field(name)!.querySelector<HTMLInputElement>('input')!
  async function type(name: string, value: number) {
    const one = input(name)
    one.focus()
    one.value = String(value)
    one.dispatchEvent(new Event('input', { bubbles: true }))
    one.dispatchEvent(new Event('change', { bubbles: true }))
    one.blur()
    await flushPromises()
  }
  /** Every guide line on a sheet, in the page's pixels from its top left. */
  function guides(sheet: HTMLElement) {
    const svg = sheet.querySelector<SVGSVGElement>('[data-testid="cut-guides"]')!
    const toPx = rect(sheet).width / svg.viewBox.baseVal.width
    return [...svg.querySelectorAll('line')].map((line) => {
      const at = (name: string) => Number(line.getAttribute(name)) * toPx
      return { x1: at('x1'), y1: at('y1'), x2: at('x2'), y2: at('y2') }
    })
  }

  it('shows Width and Height for it alone, and tiles 50 × 25 mm labels 3 × 11 to an A4 page, cut guides on every cut', async () => {
    await labels(things(3), 'a4-3x8')
    expect(field('Width')).toBeUndefined()
    expect(field('Height')).toBeUndefined()
    wrapper?.unmount()
    document.body.innerHTML = ''

    await labels(things(40), 'a4-cut')
    expect(input('Width').value).toBe('50')
    expect(input('Height').value).toBe('25')
    await print()
    const sheets = pages()
    // 194 × 281 mm inside the 8 mm margin: 3 across, 11 down; the rest on a second page.
    expect(sheets).toHaveLength(2)
    near(rect(sheets[0]!).width, 210 * MM, 'sheet width')
    const cells = [...sheets[0]!.querySelectorAll<HTMLElement>('.t-label')]
    expect(cells).toHaveLength(33)
    expect(sheets[1]!.querySelectorAll('.t-label')).toHaveLength(7)
    const origin = rect(sheets[0]!)
    for (const cell of cells) {
      near(rect(cell).width, 50 * MM, 'label width')
      near(rect(cell).height, 25 * MM, 'label height')
      // Inside the page by its margin at least.
      expect(rect(cell).left - origin.left).toBeGreaterThanOrEqual(8 * MM - 0.5)
      expect(origin.bottom - rect(cell).bottom).toBeGreaterThanOrEqual(8 * MM - 0.5)
      expectInside(cell)
    }
    // A guide down every column's edges and across every row's, where the cuts go.
    const lines = guides(sheets[0]!)
    const downs = lines.filter((one) => one.x1 === one.x2).map((one) => one.x1)
    const acrosses = lines.filter((one) => one.y1 === one.y2).map((one) => one.y1)
    expect(downs).toHaveLength(4)
    expect(acrosses).toHaveLength(12)
    for (const cell of cells) {
      const box = rect(cell)
      for (const edge of [box.left, box.right])
        expect(Math.min(...downs.map((x) => Math.abs(x - (edge - origin.left))))).toBeLessThan(0.75)
      for (const edge of [box.top, box.bottom])
        expect(Math.min(...acrosses.map((y) => Math.abs(y - (edge - origin.top))))).toBeLessThan(
          0.75,
        )
    }
    // They print, in a light grey.
    const line = sheets[0]!.querySelector('[data-testid="cut-guides"] line')!
    expect(getComputedStyle(line).stroke).toBe('rgb(180, 180, 180)')
    // The second page's guides reach as far as its labels: 7 labels, 3 rows.
    expect(guides(sheets[1]!).filter((one) => one.y1 === one.y2)).toHaveLength(4)
  })

  it('lays out again for a size typed in, kept on the device for the next visit', async () => {
    await labels(things(20), 'a4-cut')
    await type('Width', 70)
    await type('Height', 30)
    await print()
    // 194 / 70 → 2 across, 281 / 30 → 9 down.
    await vi.waitFor(() => expect(pages()[0]!.querySelectorAll('.t-label')).toHaveLength(18))
    expect(pages()).toHaveLength(2)
    near(rect(pages()[0]!.querySelector('.t-label')!).width, 70 * MM, 'label width')
    for (const cell of pages()[0]!.querySelectorAll<HTMLElement>('.t-label')) expectInside(cell)
    await cdp().send('Emulation.setEmulatedMedia', { media: '' })
    wrapper?.unmount()
    document.body.innerHTML = ''

    await labels(things(2), 'a4-cut')
    expect(input('Width').value).toBe('70')
    expect(input('Height').value).toBe('30')
  })

  it('a workspace template picked takes its own size', async () => {
    const SHELF = {
      id: '019f0000-0000-7000-8000-0000000000e3',
      name: 'Shelf label',
      size: '15x40',
      definition: {
        name: 'Shelf label',
        size: '15x40',
        items: [{ qrcode: { x: 0, y: 0, size: 15 } }, { text: '{code}', x: 16, y: 4, font: 12 }],
      },
    }
    withTemplates([SHELF])
    await labels(things(2), 'a4-cut')
    const select = document.querySelector<HTMLSelectElement>(
      'aside[aria-label="Print"] select[aria-label="Template"]',
    )!
    await vi.waitFor(() => expect(select.textContent).toContain('Shelf label, 15 × 40 mm'))
    select.value = [...select.options].find((one) =>
      one.textContent?.includes('Shelf label'),
    )!.value
    select.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(input('Width').value).toBe('40')
    expect(input('Height').value).toBe('15')
  })

  for (const width of [390, 1280]) {
    it(`puts Width and Height on one line at ${width}, the page its width`, async () => {
      await labels(things(5), 'a4-cut', width)
      const box = (name: string) => input(name).getBoundingClientRect()
      expect(Math.abs(box('Width').top - box('Height').top)).toBeLessThan(2)
      expect(box('Width').right).toBeLessThanOrEqual(box('Height').left)
      expect(box('Height').right).toBeLessThanOrEqual(width)
      expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)
      const sheet = document.querySelector<HTMLElement>('#t-labels-panel .t-label-page')!
      expect(rect(sheet).right).toBeLessThanOrEqual(width)
    })
  }
})

// The print card stands beside a long queue on a desktop: however tall its
// stock makes it, its one Print stays on the screen while the list scrolls.
describe('the Print on card beside a long queue', () => {
  const cases = [
    ['a4-cut', 1280, 720],
    ['a4-cut', 1280, 800],
    ['a4-cut', 1440, 900],
    ['a4-3x8', 1280, 720],
  ] as const
  for (const [format, width, height] of cases) {
    it(`keeps Print on a ${width} × ${height} screen with ${format}, the list scrolled`, async () => {
      await labels(things(40), format, width)
      await page.viewport(width, height)
      ;[...document.querySelectorAll<HTMLButtonElement>('button')]
        .find((one) => one.textContent?.trim() === 'Show all 40')
        ?.click()
      await flushPromises()
      const room = document.documentElement.scrollHeight - innerHeight
      expect(room, 'the list is longer than the screen').toBeGreaterThan(height)
      for (const share of [0.25, 0.5, 0.75]) {
        scrollTo(0, room * share)
        await new Promise(requestAnimationFrame)
        const button = rect(document.querySelector('[data-testid="labels-print"]')!)
        expect(button.top, `${share}`).toBeGreaterThanOrEqual(0)
        expect(button.bottom, `${share}`).toBeLessThanOrEqual(innerHeight)
      }
      // What the card holds behind Print is still reached: its body scrolls
      // to the end, and it is the card's one scroller (the sheets in it do
      // not scroll on their own).
      const body = document.querySelector<HTMLElement>('aside[aria-label="Print"] .t-labels__body')!
      const sheets = body.querySelector<HTMLElement>('.t-labels__sheets')!
      expect(sheets.scrollHeight, 'the sheets scroll on their own').toBeLessThanOrEqual(
        sheets.clientHeight + 1,
      )
      body.scrollTop = body.scrollHeight
      await new Promise(requestAnimationFrame)
      expect(body.scrollTop + body.clientHeight).toBeGreaterThanOrEqual(body.scrollHeight - 1)
      const last = [...sheets.querySelectorAll('.t-label-page')].at(-1)!
      expect(rect(last).bottom, 'the last sheet reached').toBeLessThanOrEqual(rect(body).bottom + 1)
      expect(rect(body).bottom).toBeLessThanOrEqual(
        rect(document.querySelector('[data-testid="labels-print"]')!).top,
      )
      scrollTo(0, 0)
    })
  }
})

describe('a sheet label’s words: smaller before they are cut', () => {
  // The asset code as the app writes it, 000-001: 7 characters, like TH-0001.
  const coded = things
  const SMALLEST = (5 * 25.4) / 72
  /** Each text item of a label: its words, and whether they lie inside their box. */
  function texts(cell: Element) {
    return [...cell.querySelectorAll<SVGSVGElement>('.t-label__text')].map((box) => {
      const words = box.querySelector('text')!
      return {
        words: [...words.querySelectorAll('tspan')].map((one) => one.textContent).join(' '),
        inside: rect(words).width <= rect(box).width + 0.5,
        // The font as printed, in mm: a built-in template is drawn at the label's own size.
        mm: Number(words.getAttribute('font-size')) / 100,
      }
    })
  }

  for (const [stock, size] of [
    ['a4-4x10', '45.7 × 25.4'],
    ['a4-3x8', '63.5 × 33.9'],
  ] as const) {
    for (const template of ['qr-code', 'qr-name-code', 'qr-name-place'] as const) {
      it(`${size} mm, ${template}: every word whole, inside its box, the QR still read`, async () => {
        localStorage.setItem(
          'thinginator.labels.sheetTemplates',
          JSON.stringify({ [stock]: `builtin:${template}` }),
        )
        await labels(coded(4), stock)
        await print()
        const cells = [...pages()[0]!.querySelectorAll<HTMLElement>('.t-label')]
        for (const [i, cell] of cells.entries()) {
          const all = texts(cell)
          const words = all.map((one) => one.words).join(' ')
          expect(words).not.toContain('…')
          if (template === 'qr-name-place') expect(words).toBe(`Thing ${i + 1} Blue box`)
          else expect(words).toContain(`000-00${i + 1}`)
          for (const one of all) {
            expect(one.inside, one.words).toBe(true)
            expect(one.mm).toBeGreaterThanOrEqual(SMALLEST - 0.01)
          }
          expectInside(cell)
          expect(decodeSvgQr(code(cell).outerHTML)).toMatch(new RegExp(`/000-00${i + 1}$`))
          expect(rect(code(cell)).width).toBeGreaterThanOrEqual(12 * MM - 0.5)
        }
      })
    }
  }

  it('on a short hand-cut label the QR gives way a little, so the code prints at 6 pt or more', async () => {
    localStorage.setItem('thinginator.labels.cutSize', JSON.stringify({ width: 26, height: 17 }))
    localStorage.setItem(
      'thinginator.labels.sheetTemplates',
      JSON.stringify({ 'a4-cut': 'builtin:qr-code' }),
    )
    await labels(coded(3), 'a4-cut')
    await print()
    for (const [i, cell] of pages()[0]!.querySelectorAll<HTMLElement>('.t-label').entries()) {
      const [number] = texts(cell)
      expect(number!.words).toBe(`000-00${i + 1}`)
      expect(number!.inside).toBe(true)
      expect(number!.mm).toBeGreaterThanOrEqual((6 * 25.4) / 72)
      expect(rect(code(cell)).width).toBeGreaterThanOrEqual(12 * MM - 0.5)
      expect(decodeSvgQr(code(cell).outerHTML)).toMatch(new RegExp(`/000-00${i + 1}$`))
      expectInside(cell)
    }
  })

  it('goes no smaller than 5 pt: a name too long for that is cut with "…" there', async () => {
    await labels(
      coded(2).map((one) => ({ ...one, name: LONG })),
      'a4-4x10',
    )
    await print()
    for (const cell of pages()[0]!.querySelectorAll<HTMLElement>('.t-label')) {
      const [name, number] = texts(cell)
      expect(name!.words).toContain('…')
      expect(name!.mm).toBeGreaterThanOrEqual(SMALLEST - 0.01)
      expect(number!.words).toMatch(/^000-00\d$/)
    }
  })
})
