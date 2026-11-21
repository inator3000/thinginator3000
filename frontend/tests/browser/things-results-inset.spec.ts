// The Things page's results under their head: the Tree and Cards start as far
// below the head as they end above the card's foot (Cards as far in from its
// sides too), with one Thing and with many, at a desktop's width and a
// phone's. Measured in Chromium with the kit's and the app's styles.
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
  name: `Thing ${index}`,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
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

/** The gaps around the results in `view`: head to the first item, the last item to the card's foot, the card's side to the first item. */
async function gaps(view: 'tree' | 'cards', count: number) {
  api.listThings.mockResolvedValue({
    items: Array.from({ length: count }, (_, index) => thing(index + 1)),
    next_cursor: null,
    has_more: false,
    total: count,
  })
  // Garage holds them all, so the tree shows no row for more.
  api.placeTree.mockResolvedValue({
    items: [
      {
        id: 'p',
        parent_id: null,
        name: 'Garage',
        children_count: count,
        inside_count: count,
        descendants_count: count,
        contents_value: { parts: [], inside: [], total: [], own: [], with_self: [], unpriced: 0 },
        cover: null,
      },
    ],
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things?view=${view}`)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
  const card = document.querySelector<HTMLElement>('.t-results')!
  const head = card.querySelector('.t-results__head')!.getBoundingClientRect()
  const items = [
    ...card.querySelectorAll<HTMLElement>(view === 'tree' ? '[role="treeitem"]' : '.t-tiles > *'),
  ]
  // The tree: Garage, the Things in it.
  expect(items.length).toBe(view === 'tree' ? count + 1 : count)
  const first = items[0]!.getBoundingClientRect()
  const last = items.at(-1)!.getBoundingClientRect()
  const box = card.getBoundingClientRect()
  const border = Number.parseFloat(getComputedStyle(card).borderBottomWidth)
  const side = Number.parseFloat(getComputedStyle(card).borderLeftWidth)
  wrapper.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  return {
    top: Math.round(first.top - head.bottom),
    bottom: Math.round(box.bottom - border - last.bottom),
    side: Math.round(first.left - box.left - side),
  }
}

for (const [width, height] of [
  [1280, 800],
  [390, 844],
]) {
  for (const count of [1, 6]) {
    it(`at ${width}px with ${count} Thing(s), the Tree starts as far under the head as it ends above the foot`, async () => {
      await page.viewport(width, height)
      const rows = await gaps('tree', count)
      expect(rows.top, JSON.stringify(rows)).toBeGreaterThan(0)
      expect(rows.top, JSON.stringify(rows)).toBe(rows.bottom)
    })

    it(`at ${width}px with ${count} Thing(s), Cards' tiles are inset evenly under the head`, async () => {
      await page.viewport(width, height)
      const cards = await gaps('cards', count)
      expect(cards.top, JSON.stringify(cards)).toBeGreaterThan(0)
      expect(cards.top, JSON.stringify(cards)).toBe(cards.side)
      expect(cards.bottom, JSON.stringify(cards)).toBe(cards.side)
    })
  }
}
