// The Things page while its list loads: the "N things" count in the
// results' head holds a placeholder until the count comes, and neither the
// search above nor the head moves when the list arrives, nor again while a
// new search loads. Measured in Chromium with the kit's
// and the app's styles, the API answering late.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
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

/** Answers that wait for `release()`. */
let pending: (() => void)[] = []
const release = async () => {
  for (const answer of pending.splice(0)) answer()
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  pending = []
  api.listThings.mockImplementation(
    () =>
      new Promise((resolve) =>
        pending.push(() =>
          resolve({
            items: [thing('batteries'), thing('box')],
            next_cursor: null,
            has_more: false,
            total: 2,
          }),
        ),
      ),
  )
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
  // Measured in the app's own type: no font swap moves anything mid-test.
  await Promise.all([document.fonts.load('13px Inter'), document.fonts.load('600 13px Inter')])
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

const search = () => document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')!
const top = () => search().getBoundingClientRect().top
const description = () => document.querySelector('.t-results__count')
const head = () => document.querySelector('.t-results__head')!.getBoundingClientRect()
const switcher = () =>
  document.querySelector('.t-results__head [aria-haspopup="menu"]')!.getBoundingClientRect()

it('keeps the search where it is when the list arrives', async () => {
  await openThings()
  expect(api.listThings).toHaveBeenCalled()
  const loading = top()
  const [headBefore, switcherBefore] = [head(), switcher()]
  // The count's place is there, holding no number yet.
  expect(description()?.textContent?.trim()).toBe('')

  await release()
  expect(description()?.textContent).toContain('2 things')
  expect(top()).toBe(loading)
  expect(head().height).toBe(headBefore.height)
  expect(switcher().toJSON()).toEqual(switcherBefore.toJSON())
})

it('keeps the search where it is while a new search loads', async () => {
  await openThings()
  await release()
  const shown = top()

  search().value = 'box'
  search().dispatchEvent(new Event('input'))
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  expect(api.listThings).toHaveBeenCalledTimes(2)
  expect(top()).toBe(shown)

  await release()
  expect(description()?.textContent).toContain('2 things match')
  expect(top()).toBe(shown)
})
