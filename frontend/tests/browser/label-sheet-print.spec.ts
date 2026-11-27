// The label page as the printer gets it (print media, in Chromium with the
// kit's and the app's styles): each A4 sheet a page of A4 with its labels in
// the stock's cells, from its margins, a sheet's worth to a page; a label
// maker's label a page of its own size; and every label's code and words
// inside its label, however long the name. Each label is drawn with the
// template chosen for the stock: any built-in or workspace one, its fields
// filled per Thing, the place on it only where the template names it. On
// screen the sheets fit a phone.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cdp, page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  labelTemplates: vi.fn(async () => ({ items: [] as unknown[], defaults: {} })),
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

async function labels(items: ReturnType<typeof things>, format: string, width = 1280) {
  await page.viewport(width, 900)
  workspaceStore.sync({
    workspaces: [{ id: '7', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: '7',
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
  api.labelTemplates.mockResolvedValue({ items, defaults: {} })
  applyLabelTemplates({ items, defaults: {} } as never)
}
const print = () => cdp().send('Emulation.setEmulatedMedia', { media: 'print' })

afterEach(async () => {
  await cdp().send('Emulation.setEmulatedMedia', { media: '' })
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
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
  async function choose(label: string) {
    const select = document.querySelector<HTMLSelectElement>(
      'aside[aria-label="Print"] select[aria-label="Template"]',
    )!
    const option = [...select.options].find((one) => one.textContent?.trim() === label)!
    select.value = option.value
    select.dispatchEvent(new Event('change'))
    await flushPromises()
  }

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
    // Printed as shown, and kept for this stock.
    expect([...document.querySelectorAll('.t-labels-print .t-label')].map(words)).toEqual(
      cells().map(words),
    )
    expect(JSON.parse(localStorage.getItem('thinginator.labels.sheetTemplates')!)).toEqual({
      'a4-3x8': 'builtin:qr-name-code',
    })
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
