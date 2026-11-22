// Export CSV on the Things page, in Chromium through the app's own API
// client: one request for every Thing the list finds, as its search was sent
// and with the table's columns as they show, and
// the file the browser saves under the name the server gives, its bytes as
// sent (the byte order mark Excel reads Cyrillic by kept).
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

// The network, stood in front of before the app's client takes `fetch`: the
// CSV route answers as the server does, anything else goes on.
const net = vi.hoisted(() => {
  const real = globalThis.fetch.bind(globalThis)
  const state = {
    real,
    answer: null as ((request: Request) => Response | null) | null,
  }
  globalThis.fetch = async (input, init) => {
    const answered = state.answer?.(new Request(input, init))
    return answered ?? real(input, init)
  }
  return state
})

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

import { workspaceStore } from '../../src/api/client'
import ThingsView from '../../src/views/things/ThingsView.vue'

const thing = (index: number) => ({
  id: `019f0000-0000-7000-8000-${String(index).padStart(12, '0')}`,
  parent_id: null,
  name: `Сервер ${index}`,
  asset_id: index,
  asset_label: `000-00${index}`,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Supermicro',
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [{ id: 'p', name: 'Garage', is_place: true }],
  children_count: 0,
  inside_count: 0,
  slot_field_id: null,
  classes: [{ id: 'c1', name: 'Server' }],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  fields: { 'server.ram': '64' },
})

const CSV = new Uint8Array([0xef, 0xbb, 0xbf, ...new TextEncoder().encode('Name\r\nСервер 1\r\n')])
let asked: Request[] = []
let saved: { name: string; href: string }[] = []
let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  asked = []
  saved = []
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: [1, 2].map(thing),
    next_cursor: 'more',
    has_more: true,
    total: 230,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({
    items: [
      {
        id: 'c1',
        name: 'Server',
        fields: [{ id: 'f1', name: 'RAM', type: 'number', unit: 'GB', required: false }],
      },
    ],
  })
  api.lists.mockResolvedValue({ items: [] })
  net.answer = (request) => {
    if (!new URL(request.url).pathname.endsWith('/things.csv')) return null
    asked.push(request)
    return new Response(CSV, {
      headers: {
        'content-type': 'text/csv; charset=utf-8',
        'content-disposition': `attachment; filename="things 2026-11-22.csv"; filename*=UTF-8''%D1%80%D0%B5%D1%87%D1%96%202026-11-22.csv`,
      },
    })
  }
  // What the browser saves: the link the download is started by.
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
    this: HTMLAnchorElement,
  ) {
    if (this.download) saved.push({ name: this.download, href: this.href })
  })
})

afterEach(() => {
  net.answer = null
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}

async function openTable(path: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

// A row of the list switcher's menu, the menu opened.
async function menuRow(label: string) {
  const trigger = document.querySelector<HTMLElement>('.t-results__head [aria-haspopup="menu"]')
  expect(trigger).toBeTruthy()
  if (trigger!.getAttribute('aria-expanded') !== 'true') {
    trigger!.click()
    await settle()
  }
  expect(trigger!.getAttribute('aria-expanded')).toBe('true')
  return [...document.querySelectorAll<HTMLElement>('.ik-action-menu__item')].find(
    (one) => one.querySelector('.ik-action-menu__label')?.textContent?.trim() === label,
  )
}

for (const [width, height] of [
  [1280, 800],
  [390, 844],
]) {
  it(`at ${width}px Export CSV saves every Thing found with the table's columns, as the server sent it`, async () => {
    await page.viewport(width, height)
    await openTable('/things?q=server&cols=name,server.ram,maker&view=table')

    // In the list switcher's menu, after its own actions: the head gains no control.
    const row = await menuRow('Export CSV')
    expect(row).toBeTruthy()
    row!.click()
    await settle()

    // One request for all 230, not the two pages loaded.
    expect(asked).toHaveLength(1)
    const url = new URL(asked[0]!.url)
    expect(asked[0]!.method).toBe('GET')
    // The search the list was loaded by, word for word.
    const listed = api.listThings.mock.calls.at(-1)?.[0] as { q?: string }
    expect(listed.q).toContain('server')
    expect(url.searchParams.get('q')).toBe(listed.q)
    expect(url.searchParams.getAll('columns')).toEqual(['name', 'server.ram', 'maker'])
    expect(url.searchParams.has('cursor')).toBe(false)
    expect(asked[0]!.headers.get('x-workspace-id')).toBe('w1')

    expect(saved).toHaveLength(1)
    expect(saved[0]!.name).toBe('речі 2026-11-22.csv')
    const bytes = new Uint8Array(await (await net.real(saved[0]!.href)).arrayBuffer())
    expect([...bytes]).toEqual([...CSV])
  })
}

it('nothing found, or a viewer: no Export CSV', async () => {
  api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
  await openTable('/things?q=nothing&view=table')
  expect(await menuRow('Save as list…')).toBeTruthy()
  expect(await menuRow('Export CSV')).toBeUndefined()
})

it('a viewer has no Export CSV: the export is the owners’ and editors’', async () => {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role: 'viewer' }],
    default_workspace_id: 'w1',
  })
  await openTable('/things?view=table')

  expect(await menuRow('Export CSV')).toBeUndefined()
})
