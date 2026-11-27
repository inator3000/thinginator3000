// The label page as the printer gets it (print media, in Chromium with the
// kit's and the app's styles): each A4 sheet a page of A4 with its labels in
// the stock's cells, from its margins, a sheet's worth to a page; a label
// maker's label a page of its own size; and every label's code and words
// inside its label, however long the name. On screen the sheets fit a phone.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { cdp, page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({ getThing: vi.fn(), listThings: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import LabelsView from '../../src/views/things/LabelsView.vue'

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
const print = () => cdp().send('Emulation.setEmulatedMedia', { media: 'print' })

afterEach(async () => {
  await cdp().send('Emulation.setEmulatedMedia', { media: '' })
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  localStorage.clear()
  document.body.innerHTML = ''
})

const pages = () => [...document.querySelectorAll<HTMLElement>('.t-labels-print .t-label-page')]
const rect = (el: Element) => el.getBoundingClientRect()
const near = (actual: number, expected: number, what: string) =>
  expect(Math.abs(actual - expected), `${what}: ${actual} vs ${expected}`).toBeLessThan(0.75)

function expectInside(label: HTMLElement) {
  const box = rect(label)
  for (const part of label.querySelectorAll(
    '.t-label__code, .t-label__name, .t-label__number, .t-label__path',
  )) {
    const inner = rect(part)
    expect(inner.left, part.className).toBeGreaterThanOrEqual(box.left - 0.5)
    expect(inner.top, part.className).toBeGreaterThanOrEqual(box.top - 0.5)
    expect(inner.right, part.className).toBeLessThanOrEqual(box.right + 0.5)
    expect(inner.bottom, part.className).toBeLessThanOrEqual(box.bottom + 0.5)
  }
  // The words do not run past their own box either: cut, not spilled.
  for (const part of label.querySelectorAll<HTMLElement>('.t-label__number')) {
    expect(part.scrollWidth).toBeLessThanOrEqual(part.clientWidth + 1)
  }
}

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
      const code = rect(cell.querySelector('.t-label__code')!)
      near(code.width, (25.4 - 3) * MM, 'code size')
      near(code.height, code.width, 'code square')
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
    const sheet = document.querySelector<HTMLElement>('.t-labels__preview .t-label-page')!
    expect(rect(sheet).right).toBeLessThanOrEqual(390)
    expect(rect(sheet).width).toBeGreaterThan(250)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
    expect(getComputedStyle(document.querySelector('.t-labels-print')!).display).toBe('none')
  })
})
