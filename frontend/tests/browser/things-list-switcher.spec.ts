// The Things page's list switcher: its menu has the same left edge whichever
// rows it holds. With All things shown it ends in "Save as list…"; with a
// list shown, in Rename…, Share link… and Delete. Every row's label starts at
// the same distance from its row in both, at a desktop's width and a phone's.
// Measured in Chromium with the kit's and the app's styles.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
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

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({
    items: [
      {
        id: 'v1',
        kind: 'dynamic',
        item_count: null,
        name: 'Server',
        q: 'class:server',
        status: null,
        place_id: null,
        tag: null,
        view: 'rows',
        columns: [],
        sort: 'name',
        sort_field: null,
        direction: 'asc',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:00:00Z',
      },
    ],
  })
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

/** Opens the Things page at `address`, then its list switcher's menu: each row's label and how far in it starts. */
async function menuAt(address: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(address)
  await router.isReady()
  await Promise.all([document.fonts.load('13px Inter'), document.fonts.load('600 13px Inter')])
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
  document.querySelector<HTMLElement>('.t-results__head [aria-haspopup="menu"]')!.click()
  await settle()
  const rows = [...document.querySelectorAll<HTMLElement>('.ik-action-menu__item')]
  expect(rows.length).toBeGreaterThan(0)
  const offsets = rows.map((row) => {
    const label = row.querySelector<HTMLElement>('.ik-action-menu__label')!
    const inset = label.getBoundingClientRect().left - row.getBoundingClientRect().left
    return [label.textContent!.trim(), Math.round(inset)] as const
  })
  wrapper.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  return Object.fromEntries(offsets)
}

for (const [width, height] of [
  [1280, 800],
  [390, 844],
]) {
  it(`at ${width}px the switcher's labels start at one edge, with Save as list… or with a list's actions`, async () => {
    await page.viewport(width, height)
    const all = await menuAt('/things')
    expect(Object.keys(all)).toEqual(['All things', 'Server', 'Save as list…'])
    const list = await menuAt('/things?list=v1')
    expect(Object.keys(list)).toEqual([
      'All things',
      'Server',
      'Rename…',
      'Share link…',
      'Create maintenance rule…',
      'Delete',
    ])
    const edges = new Set([...Object.values(all), ...Object.values(list)])
    expect(edges.size, JSON.stringify({ all, list })).toBe(1)
  })
}
