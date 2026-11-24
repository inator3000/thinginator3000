// The Things page between Tree, Cards and Table: the header, the toolbar and
// the results' head (the list switcher, the count, and Columns with the
// table) stay exactly where they are, at a desktop's width and a phone's;
// the head is one line under the toolbar, a long list name cut short;
// the table scrolls sideways inside its card, never the page, with the name
// held at the left. Measured in Chromium with the kit's and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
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
  classes: [{ id: 'c1', name: 'Server' }],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  fields: {
    'server.ram': index % 2 ? null : '64',
    'server.motherboard': 'ASUS Pro WS W790E-SAGE SE',
  },
})

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: [1, 2, 3, 4].map(thing),
    next_cursor: null,
    has_more: false,
    total: 4,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({
    items: [
      {
        id: 'c1',
        name: 'Server',
        fields: [
          { id: 'f1', name: 'RAM', type: 'number', unit: 'GB', required: false },
          { id: 'f2', name: 'Motherboard', type: 'text', unit: null, required: false },
        ],
      },
    ],
  })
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

const NINE = 'name,class,place,status,quantity,server.ram,server.motherboard,maker,model'
// Every column (the default search keeps Status out): wider than a desktop's card.
const ALL = `${NINE},serial,price,bought,warranty,added`

async function openThings(cols = NINE, list = '') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things?cols=${cols}${list ? `&list=${list}` : ''}`)
  await router.isReady()
  // Measured in the app's own type: no font swap moves anything mid-test.
  await Promise.all([document.fonts.load('13px Inter'), document.fonts.load('600 13px Inter')])
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

/** Where every control above the list stands: the page's title, the toolbar's parts, the results' head. */
function above() {
  const boxes: Record<string, string> = {}
  const selectors = {
    title: '.ik-page-header',
    head: '.t-results__head',
    lists: '.t-results__head [aria-haspopup="menu"]',
    // The field's frame: a view picked writes its layout: term into the box,
    // whose clear button then takes room inside the frame, not beside it.
    search: '.t-query__input',
    sort: 'button[aria-label^="Sort by"]',
    toggle: '[aria-label="Tree, cards or table"]',
    toolbar: '.ik-filter-toolbar',
  }
  for (const [name, selector] of Object.entries(selectors)) {
    const box = document.querySelector(selector)?.getBoundingClientRect()
    expect(box, name).toBeTruthy()
    boxes[name] = box ? `${box.x},${box.y},${box.width},${box.height}` : ''
  }
  return boxes
}

async function show(label: 'Tree' | 'Cards' | 'Table') {
  const segment = [
    ...document.querySelectorAll<HTMLElement>(
      '[aria-label="Tree, cards or table"] [role="radio"], [aria-label="Tree, cards or table"] button',
    ),
  ].find((one) => one.textContent?.trim() === label || one.getAttribute('aria-label') === label)
  expect(segment, label).toBeTruthy()
  segment?.click()
  await settle()
}

for (const [width, height] of [
  [1280, 800],
  [390, 844],
]) {
  it(`at ${width}px nothing above the list moves between Tree and Table`, async () => {
    await page.viewport(width, height)
    await openThings()
    const rows = above()
    expect(document.querySelector('.ik-data-table')).toBeNull()
    await show('Table')
    expect(document.querySelector('.ik-data-table')).not.toBeNull()
    expect(above()).toEqual(rows)
    await show('Cards')
    expect(document.querySelector('.t-tiles')).not.toBeNull()
    expect(above()).toEqual(rows)
    await show('Tree')
    expect(above()).toEqual(rows)
  })

  it(`at ${width}px the results' head is one line under the toolbar, a long list name cut short`, async () => {
    await page.viewport(width, height)
    const name = 'Servers in the garage rack that still need their RAM counted and labelled'
    api.lists.mockResolvedValue({
      items: [
        {
          id: 'v1',
          kind: 'dynamic',
          item_count: null,
          name,
          q: 'class:server',
          status: null,
          place_id: null,
          tag: null,
          view: 'table',
          columns: NINE.split(','),
          sort: 'name',
          sort_field: null,
          direction: 'asc',
          created_at: '2026-01-01T00:00:00Z',
          updated_at: '2026-01-01T00:00:00Z',
        },
      ],
    })
    await openThings(NINE, 'v1')
    expect(document.querySelector('.ik-data-table')).not.toBeNull()
    const head = document.querySelector<HTMLElement>('.t-results__head')!
    const toolbar = document.querySelector('.ik-filter-toolbar')!.getBoundingClientRect()
    const lists = head.querySelector<HTMLElement>('[aria-haspopup="menu"]')!
    const label = lists.querySelector<HTMLElement>('.ik-button__label')!
    expect(label.textContent?.trim()).toBe(name)
    expect(head.getBoundingClientRect().top).toBeGreaterThanOrEqual(toolbar.bottom)
    // One line: every part of the head on the same row, the name cut short.
    const parts = [
      lists,
      head.querySelector('.t-results__count')!,
      head.querySelector('.ik-column-picker')!,
    ]
    const rows = parts.map((one) => {
      const box = one.getBoundingClientRect()
      return Math.round(box.top + box.height / 2)
    })
    expect(new Set(rows).size).toBe(1)
    expect(head.getBoundingClientRect().height).toBeLessThan(
      lists.getBoundingClientRect().height * 2,
    )
    expect(label.scrollWidth).toBeGreaterThan(label.clientWidth)
    expect(head.querySelector('.t-results__count')?.textContent).toContain('4 things')
    expect(head.scrollWidth).toBeLessThanOrEqual(head.clientWidth)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
  })

  it(`at ${width}px the table scrolls inside its card with the name held, and the page does not`, async () => {
    await page.viewport(width, height)
    await openThings(ALL)
    await show('Table')
    const scroller = document.querySelector<HTMLElement>('.ik-data-table')!
    expect(scroller.scrollWidth).toBeGreaterThan(scroller.clientWidth)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
    const name = () => scroller.querySelector('tbody td')!.getBoundingClientRect().left
    const second = () => scroller.querySelectorAll('tbody td')[1]!.getBoundingClientRect().left
    const [nameBefore, secondBefore] = [name(), second()]
    scroller.scrollLeft = 160
    await new Promise((resolve) => requestAnimationFrame(resolve))
    expect(name()).toBe(nameBefore)
    expect(second()).toBeLessThan(secondBefore - 100)
  })
}
