// The keys over the Things page's lists, as the kit moves them in every
// list (`useListKeys`): one item in the Tab order; on the cards the arrows go
// by the grid's columns as the width lays them out, Home and End to the ends,
// Enter opens the Thing, Space picks it while selecting; in the table ↑/↓
// go from row to row. Measured in Chromium with the kit's and the app's styles.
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

async function openThings(view: string) {
  localStorage.setItem('thinginator.view', view)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { render: () => null } },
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
  return router
}

const button = (text: string, root: ParentNode = document) =>
  [...root.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )

const focusedTile = () => document.activeElement?.closest<HTMLElement>('.t-tile') ?? null
const tiles = () => [...document.querySelectorAll<HTMLElement>('.t-tiles .t-tile')]
const key = (name: string) => userEvent.keyboard(`{${name}}`)

it('cards: one tile in the Tab order, the arrows by the columns, Home and End, Enter opens', async () => {
  await page.viewport(1280, 800)
  const router = await openThings('cards')
  expect(tiles().length).toBe(30)
  expect(tiles().filter((one) => one.tabIndex === 0)).toHaveLength(1)
  tiles()[0].focus()
  await key('ArrowRight')
  expect(focusedTile()).toBe(tiles()[1])
  const columns = tiles().filter(
    (one) => one.getBoundingClientRect().top === tiles()[0].getBoundingClientRect().top,
  ).length
  expect(columns).toBeGreaterThan(1)
  await key('ArrowDown')
  expect(focusedTile()).toBe(tiles()[1 + columns])
  expect(tiles().filter((one) => one.tabIndex === 0)).toEqual([tiles()[1 + columns]])
  await key('End')
  expect(focusedTile()).toBe(tiles()[29])
  await key('Home')
  expect(focusedTile()).toBe(tiles()[0])
  await key('ArrowRight')
  await key('Enter')
  await settle()
  expect(router.currentRoute.value.path).toBe('/things/019f0000-0000-7000-8000-000000000002')
})

it('cards while selecting: Space picks the tile the keys stand on', async () => {
  await page.viewport(1280, 800)
  await openThings('cards')
  const select = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === 'Select' || one.getAttribute('aria-label') === 'Select',
  )
  expect(select).toBeDefined()
  select?.click()
  await settle()
  expect(tiles()[1].tagName).toBe('BUTTON')
  tiles()[0].focus()
  await key('ArrowRight')
  expect(focusedTile()).toBe(tiles()[1])
  await key(' ')
  await settle()
  expect(tiles()[1].getAttribute('aria-pressed')).toBe('true')
  expect(tiles()[0].getAttribute('aria-pressed')).toBe('false')
  expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('1 selected')
})

it('table: one name in the Tab order, ↑/↓ from row to row', async () => {
  await page.viewport(1280, 800)
  await openThings('table')
  const names = () => [...document.querySelectorAll<HTMLElement>('.t-table__name')]
  expect(names().length).toBe(30)
  expect(names().filter((one) => one.tabIndex === 0)).toHaveLength(1)
  names()[0].focus()
  await key('ArrowDown')
  await key('ArrowDown')
  expect(document.activeElement).toBe(names()[2])
  await key('ArrowUp')
  expect(document.activeElement).toBe(names()[1])
  await key('End')
  expect(document.activeElement).toBe(names()[29])
})
