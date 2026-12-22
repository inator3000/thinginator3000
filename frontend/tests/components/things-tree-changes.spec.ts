// The Things page's tree after the Things changed from it (a delete, a move, an
// undone edit, an import): the boxes open show what the server has now, over a
// small server that answers for what it holds.
import { ConfirmHost, Toaster, clearToasts } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned',
    default_classes: [],
  })),
  listThings: vi.fn(),
  listChildren: vi.fn(),
  placeTree: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
  lists: vi.fn(async () => ({ items: [] })),
  bulkThings: vi.fn(),
  undoBulkEdit: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})
import { workspaceStore } from '../../src/api/client'
import ThingsView from '../../src/views/things/ThingsView.vue'
const id = (n: string) => `019f0000-0000-7000-8000-${n.padStart(12, '0')}`
let where: Record<string, string | null> // name -> the name of what it is in
const thing = (name: string) => {
  const inside = Object.values(where).filter((p) => p === name).length
  const parent = where[name] ?? null
  return {
    id: id(name),
    parent_id: parent && id(parent),
    name,
    asset_id: null,
    asset_label: null,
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
    path: parent ? [{ id: id(parent), name: parent, status: 'owned' }] : [],
    children_count: inside,
    inside_count: inside,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    fields: {},
  }
}
const of = (names: string[]) => ({
  items: names.map(thing),
  next_cursor: null,
  has_more: false,
  total: names.length,
})
const inIt = (parent: string) =>
  Object.keys(where).filter((n) => where[n] && id(where[n]!) === parent)
let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  localStorage.clear()
  clearToasts()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  } as never)
  where = { attic: null, fan: 'attic', lamp: 'attic', shelf: null, book: 'shelf' }
  api.listThings.mockImplementation(async (q: { parent_id?: string }) =>
    q.parent_id ? of(inIt(q.parent_id)) : of(Object.keys(where)),
  )
  api.listChildren.mockImplementation(async (q: { parent_id: string[] }) => ({
    parents: q.parent_id.map((p) => ({ parent_id: p, ...of(inIt(p)) })),
  }))
})
afterEach(() => {
  wrapper?.unmount()
  workspaceStore.clear()
  document.body.innerHTML = ''
})
const settle = async () => {
  await flushPromises()
  await new Promise((r) => setTimeout(r, 300))
  await flushPromises()
}
const rows = () =>
  [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')].map(
    (one) =>
      `${'  '.repeat(Number(one.getAttribute('aria-level')) - 1)}${one.querySelector('.t-tree__label')?.textContent?.trim() ?? one.textContent?.trim()}`,
  )
const click = (el?: HTMLElement | null) => {
  expect(el).toBeTruthy()
  el!.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
}
const button = (text: string, root: ParentNode = document) =>
  [...root.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )
async function open() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { render: () => null } },
    ],
  })
  await router.push('/things')
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost), h(Toaster)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await settle()
}
const done = (name: string) => ({
  done: 1,
  unchanged: 0,
  failed: 0,
  results: [{ id: id(name), outcome: 'done', code: null, message: null }],
})
async function pickLamp() {
  click(button('Select'))
  await flushPromises()
  click(
    [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')].find(
      (one) => one.querySelector('.t-tree__label')?.textContent?.trim() === 'lamp',
    ),
  )
  await flushPromises()
}
it('a Thing deleted in the tree is gone from it', async () => {
  await open()
  expect(rows()).toEqual(['attic', '  fan', '  lamp', 'shelf', '  book'])
  await pickLamp()
  api.bulkThings.mockImplementation(async () => {
    delete where.lamp
    return done('lamp')
  })
  click(button('Delete', document.querySelector('.ik-selection-bar')!))
  await flushPromises()
  click(button('Delete', document.querySelector('dialog[open]')!))
  await settle()
  expect(api.bulkThings).toHaveBeenCalledTimes(1)
  expect(rows()).toEqual(['attic', '  fan', 'shelf', '  book'])
})
it('a Thing moved in the tree stands in its new place', async () => {
  await open()
  await pickLamp()
  // The Move dialog's own steps are not the point: the page hears of a move from its bar.
  where.lamp = 'shelf'
  wrapper!.findComponent({ name: 'ThingsSelectionBar' }).vm.$emit('finish', [])
  await settle()
  expect(rows()).toEqual(['attic', '  fan', 'shelf', '  book', '  lamp'])
})

it('an undone edit puts what it moved back where it was', async () => {
  await open()
  await pickLamp()
  where.lamp = 'shelf'
  const bar = wrapper!.findComponent({ name: 'ThingsSelectionBar' })
  bar.vm.$emit('finish', [])
  bar.vm.$emit('edited', { edit_id: 'e1', changing: 1 })
  await settle()
  expect(rows()).toEqual(['attic', '  fan', 'shelf', '  book', '  lamp'])
  api.undoBulkEdit.mockImplementation(async () => {
    where.lamp = 'attic'
    return { restored: 1, gone: 0 }
  })
  click(button('Undo'))
  await settle()
  expect(rows()).toEqual(['attic', '  fan', '  lamp', 'shelf', '  book'])
})
it('what an import put into an open box shows in it', async () => {
  await open()
  where.kettle = 'attic'
  wrapper!.findComponent({ name: 'ThingFormModal' }).vm.$emit('imported')
  await settle()
  expect(rows()).toEqual(['attic', '  fan', '  kettle', '  lamp', 'shelf', '  book'])
})
it('a box closed by hand stays closed, and opens on what it holds now', async () => {
  await open()
  const box = (name: string) =>
    [...document.querySelectorAll<HTMLElement>('[role="treeitem"]')].find(
      (one) => one.querySelector('.t-tree__label')?.textContent?.trim() === name,
    )
  await pickLamp()
  click(box('shelf')!.querySelector<HTMLElement>('.t-tree__chevron'))
  await flushPromises()
  where.lamp = 'shelf'
  wrapper!.findComponent({ name: 'ThingsSelectionBar' }).vm.$emit('finish', [])
  await settle()
  expect(rows()).toEqual(['attic', '  fan', 'shelf'])
  click(box('shelf')!.querySelector<HTMLElement>('.t-tree__chevron'))
  await settle()
  expect(rows()).toEqual(['attic', '  fan', 'shelf', '  book', '  lamp'])
})
it('a list of more than a request holds comes again as long as it was', async () => {
  where = Object.fromEntries(Array.from({ length: 450 }, (_, n) => [`thing${n}`, null]))
  const limits: number[] = []
  let arriving = true
  api.listThings.mockImplementation(async (q: { limit: number; cursor?: string }) => {
    limits.push(q.limit)
    const names = Object.keys(where)
    const from = Number(q.cursor ?? 0)
    const to = from + (arriving ? 450 : q.limit)
    return {
      ...of(names.slice(from, to)),
      total: names.length,
      has_more: to < names.length,
      next_cursor: to < names.length ? String(to) : null,
    }
  })
  await open()
  expect(rows()).toHaveLength(450)
  click(button('Select'))
  await flushPromises()
  limits.length = 0
  arriving = false
  delete where.thing7
  wrapper!.findComponent({ name: 'ThingsSelectionBar' }).vm.$emit('finish', [])
  await settle()
  expect(limits).toEqual([200, 200, 200])
  expect(rows()).toHaveLength(449)
})
