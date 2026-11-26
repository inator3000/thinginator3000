// The Things table's Name cell (Misaka, topic 1144): the picture and the name
// sit on the cell's middle, as every other cell's text does; Select puts its
// checkbox where the picture was, so no column moves or narrows as selecting
// starts and ends; and the name is no underlined link until a mouse is over
// it. Measured in Chromium with the kit's and the app's styles, at Windows'
// scales and on a touch screen too (the projects in vitest.browser.config.ts).
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  lists: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { transport, workspaceStore } from '../../src/api/client'
import { clearImageCache } from '../../src/lib/files'
import ThingsView from '../../src/views/things/ThingsView.vue'

// Short names: the Name column as wide as its widest, not held at its most.
const NAMES = ['LILYGO T-Echo', 'DUKA PS1', 'Pi']
const LONG = 'LILYGO T-Echo 868MHz (With BME280) and its spare battery'
const thing = (index: number) => ({
  id: `019f0000-0000-7000-8000-${String(index).padStart(12, '0')}`,
  parent_id: null,
  name: NAMES[index],
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'LILYGO',
  model: 'T-Echo',
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [{ id: 'p', name: 'Garage', is_place: true }],
  children_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  // The first one has a photo, the others their initials.
  cover: index
    ? null
    : {
        id: '019f0000-0000-7000-8000-000000000200',
        thumbnail_url: `/api/things/${index}/photos/p/thumbnail`,
        width: 1,
        height: 1,
      },
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  fields: {},
})

let wrapper: ReturnType<typeof mount> | undefined

async function photo() {
  const canvas = new OffscreenCanvas(40, 40)
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = 'rgb(30, 60, 220)'
  ctx.fillRect(0, 0, 40, 40)
  return canvas.convertToBlob({ type: 'image/png' })
}

beforeEach(async () => {
  localStorage.clear()
  // The list's keyboard stop is remembered for the tab (ik-list-keys:things):
  // a row an earlier spec focused would be the one Tab lands on.
  sessionStorage.clear()
  vi.spyOn(transport, 'request').mockResolvedValue((await photo()) as never)
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: [0, 1, 2].map(thing),
    next_cursor: null,
    has_more: false,
    total: 3,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  clearImageCache()
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function openTable() {
  localStorage.setItem('thinginator.view', 'table')
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push('/things?cols=name,place,status,quantity,maker,model&view=table')
  await router.isReady()
  await Promise.all([document.fonts.load('14px Inter'), document.fonts.load('500 14px Inter')])
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
  expect(document.querySelector('.ik-data-table')).not.toBeNull()
  const shown = document.querySelector<HTMLImageElement>('tbody .t-thumb__photo')
  expect(shown).not.toBeNull()
  await shown!.decode()
}

const nameCells = () => [...document.querySelectorAll<HTMLElement>('tbody td.ik-data-table__lead')]
const middle = (box: DOMRect) => box.top + box.height / 2

/** How far each part of a row's Name cell sits off the cell's middle, in px. */
function offMiddle(cell: HTMLElement) {
  // The middle inside the cell's line at the bottom.
  const centre = cell.getBoundingClientRect().top + cell.clientTop + cell.clientHeight / 2
  const parts = {
    // The picture, or Select's checkbox in its place.
    lead: cell.querySelector('.t-thumb, .ik-check__box'),
    text: cell.querySelector('.t-table__name-text'),
  }
  return Object.fromEntries(
    Object.entries(parts).map(([part, one]) => {
      expect(one, part).toBeTruthy()
      return [part, Math.abs(middle(one!.getBoundingClientRect()) - centre)]
    }),
  )
}

/** Each column's left edge and width, header and body. */
function columns() {
  return [
    ...document.querySelectorAll<HTMLElement>(
      '.ik-data-table thead th, .ik-data-table tbody tr:first-child > td',
    ),
  ].map((one) => {
    const box = one.getBoundingClientRect()
    return `${box.x.toFixed(2)}+${box.width.toFixed(2)}`
  })
}

const selectButton = () => document.querySelector<HTMLButtonElement>('button.t-select-toggle')

for (const [width, height] of [
  [1280, 800],
  [390, 844],
]) {
  it(`at ${width}px the picture and the name sit on the Name cell's middle, selecting or not`, async () => {
    await page.viewport(width, height)
    await openTable()
    const rowHeight = nameCells()[0]!.getBoundingClientRect().height
    for (const cell of nameCells()) {
      const off = offMiddle(cell)
      expect(off.lead, cell.textContent ?? '').toBeLessThanOrEqual(0.5)
      expect(off.text, cell.textContent ?? '').toBeLessThanOrEqual(0.5)
    }
    selectButton()?.click()
    await settle()
    expect(document.querySelector('.t-table__pick')).not.toBeNull()
    for (const cell of nameCells()) {
      const off = offMiddle(cell)
      expect(off.lead, cell.textContent ?? '').toBeLessThanOrEqual(0.5)
      expect(off.text, cell.textContent ?? '').toBeLessThanOrEqual(0.5)
    }
    // The row is as tall as before.
    expect(nameCells()[0]!.getBoundingClientRect().height).toBe(rowHeight)
  })

  for (const long of [false, true]) {
    it(`at ${width}px no column moves or narrows as selecting starts and ends${long ? ", a name past the column's most" : ''}`, async () => {
      await page.viewport(width, height)
      // A long name: the Name column held at its most, the others cut short.
      if (long)
        api.listThings.mockResolvedValue({
          items: [thing(0), { ...thing(1), name: LONG }, thing(2)],
          next_cursor: null,
          has_more: false,
          total: 3,
        })
      await openTable()
      const before = columns()
      const text = nameCells().map(
        (cell) => cell.querySelector('.t-table__name-text')!.getBoundingClientRect().left,
      )
      selectButton()?.click()
      await settle()
      expect(document.querySelectorAll('.t-table__pick input[type="checkbox"]')).toHaveLength(3)
      expect(columns()).toEqual(before)
      // The name starts where it did: the checkbox took the picture's place.
      expect(
        nameCells().map(
          (cell) => cell.querySelector('.t-table__name-text')!.getBoundingClientRect().left,
        ),
      ).toEqual(text)
      selectButton()?.click()
      await settle()
      expect(document.querySelector('.t-table__pick')).toBeNull()
      expect(columns()).toEqual(before)
    })
  }
}

/** Each row's name text: its box and its glyphs' box, where the eye reads it. */
function nameBoxes() {
  return nameCells().map((cell) => {
    const text = cell.querySelector<HTMLElement>('.t-table__name-text')!
    const glyphs = document.createRange()
    glyphs.selectNodeContents(text)
    const [box, ink] = [text.getBoundingClientRect(), glyphs.getBoundingClientRect()]
    return { left: box.left, top: box.top, height: box.height, inkLeft: ink.left, inkTop: ink.top }
  })
}

for (const [width, height] of [
  [1280, 800],
  [390, 844],
]) {
  it(`at ${width}px the name stays exactly where it is as selecting starts and ends`, async () => {
    await page.viewport(width, height)
    await openTable()
    const before = nameBoxes()
    selectButton()?.click()
    await settle()
    expect(document.querySelector('.t-table__pick')).not.toBeNull()
    const selecting = nameBoxes()
    selectButton()?.click()
    await settle()
    const after = nameBoxes()
    for (const [at, rest] of before.entries()) {
      for (const now of [selecting[at]!, after[at]!]) {
        for (const key of Object.keys(rest) as (keyof typeof rest)[]) {
          // The same position, not a close one: within the layout's unit, a
          // 64th of a pixel (half a pixel off repaints the name a pixel over).
          expect(Math.abs(now[key] - rest[key]), `row ${at} ${key}`).toBeLessThan(1 / 64)
        }
      }
    }
  })
}

it('the name is not underlined at rest, and is under a mouse and with keyboard focus', async () => {
  await page.viewport(1280, 800)
  await openTable()
  const link = document.querySelector<HTMLAnchorElement>('tbody a.t-table__name')!
  const text = link.querySelector<HTMLElement>('.t-table__name-text')!
  const line = () => getComputedStyle(text).textDecorationLine
  const hovers = matchMedia('(hover: hover) and (pointer: fine)').matches
  // At rest: the page's real mouse is wherever the spec before this one left
  // it, which can be over the first row's name. Not moved on a touch screen,
  // where the next file's taps would leave its buttons :active.
  if (hovers) await userEvent.unhover(link)
  expect(line()).toBe('none')
  // A mouse over it, where a pointer hovers (not a touch screen).
  if (hovers) {
    await userEvent.hover(link)
    expect(line()).toBe('underline')
    await userEvent.unhover(link)
    expect(line()).toBe('none')
  }
  // Tab onto the name: focus-visible underlines it.
  document.querySelector<HTMLElement>('input[aria-label="Search things"]')!.focus()
  for (let step = 0; step < 40 && document.activeElement !== link; step++) await userEvent.tab()
  expect(document.activeElement).toBe(link)
  expect(link.matches(':focus-visible')).toBe(true)
  expect(line()).toBe('underline')
  // While selecting, the name is a checkbox's label, no link: never underlined.
  selectButton()?.click()
  await settle()
  const plain = document.querySelector<HTMLElement>('.t-table__pick .t-table__name-text')!
  expect(getComputedStyle(plain).textDecorationLine).toBe('none')
})

it('at 390px a long name is cut short inside its cell, selecting or not', async () => {
  await page.viewport(390, 844)
  api.listThings.mockResolvedValue({
    items: [thing(0), { ...thing(1), name: LONG }],
    next_cursor: null,
    has_more: false,
    total: 2,
  })
  await openTable()
  const cutShort = () => {
    const cell = nameCells()[1]!
    const text = cell.querySelector<HTMLElement>('.t-table__name-text')!
    const right =
      cell.getBoundingClientRect().right - Number.parseFloat(getComputedStyle(cell).paddingRight)
    // Inside the cell's padding, with an ellipsis: wider than it shows.
    expect(text.getBoundingClientRect().right).toBeLessThanOrEqual(right)
    expect(text.scrollWidth).toBeGreaterThan(text.clientWidth)
  }
  cutShort()
  selectButton()?.click()
  await settle()
  expect(document.querySelector('.t-table__pick')).not.toBeNull()
  cutShort()
})
