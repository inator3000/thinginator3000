// The Things Filters panel has a control for each search key worth one
// beside the ones it had (Class, Status, Places, Place, Tag): Incomplete,
// Photo (Any, With, Without), Maintenance, and From/To for Price, Bought, Warranty, Added and
// Changed. The query stays the one truth: a control shows the query's own
// term, a change of it rewrites that term in the box, and a query typed or
// edited in the box shows in the panel.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  lists: vi.fn(async () => ({ items: [] })),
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
})

const page = (...names: string[]) => ({
  items: names.map(thing),
  next_cursor: null,
  has_more: false,
  total: names.length,
})

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  api.listThings.mockResolvedValue(page('eva-01', 'eva-02'))
  api.placeTree.mockResolvedValue({
    items: [
      {
        id: '019f0000-0000-7000-8000-00000000aaaa',
        parent_id: null,
        name: 'Rack 2',
      },
    ],
  })
  api.tags.mockResolvedValue([{ name: 'lab' }])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({
    items: [
      {
        id: '019f0000-0000-7000-8000-0000000000c1',
        name: 'Server',
        fields: [
          { id: 'f1', name: 'Motherboard', type: 'text' },
          { id: 'f2', name: 'GPU', type: 'item' },
        ],
      },
      {
        id: '019f0000-0000-7000-8000-0000000000c2',
        name: 'Memory module',
        fields: [],
      },
    ],
  })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openThings(path = '/things') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p>thing</p>' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { template: '<router-view />' },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
  return router
}

const field = () =>
  document.body.querySelector<HTMLInputElement>('input[aria-label="Search things"]')
const debounce = () => new Promise((resolve) => setTimeout(resolve, 300))
const lastQuery = () => api.listThings.mock.calls.at(-1)?.[0]?.q

async function typeInto(text: string) {
  const input = field() as HTMLInputElement
  input.focus()
  input.value = text
  input.setSelectionRange(text.length, text.length)
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

const toggle = () => document.body.querySelector<HTMLButtonElement>('.ik-filter-toolbar__button')
const count = () => toggle()?.querySelector('.ik-filter-toolbar__count')?.textContent?.trim() ?? ''
async function openPanel() {
  if (toggle()?.getAttribute('aria-expanded') !== 'true') toggle()?.click()
  await flushPromises()
}
const panel = () => document.body.querySelector<HTMLElement>('.ik-filter-toolbar__fields')
const control = <T extends HTMLElement>(label: string) =>
  panel()?.querySelector<T>(`[aria-label="${label}"]`) ?? null
const dateValue = (label: string) => control<HTMLInputElement>(label)?.value ?? null
async function setDate(label: string, value: string) {
  const input = control<HTMLInputElement>(label) as HTMLInputElement
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}
async function setNumber(label: string, value: string) {
  const input = control<HTMLInputElement>(label) as HTMLInputElement
  input.value = value
  input.dispatchEvent(new Event('input'))
  input.dispatchEvent(new Event('change'))
  await flushPromises()
}
async function check(label: string) {
  control<HTMLInputElement>(label)?.click()
  await flushPromises()
}
const checked = (label: string) => control<HTMLInputElement>(label)?.checked ?? null
/** The Photo choice shown (Any, With, Without), and a press on one. */
const photoChoices = () => [
  ...(control('Photo')?.querySelectorAll<HTMLButtonElement>('[role="radio"]') ?? []),
]
const photo = () =>
  photoChoices()
    .filter((one) => one.getAttribute('aria-checked') === 'true')
    .map((one) => one.textContent?.trim())
    .join(',')
async function pickPhoto(label: string) {
  const found = photoChoices().find((one) => one.textContent?.trim() === label)
  expect(found, `Photo: ${label}`).toBeDefined()
  found?.click()
  await flushPromises()
}
/** Picks the option of the select `label` that reads `option`. */
async function choose(label: string, option: string) {
  const select = control<HTMLSelectElement>(label) as HTMLSelectElement
  const found = [...select.options].find((one) => one.text === option)
  expect(found, `${label}: ${option}`).toBeDefined()
  select.value = (found as HTMLOptionElement).value
  select.dispatchEvent(new Event('change'))
  await flushPromises()
}
/** The option the select `label` shows. */
const shown = (label: string) => {
  const select = control<HTMLSelectElement>(label)
  return select?.selectedOptions[0]?.text ?? null
}

describe('the Filters panel and the query', () => {
  it('has a control for Incomplete, Photo, Maintenance, Price and the four dates', async () => {
    await openThings()
    await openPanel()
    for (const label of [
      'Incomplete',
      'Photo',
      'Maintenance',
      'Price from',
      'Price to',
      'Bought from',
      'Bought to',
      'Warranty from',
      'Warranty to',
      'Added from',
      'Added to',
      'Changed from',
      'Changed to',
    ])
      expect(control(label), label).not.toBeNull()
  })

  it('shows what the typed query says: incomplete, date ranges, price, photo, maintenance', async () => {
    await openThings()
    await typeInto(
      'gpu is:incomplete bought:2025-01-01..2025-06-30 warranty>=2026-01-01 added:2026-11 changed<=2026-11-20 price:100..500 has:photo maintenance:overdue',
    )
    await openPanel()
    expect(checked('Incomplete')).toBe(true)
    expect(photo()).toBe('With')
    expect(shown('Maintenance')).toBe('Overdue')
    expect([dateValue('Bought from'), dateValue('Bought to')]).toEqual(['2025-01-01', '2025-06-30'])
    expect([dateValue('Warranty from'), dateValue('Warranty to')]).toEqual(['2026-01-01', ''])
    expect([dateValue('Added from'), dateValue('Added to')]).toEqual(['2026-11-01', '2026-11-30'])
    expect([dateValue('Changed from'), dateValue('Changed to')]).toEqual(['', '2026-11-20'])
    expect([dateValue('Price from'), dateValue('Price to')]).toEqual(['100', '500'])
    // Each counts on the Filters button, with the default search's status:owned.
    expect(count()).toBe('9')

    // Edited in the box, the panel follows.
    await typeInto('gpu bought:2024')
    expect(checked('Incomplete')).toBe(false)
    expect([dateValue('Bought from'), dateValue('Bought to')]).toEqual(['2024-01-01', '2024-12-31'])
    expect([dateValue('Added from'), dateValue('Added to')]).toEqual(['', ''])
    // Bought, and the default search's status:owned and -is:place.
    expect(count()).toBe('3')
  })

  it('writes each control into the query, the rest as typed, and the search follows', async () => {
    await openThings()
    await typeInto('gpu')
    await openPanel()

    await setDate('Bought from', '2025-03-01')
    expect(field()?.value).toBe('gpu bought>=2025-03-01')
    await setDate('Bought to', '2025-04-30')
    expect(field()?.value).toBe('gpu bought:2025-03-01..2025-04-30')
    await setDate('Bought from', '')
    expect(field()?.value).toBe('gpu bought<=2025-04-30')

    await setDate('Changed from', '2026-11-01')
    await setNumber('Price from', '100')
    await pickPhoto('With')
    await choose('Maintenance', 'None planned')
    expect(field()?.value).toBe(
      'gpu bought<=2025-04-30 changed>=2026-11-01 price>=100 has:photo !maintenance',
    )
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe(
      'status:owned -is:place gpu bought<=2025-04-30 changed>=2026-11-01 price>=100 has:photo !maintenance',
    )
  })

  it('bounds Price’s From and To by each other, as the dates are', async () => {
    await openThings()
    await typeInto('gpu price<=100')
    await openPanel()
    const from = control<HTMLInputElement>('Price from') as HTMLInputElement
    from.value = '500'
    from.dispatchEvent(new Event('input'))
    from.dispatchEvent(new Event('blur'))
    await flushPromises()
    expect(field()?.value).toBe('gpu price:100')
    await setNumber('Price from', '20')
    const to = control<HTMLInputElement>('Price to') as HTMLInputElement
    to.value = '5'
    to.dispatchEvent(new Event('input'))
    to.dispatchEvent(new Event('blur'))
    await flushPromises()
    expect(field()?.value).toBe('gpu price:20')
  })

  it('Incomplete keeps the places out as the default search did, and Places keeps Incomplete', async () => {
    await openThings()
    await openPanel()
    expect(shown('Places')).toBe('Without places')

    await check('Incomplete')
    // `is:` is one key: a typed is:incomplete would let the default's -is:place go.
    expect(field()?.value).toBe('is:incomplete -is:place')
    expect(shown('Places')).toBe('Without places')
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('status:owned is:incomplete -is:place')

    await choose('Places', 'Only places')
    expect(field()?.value).toBe('is:incomplete is:place')
    expect(checked('Incomplete')).toBe(true)
    await choose('Places', 'With places')
    expect(field()?.value).toBe('is:incomplete')
    expect(checked('Incomplete')).toBe(true)

    // Off again, the places stay as picked: the default's -is:place does not come back.
    await check('Incomplete')
    expect(checked('Incomplete')).toBe(false)
    expect(field()?.value).toBe('is:any')
    expect(shown('Places')).toBe('With places')
    await check('Incomplete')
    expect(field()?.value).toBe('is:incomplete')
  })

  it('Photo is Any, With or Without, Any at first, and the query and the results follow each way', async () => {
    await openThings()
    await typeInto('gpu')
    await openPanel()
    expect(photoChoices().map((one) => one.textContent?.trim())).toEqual(['Any', 'With', 'Without'])
    expect(photo()).toBe('Any')
    // No checkbox of its own any more: the three say it.
    expect(control('Has photo')).toBeNull()
    const before = Number(count())

    await pickPhoto('Without')
    expect(field()?.value).toBe('gpu -has:photo')
    expect(photo()).toBe('Without')
    expect(Number(count())).toBe(before + 1)
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('status:owned -is:place gpu -has:photo')

    await pickPhoto('With')
    expect(field()?.value).toBe('gpu has:photo')
    expect(photo()).toBe('With')
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('status:owned -is:place gpu has:photo')

    await pickPhoto('Any')
    expect(field()?.value).toBe('gpu')
    expect(photo()).toBe('Any')
    expect(Number(count())).toBe(before)

    // Typed in the box, the choice follows.
    await typeInto('gpu -has:photo')
    expect(photo()).toBe('Without')
    await typeInto('gpu has:photo has:children')
    expect(photo()).toBe('With')
    await typeInto('gpu has:children')
    expect(photo()).toBe('Any')
  })

  it('Reset takes the new filters out with the others', async () => {
    await openThings()
    await typeInto(
      'gpu is:incomplete -has:photo maintenance:due price<=5 added>=2026-01-01 tag:lab',
    )
    await openPanel()
    panel()?.parentElement?.querySelector<HTMLButtonElement>('.ik-filter-toolbar__reset')?.click()
    await flushPromises()
    expect(field()?.value).toBe('gpu')
  })
})
