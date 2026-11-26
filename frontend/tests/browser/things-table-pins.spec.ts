// The Things table, wide and long (Misaka 2026-11-26, variant A with pins
// from Columns): pinned columns stay at the left after Name as the table
// scrolls sideways, on a 390px phone Name alone stays when they do not fit;
// the header stays at the top of the table as its rows scroll up under it;
// the page itself never scrolls sideways. Measured in Chromium with the
// kit's and the app's styles (the projects in vitest.browser.config.ts).
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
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
  name: `Bench power supply number ${index}`,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Rigol Technologies',
  model: `DP832A rev ${index}`,
  serial_number: `SN-${10_000 + index}`,
  purchased_at: '2026-01-02',
  price: '399.00',
  currency: 'EUR',
  warranty_until: '2028-01-02',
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
const COLUMNS =
  'name,place,status,quantity,maker,model,serial,bought,price,sum(price),warranty,added'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  const items = Array.from({ length: 40 }, (_, index) => thing(index))
  api.listThings.mockResolvedValue({ items, next_cursor: null, has_more: false, total: 40 })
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
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function openTable(width: number) {
  await page.viewport(width, 800)
  localStorage.setItem('thinginator.view', 'table')
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things?cols=${COLUMNS}&pin=status,model`)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
  const region = document.querySelector<HTMLElement>('.ik-data-table')
  expect(region).not.toBeNull()
  return region!
}

const firstRow = () => [...document.querySelectorAll<HTMLElement>('tbody tr:first-child td')]
const headers = () =>
  [...document.querySelectorAll<HTMLElement>('thead th')].map((th) => th.textContent?.trim())
const lefts = () => firstRow().map((cell) => cell.getBoundingClientRect().left)

async function scrollBy(region: HTMLElement, left: number, top = 0) {
  region.scrollLeft = left
  region.scrollTop = top
  region.dispatchEvent(new Event('scroll'))
  await new Promise((resolve) => setTimeout(resolve, 250))
  return region.scrollLeft
}

it('on a desktop the pinned columns stay at the left after Name as the table scrolls sideways', async () => {
  const region = await openTable(1024)
  expect(headers().slice(0, 4)).toEqual(['Name', 'Status', 'Model', 'Place'])
  const before = lefts()
  const moved = await scrollBy(region, 400)
  expect(moved).toBeGreaterThan(100)
  const after = lefts()
  expect(after.slice(0, 3).map(Math.round)).toEqual(before.slice(0, 3).map(Math.round))
  expect(Math.abs(after[3]! - (before[3]! - moved))).toBeLessThan(1.5)
  expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
})

it('on a 390px phone Name alone stays when the pinned columns do not fit', async () => {
  const region = await openTable(390)
  const before = lefts()
  const moved = await scrollBy(region, 300)
  expect(moved).toBeGreaterThan(100)
  const after = lefts()
  expect(Math.round(after[0]!)).toBe(Math.round(before[0]!))
  expect(Math.abs(after[1]! - (before[1]! - moved))).toBeLessThan(1.5)
  expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
})

it('the header stays at the top of the table as its rows scroll up under it', async () => {
  const region = await openTable(1280)
  expect(region.getBoundingClientRect().height).toBeLessThanOrEqual(window.innerHeight)
  const head = document.querySelector<HTMLElement>('thead th:nth-child(4)')!
  const top = head.getBoundingClientRect().top
  await scrollBy(region, 0, 600)
  expect(region.scrollTop).toBeGreaterThan(400)
  expect(Math.round(head.getBoundingClientRect().top)).toBe(Math.round(top))
})
