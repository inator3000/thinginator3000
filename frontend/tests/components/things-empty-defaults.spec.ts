// A search over the default that finds nothing says what the default hides
// of it: a link for each of the default's filters that hides a match, with
// how many, and one for all of them, each putting `key:any` into the box (so
// the box shows what changed). Nothing hidden, or no default: the plain
// "Nothing matches".
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  lists: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(),
  listThings: vi.fn(),
  placeTree: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingsView from '../../src/views/things/ThingsView.vue'

interface Stored {
  name: string
  status: 'owned' | 'wanted' | 'gone'
  holds: boolean
}

const thing = ({ name, status, holds }: Stored) => ({
  id: `019f0000-0000-7000-8000-${name.padStart(12, '0').slice(-12)}`,
  parent_id: null,
  name,
  asset_id: null,
  asset_label: null,
  status,
  quantity: 1,
  manufacturer: null,
  model: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [],
  children_count: holds ? 1 : 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
})

const stored: Stored[] = [
  { name: 'eva-01', status: 'owned', holds: false },
  { name: 'lance', status: 'wanted', holds: false },
  { name: 'lance-2', status: 'wanted', holds: false },
  { name: 'lance-room', status: 'owned', holds: true },
  { name: 'lance-depot', status: 'wanted', holds: true },
]

/** The server, as far as these queries go: `status:`, `has:children`, a leading
 * `-`, `key:any` letting go of the terms before it on its key, `sort:` and
 * plain words (in the name). */
function search(q = ''): Stored[] {
  const filters: { key: string; test: (one: Stored) => boolean }[] = []
  for (const term of q.split(/\s+/).filter(Boolean)) {
    const not = term.startsWith('-')
    const [key, value] = (not ? term.slice(1) : term).split(':')
    if (key === 'sort') continue
    if (value === 'any') {
      for (let at = filters.length - 1; at >= 0; at--)
        if (filters[at]?.key === key) filters.splice(at, 1)
      continue
    }
    const test =
      value === undefined
        ? (one: Stored) => one.name.includes(key as string)
        : key === 'status'
          ? (one: Stored) => (value as string).split('|').includes(one.status)
          : (one: Stored) => one.holds
    filters.push({
      key: value === undefined ? '' : (key as string),
      test: (one) => test(one) !== not,
    })
  }
  return stored.filter((one) => filters.every((filter) => filter.test(one)))
}

function respond(query: { q?: string; limit?: number }) {
  const all = search(query.q)
  const items = all.slice(0, query.limit ?? 50)
  return {
    items: items.map(thing),
    next_cursor: null,
    has_more: items.length < all.length,
    total: all.length,
  }
}

const settingsWith = (defaultSearch: string) => async () => ({
  default_currency: 'EUR',
  warranty_soon_days: 30,
  warranty_ended_days: 7,
  default_search: defaultSearch,
})

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  api.settings.mockImplementation(settingsWith('status:owned -has:children sort:added:desc'))
  api.listThings.mockImplementation(async (query) => respond(query))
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
      { path: '/things/:id', component: { template: '<p>thing</p>' } },
    ],
  })
  await router.push('/things')
  wrapper = mount(
    { template: '<router-view />' },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
}

const field = () =>
  document.body.querySelector<HTMLInputElement>('input[aria-label="Search things"]')
const settle = async () => {
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
async function typeInto(text: string) {
  const input = field() as HTMLInputElement
  input.value = text
  input.dispatchEvent(new Event('input'))
  await settle()
}
const lines = () =>
  [...document.body.querySelectorAll<HTMLElement>('.t-hidden li')].map((line) =>
    line.textContent?.replace(/\s+/g, ' ').trim(),
  )
const emptyText = () =>
  document.body.querySelector('.ik-empty-state')?.textContent?.replace(/\s+/g, ' ').trim()
/** The Things shown, by the names on the page. */
const names = () => {
  const known = new Set(stored.map((one) => one.name))
  const shown = [...document.body.querySelectorAll<HTMLElement>('*')]
    .filter((node) => !node.children.length && !node.closest('[data-testid="query-mirror"]'))
    .filter((node) => known.has(node.textContent?.trim() ?? ''))
    .map((node) => node.textContent?.trim())
  return [...new Set(shown)]
}
function link(text: string): HTMLButtonElement {
  const found = [...document.body.querySelectorAll<HTMLButtonElement>('.t-hidden button')].find(
    (button) => button.textContent?.trim() === text,
  )
  if (!found) throw new Error(`no link "${text}" in ${JSON.stringify(lines())}`)
  return found
}

describe('a search the default filters to nothing', () => {
  it('counts what each default filter hides and shows it on a click, the box saying how', async () => {
    await openThings()
    await typeInto('lance')

    expect(emptyText()).toContain('Nothing matches')
    expect(emptyText()).toContain('Try another word, or clear a default filter:')
    expect(lines()).toEqual([
      '2 Wanted or Gone · Show them',
      '1 outside -has:children · Show it',
      'Search without defaults (4)',
    ])

    link('Show them').click()
    await settle()

    expect(field()?.value).toBe('lance status:any')
    expect(document.body.querySelector('.t-hidden')).toBeNull()
    expect(names()).toEqual(expect.arrayContaining(['lance', 'lance-2']))
    expect(names()).not.toContain('lance-room')
  })

  it('drops a negated default term by its key, and all of them at once', async () => {
    await openThings()
    await typeInto('lance')

    link('Show it').click()
    await settle()
    expect(field()?.value).toBe('lance has:any')
    expect(names()).toEqual(['lance-room'])

    await typeInto('lance')
    link('Search without defaults').click()
    await settle()
    expect(field()?.value).toBe('lance status:any has:any')
    expect(names()).toEqual(
      expect.arrayContaining(['lance', 'lance-2', 'lance-room', 'lance-depot']),
    )
  })

  it('offers no link when nothing matches without the default either', async () => {
    await openThings()
    await typeInto('unit-13')

    expect(emptyText()).toContain('Nothing matches')
    expect(emptyText()).toContain('Try another word, or clear a filter.')
    expect(document.body.querySelector('.t-hidden')).toBeNull()
  })

  it('names only the filters that hide something', async () => {
    await openThings()
    // What holds Things only: the status filter hides nothing more of them than it shows.
    await typeInto('room')

    expect(names()).toEqual([])
    expect(lines()).toEqual(['1 outside -has:children · Show it', 'Search without defaults (1)'])
  })

  it('takes the default terms on one key as one filter, as key:any drops them all', async () => {
    api.settings.mockImplementation(settingsWith('status:owned|gone -status:gone -has:children'))
    await openThings()
    await typeInto('lance')

    expect(lines()).toEqual([
      '2 Wanted or Gone · Show them',
      '1 outside -has:children · Show it',
      'Search without defaults (4)',
    ])
    link('Show them').click()
    await settle()
    expect(field()?.value).toBe('lance status:any')
  })

  it('offers no "without defaults" beside the one filter there is', async () => {
    api.settings.mockImplementation(settingsWith('status:owned|gone -status:gone'))
    await openThings()
    await typeInto('lance -has:children')

    expect(lines()).toEqual(['2 Wanted or Gone · Show them'])
  })

  it('without a default search, the empty result is as it was', async () => {
    api.settings.mockImplementation(settingsWith(''))
    await openThings()
    await typeInto('unit-13')

    expect(emptyText()).toContain('Try another word, or clear a filter.')
    expect(document.body.querySelector('.t-hidden')).toBeNull()
    // No count beyond the search itself.
    expect(api.listThings.mock.calls.every(([query]) => query.limit !== 1)).toBe(true)
  })
})
