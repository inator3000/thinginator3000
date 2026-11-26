// The Things page's inline triggers in its head and bars are ghost buttons
// (Misaka): the saved-search switcher ("Custom search ▾") over the list and
// the selection bar's "Select all 312" have no frame and no fill at rest,
// reading as the line's own text, and fill under the pointer. Actions in a
// row or a card keep quiet's frame. Measured in Chromium with the kit's and
// the app's styles, where Tailwind's preflight also styles every button's
// border.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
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
  classes: vi.fn(),
  lists: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ThingsView from '../../src/views/things/ThingsView.vue'

const thing = (index: number) => ({
  id: `019f0000-0000-7000-8000-${String(index).padStart(12, '0')}`,
  parent_id: null,
  name: `Server with a long name ${index}`,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Supermicro',
  model: 'SYS-5019',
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
  cover: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  fields: {},
})

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: Array.from({ length: 30 }, (_, n) => thing(n + 1)),
    next_cursor: 'next',
    has_more: true,
    total: 312,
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
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function openThings() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push('/things')
  await router.isReady()
  // The app's frame pads a phone's page by 16px (AppScaffold): the column is that much narrower.
  const host = document.createElement('div')
  host.style.padding = window.innerWidth < 768 ? '16px' : '0'
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

const button = (text: string, root: ParentNode = document) =>
  [...root.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )

type Rgba = [number, number, number, number]

function parse(value: string): Rgba {
  const rgb = value.match(/^rgba?\(([^)]+)\)$/)
  if (rgb) {
    const [r, g, b, a = 1] = rgb[1]
      .split(/[\s,/]+/)
      .filter(Boolean)
      .map(Number)
    return [r / 255, g / 255, b / 255, a]
  }
  const srgb = value.match(/^color\(srgb ([^)]+)\)$/)
  if (srgb) {
    const [r, g, b, a = 1] = srgb[1]
      .split(/[\s/]+/)
      .filter(Boolean)
      .map(Number)
    return [r, g, b, a]
  }
  throw new Error(`a colour this test cannot read: ${value}`)
}

const over = (top: Rgba, under: Rgba): Rgba =>
  [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1) as Rgba
const luminance = (c: Rgba) =>
  c
    .slice(0, 3)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0)
const ratio = (a: Rgba, b: Rgba) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return Math.round(((hi + 0.05) / (lo + 0.05)) * 100) / 100
}

/** What is seen behind an element: its ancestors' fills down to an opaque one (the page's dark ground under none). */
function backdrop(element: HTMLElement): Rgba {
  const layers: Rgba[] = []
  for (let e: HTMLElement | null = element; e; e = e.parentElement) {
    const colour = parse(getComputedStyle(e).backgroundColor)
    if (colour[3] > 0) layers.push(colour)
    if (colour[3] >= 1) break
  }
  return layers
    .reverse()
    .reduce((under, layer) => over(layer, under), [0.06, 0.06, 0.07, 1] as Rgba)
}

/** A button's frame and fill against what is around it, and the look it carries. */
function look(button: HTMLElement) {
  const style = getComputedStyle(button)
  const ground = backdrop(button.parentElement as HTMLElement)
  const fill = over(parse(style.backgroundColor), ground)
  return {
    frame: ratio(over(parse(style.borderTopColor), fill), ground),
    fill: ratio(fill, ground),
    variant: [...button.classList].filter((name) =>
      /^ik-button--(primary|soft|quiet|ghost)$/.test(name),
    ),
  }
}

const transitions = () => new Promise((resolve) => setTimeout(resolve, 250))

it('the saved-search switcher over the list is a ghost: no frame or fill at rest, a fill under the pointer', async () => {
  await page.viewport(1280, 800)
  await openThings()
  const trigger = document.querySelector<HTMLElement>('.t-results__head [aria-haspopup="menu"]')!
  expect(trigger.textContent?.trim()).toBe('All things')
  const rest = look(trigger)
  expect(rest.variant).toEqual(['ik-button--ghost'])
  expect(rest.frame, 'a frame at rest').toBe(1)
  expect(rest.fill, 'a fill at rest').toBe(1)
  await userEvent.hover(trigger)
  await transitions()
  const hovered = look(trigger)
  expect(hovered.fill).toBeGreaterThan(rest.fill)
  expect(hovered.frame, 'a frame of its own under the pointer').toBeLessThanOrEqual(hovered.fill)
})

it("the selection bar's Select all is a ghost: no frame or fill at rest", async () => {
  await page.viewport(1280, 800)
  await openThings()
  button('Select')?.click()
  await settle()
  const bar = document.querySelector<HTMLElement>('.ik-selection-bar')!
  const selectAll = button('Select all 312', bar)!
  expect(selectAll).toBeDefined()
  const rest = look(selectAll)
  expect(rest.variant).toEqual(['ik-button--ghost'])
  expect(rest.frame, 'a frame at rest').toBe(1)
  expect(rest.fill, 'a fill at rest').toBe(1)
})
