// The Things Filters panel in a browser: its From/To pairs side by side
// within the panel, and a date field's calendar, a popup of its own, picked
// from without the panel closing under it.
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
