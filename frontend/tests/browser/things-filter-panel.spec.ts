// The Things Filters panel in a browser: two columns on a desktop (the
// keyboard down the first, then the second), one in the phone's sheet; its
// From/To pairs side by side within the panel, and a date field's calendar,
// a popup of its own, picked from without the panel closing under it.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  lists: vi.fn(),
  // The workspace's default search, as a workspace starts with it.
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
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingsView from '../../src/views/things/ThingsView.vue'

const thing = (name: string) => ({
  id: `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`,
  parent_id: null,
  name,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [],
  children_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
})

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  api.listThings.mockResolvedValue({
    items: [thing('batteries'), thing('box')],
    next_cursor: null,
    has_more: false,
    total: 2,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openThings(q = '') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(q ? `/things?q=${encodeURIComponent(q)}` : '/things')
  await router.isReady()
  await Promise.all([document.fonts.load('13px Inter'), document.fonts.load('600 13px Inter')])
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

const frame = () => new Promise((resolve) => requestAnimationFrame(resolve))
const panel = () => document.querySelector<HTMLElement>('.ik-filter-toolbar__panel')
const field = () => document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')
const control = (label: string) =>
  panel()?.querySelector<HTMLInputElement>(`[aria-label="${label}"]`) ?? null

async function openPanel() {
  document.querySelector<HTMLButtonElement>('.ik-filter-toolbar__button')?.click()
  await flushPromises()
  await frame()
}

it('picks a day from a date field’s calendar inside the panel, which stays open', async () => {
  await page.viewport(1280, 900)
  await openThings('gpu')
  await openPanel()
  expect(panel()?.matches(':popover-open')).toBe(true)

  const from = control('Bought from') as HTMLInputElement
  const glyph = from.parentElement?.querySelector<HTMLButtonElement>('.ik-date__icon')
  await userEvent.click(glyph as HTMLButtonElement)
  await flushPromises()
  await frame()
  const calendar = from.parentElement?.querySelector<HTMLElement>('.ik-date__popup')
  expect(calendar?.matches(':popover-open')).toBe(true)
  expect(panel()?.matches(':popover-open')).toBe(true)

  const day = calendar?.querySelector<HTMLButtonElement>(
    'button.ik-calendar__day:not(.ik-calendar__day--outside)',
  )
  const picked = day?.dataset.day as string
  expect(picked).toMatch(/^\d{4}-\d{2}-\d{2}$/u)
  await userEvent.click(day as HTMLButtonElement)
  await flushPromises()
  await frame()
  expect(field()?.value).toBe(`gpu bought>=${picked}`)
  expect(control('Bought from')?.value).toBe(picked)
  expect(panel()?.matches(':popover-open')).toBe(true)
})

it('fits each From/To pair side by side in the panel, the date whole', async () => {
  await page.viewport(1280, 900)
  await openThings('bought:2025-01-01..2025-12-31 price:1000..25000')
  await openPanel()
  const box = panel()?.getBoundingClientRect() as DOMRect
  for (const label of ['Bought', 'Warranty', 'Added', 'Changed', 'Price']) {
    const from = (control(`${label} from`) as HTMLElement).closest('.ik-control') as HTMLElement
    const to = (control(`${label} to`) as HTMLElement).closest('.ik-control') as HTMLElement
    const a = from.getBoundingClientRect()
    const b = to.getBoundingClientRect()
    expect(Math.abs(a.top - b.top), label).toBeLessThan(1)
    expect(a.right, label).toBeLessThanOrEqual(b.left)
    expect(a.left, label).toBeGreaterThanOrEqual(box.left)
    expect(b.right, label).toBeLessThanOrEqual(box.right)
  }
  // The date's text is not cut short in its field: the field's own text box
  // (the control less its glyphs) holds the date as the browser writes it.
  for (const label of ['Bought from', 'Bought to']) {
    const input = control(label) as HTMLInputElement
    const style = getComputedStyle(input)
    const context = document.createElement('canvas').getContext('2d') as CanvasRenderingContext2D
    context.font = `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`
    const shown = new Date(`${input.value}T00:00:00`).toLocaleDateString(navigator.language, {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    })
    const room =
      input.getBoundingClientRect().width -
      Number.parseFloat(style.paddingLeft) -
      Number.parseFloat(style.paddingRight)
    expect(room, label).toBeGreaterThanOrEqual(context.measureText(shown).width + 4)
  }
  if (import.meta.env.VITE_SHOT)
    await page.screenshot({ path: `${import.meta.env.VITE_SHOT}/panel-desktop.png` })
})

/** The panel's controls the keyboard stops on, in its order, with where each stands. */
function stops(root: HTMLElement) {
  return [
    ...root.querySelectorAll<HTMLElement>(
      'input:not([type="hidden"]), select, textarea, button, [role="combobox"], [tabindex]',
    ),
  ]
    .filter((el) => el.tabIndex >= 0 && !el.matches(':disabled') && el.getClientRects().length)
    .filter((el) => !el.closest('.ik-filter-toolbar__reset'))
    .map((el) => ({ el, box: el.getBoundingClientRect() }))
}

it('lays the filters out in two columns on a desktop, the keyboard down the first, then the second', async () => {
  await page.viewport(1280, 900)
  await openThings('gpu')
  await openPanel()
  const box = panel()?.getBoundingClientRect() as DOMRect
  // Each control's field: its caption and what it holds.
  const left = (label: string) =>
    (
      (control(label) as HTMLElement).closest('.ik-filter-field') as HTMLElement
    ).getBoundingClientRect()
  // What narrows the Things down on the left, their numbers and dates on the right.
  const first = ['Class', 'Status', 'Places', 'Place', 'Tag', 'Incomplete', 'Photo']
  const second = [
    'Price from',
    'Bought from',
    'Warranty from',
    'Added from',
    'Changed from',
    'Maintenance',
  ]
  const a = first.map(left)
  const b = second.map(left)
  const middle = box.left + box.width / 2
  for (const [index, one] of a.entries())
    expect(one.right, first[index]).toBeLessThanOrEqual(middle)
  for (const [index, one] of b.entries())
    expect(one.left, second[index]).toBeGreaterThanOrEqual(middle)
  // Top-aligned, and about as tall as each other: no more than a field apart.
  expect(Math.abs((a[0] as DOMRect).top - (b[0] as DOMRect).top)).toBeLessThan(24)
  const bottom = (rects: DOMRect[]) => Math.max(...rects.map((one) => one.bottom))
  expect(Math.abs(bottom(a) - bottom(b))).toBeLessThanOrEqual(72)
  // A 900px window holds it whole, with no scroll either way.
  const el = panel() as HTMLElement
  expect(el.scrollHeight).toBeLessThanOrEqual(el.clientHeight)
  expect(el.scrollWidth).toBeLessThanOrEqual(el.clientWidth)

  // Tab goes down the left column, then down the right: once on the right, never back.
  const order = stops(el)
  const firstRight = order.findIndex(({ box: one }) => one.left >= middle)
  expect(firstRight).toBeGreaterThan(0)
  expect(order.slice(firstRight).every(({ box: one }) => one.left >= middle)).toBe(true)
  expect(order.slice(0, firstRight).every(({ box: one }) => one.right <= middle)).toBe(true)
  for (const list of [order.slice(0, firstRight), order.slice(firstRight)])
    for (let index = 1; index < list.length; index += 1)
      expect((list[index] as { box: DOMRect }).box.top).toBeGreaterThanOrEqual(
        (list[index - 1] as { box: DOMRect }).box.top - 1,
      )
  if (import.meta.env.VITE_SHOT)
    await page.screenshot({ path: `${import.meta.env.VITE_SHOT}/panel-columns.png` })
})

it('is one column in the phone’s sheet', async () => {
  await page.viewport(390, 844)
  await openThings('gpu')
  await openPanel()
  const sheet = document.querySelector<HTMLElement>('dialog[open] .ik-filter-toolbar__fields')
  expect(sheet).toBeTruthy()
  const edge = (label: string) =>
    (
      (sheet?.querySelector(`[aria-label="${label}"]`) as HTMLElement).closest(
        '.ik-filter-field',
      ) as HTMLElement
    ).getBoundingClientRect()
  const fields = ['Class', 'Tag', 'Photo', 'Price from', 'Changed from', 'Maintenance'].map(edge)
  for (const one of fields) {
    expect(Math.abs(one.left - (fields[0] as DOMRect).left)).toBeLessThan(1)
    expect(Math.abs(one.width - (fields[0] as DOMRect).width)).toBeLessThan(1)
  }
  for (let index = 1; index < fields.length; index += 1)
    expect((fields[index] as DOMRect).top).toBeGreaterThan((fields[index - 1] as DOMRect).bottom)
  expect(sheet?.scrollWidth).toBeLessThanOrEqual(sheet?.clientWidth ?? 0)
})

it('shows the new controls in the phone’s sheet too', async () => {
  await page.viewport(390, 844)
  await openThings('is:incomplete added>=2026-11-01')
  await openPanel()
  const sheet = document.querySelector<HTMLElement>('dialog[open] .ik-filter-toolbar__fields')
  expect(sheet).toBeTruthy()
  for (const label of ['Incomplete', 'Maintenance', 'Added from', 'Changed to'])
    expect(sheet?.querySelector(`[aria-label="${label}"]`), label).toBeTruthy()
  expect(sheet?.querySelector<HTMLInputElement>('[aria-label="Added from"]')?.value).toBe(
    '2026-11-01',
  )
  if (import.meta.env.VITE_SHOT)
    await page.screenshot({ path: `${import.meta.env.VITE_SHOT}/panel-phone.png` })
})
