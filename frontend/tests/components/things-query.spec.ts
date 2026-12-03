// The Things search as a query: the field colours what is typed, suggests
// keys, classes, fields and values at the caret, says under itself what the
// server could not read (and shows nothing of the list it had until a query
// reads again), keeps the query in the
// address for a reload and the browser's back, and the Class filter writes
// class:x into the query and shows the one it holds. Plain words still type
// and search as before: no suggestion takes Enter unless the arrows chose it.
import { ApiError } from '@inator/ui-kit/api'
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

function rejected(body: unknown) {
  return new ApiError(new Response(null, { status: 422 }), 'invalid', body, 'GET')
}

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
const mirror = () => document.body.querySelector<HTMLElement>('[data-testid="query-mirror"]')
const options = () =>
  [...document.body.querySelectorAll<HTMLElement>('.t-query__list [role="option"]')].map(
    (row) => row.querySelector('.t-query__label')?.textContent,
  )
const debounce = () => new Promise((resolve) => setTimeout(resolve, 300))
const lastQuery = () => api.listThings.mock.calls.at(-1)?.[0]?.q

async function typeInto(text: string, caret = text.length) {
  const input = field() as HTMLInputElement
  input.focus()
  input.value = text
  input.setSelectionRange(caret, caret)
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function press(key: string) {
  field()?.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }))
  await flushPromises()
}

/** The mirror's pieces as `kind:text`, the spaces left out. */
function colours(): string[] {
  return [...(mirror()?.querySelectorAll<HTMLElement>('.t-query__line > span') ?? [])]
    .filter((span) => span.textContent?.trim())
    .map((span) => {
      const kind = [...span.classList].find(
        (name) => name.startsWith('t-q-') && name !== 't-q-wrong',
      )
      const wrong = span.classList.contains('t-q-wrong') ? '!' : ''
      return `${kind?.slice(4)}${wrong}:${span.textContent}`
    })
}

describe('the search field', () => {
  it('colours keys, operators and values under the text as typed', async () => {
    await openThings()
    await typeInto('class:server !server.motherboard cable')

    expect(colours()).toEqual([
      'key:class',
      'op::',
      'value:server',
      'op:!',
      'key:server',
      'dot:.',
      'key:motherboard',
      'text:cable',
    ])
    // The copy is the same text, so it sits under the input's own.
    expect(mirror()?.textContent).toBe(field()?.value)
    expect(mirror()?.getAttribute('aria-hidden')).toBe('true')
  })

  it('suggests a class, then its fields, and takes one with the arrows and Enter', async () => {
    await openThings()
    await typeInto('ser')
    expect(field()?.getAttribute('aria-expanded')).toBe('true')
    expect(options()).toEqual(['serial:', 'server.'])

    await press('ArrowDown')
    await press('ArrowDown')
    expect(field()?.getAttribute('aria-activedescendant')).toBeTruthy()
    await press('Enter')
    expect(field()?.value).toBe('server.')
    expect(options()).toEqual(['server.motherboard', 'server.gpu'])

    await press('Tab')
    expect(field()?.value).toBe('server.motherboard:')
    expect(field()?.selectionStart).toBe('server.motherboard:'.length)
  })

  it('suggests values after class: and status:', async () => {
    await openThings()
    await typeInto('class:')
    expect(options()).toEqual(['server', 'memory_module', 'any'])
    await typeInto('status:w')
    expect(options()).toEqual(['wanted'])
    await typeInto('place:r')
    expect(options()).toEqual(['Rack 2'])
  })

  it('suggests the fields the workspace added to Details beside its own', async () => {
    api.builtinClasses.mockResolvedValue({
      items: [
        {
          key: 'details',
          name: 'Details',
          fields: [],
          custom_fields: [{ id: 'f1', name: 'Firmware', type: 'text', unit: null }],
          things_count: 0,
        },
      ],
    })
    await openThings()
    await typeInto('details.')
    expect(options()).toContain('details.manufacturer')
    expect(options()).toContain('details.firmware')
  })

  it('leaves plain words alone: Enter searches, Escape closes the list', async () => {
    await openThings('/things?q=')
    await typeInto('cable')
    expect(options()).toEqual([])
    expect(field()?.getAttribute('aria-expanded')).toBe('false')
    await press('Enter')
    expect(field()?.value).toBe('cable')
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('cable')

    // A list is open, but nothing is chosen: Enter is the search's.
    await typeInto('st')
    expect(options()).toEqual(['status:'])
    await press('Enter')
    expect(field()?.value).toBe('st')
    // Tab from a plain word leaves the field as it is.
    const tab = new KeyboardEvent('keydown', {
      key: 'Tab',
      bubbles: true,
      cancelable: true,
    })
    field()?.dispatchEvent(tab)
    await flushPromises()
    expect(tab.defaultPrevented).toBe(false)
    expect(field()?.value).toBe('st')
    await press('Escape')
    expect(options()).toEqual([])
  })

  it('says under itself what the server could not read and marks where, and only that', async () => {
    await openThings()
    expect(document.body.textContent).toContain('eva-01')
    api.listThings.mockRejectedValueOnce(
      rejected({
        detail: {
          code: 'thing.query_invalid',
          message: 'There is no class "srv"',
          // Of what was sent: the default search, then what was typed.
          params: { start: 29, end: 32 },
        },
      }),
    )
    await typeInto('class:srv')
    await debounce()
    await flushPromises()

    const problem = document.body.querySelector('.t-query__problem')
    expect(problem?.textContent).toBe('There is no class "srv"')
    expect(field()?.getAttribute('aria-invalid')).toBe('true')
    expect(field()?.getAttribute('aria-describedby')).toBe(problem?.id)
    expect(colours()).toEqual(['key:class', 'op::', 'value!:srv'])
    // Not a failure of the list: no notice over it. Nor is it the earlier
    // search's answer: its Things go, with no "Nothing matches" for them.
    expect(document.body.querySelector('.ik-inline-notice')).toBeNull()
    expect(document.body.textContent).not.toContain('eva-01')
    expect(document.body.textContent).not.toContain('Nothing matches')

    // Typing on puts the complaint away until the server answers again.
    await typeInto('class:server')
    expect(document.body.querySelector('.t-query__problem')).toBeNull()
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('status:owned -is:place class:server')
    expect(document.body.querySelector('.t-query__problem')).toBeNull()
    expect(document.body.textContent).toContain('eva-01')
  })

  it('a default the workspace can no longer read gives way to the built-in one, and says so', async () => {
    // Saved as class:server; the class was renamed since.
    api.settings.mockResolvedValueOnce({
      default_currency: 'EUR',
      warranty_soon_days: 30,
      warranty_ended_days: 7,
      default_search: 'class:server',
    })
    api.listThings.mockRejectedValueOnce(
      rejected({
        detail: {
          code: 'thing.query_invalid',
          message: 'There is no class "server"',
          params: { start: 6, end: 12 },
        },
      }),
    )
    await openThings()
    expect(api.listThings.mock.calls.map((call) => call[0]?.q)).toEqual([
      'class:server',
      'status:owned -is:place',
    ])
    expect(document.body.textContent).toContain('eva-01')
    expect(document.body.querySelector('.t-query__problem')).toBeNull()
    const hint = document.body.querySelector<HTMLAnchorElement>('.t-default-search')
    expect(hint?.textContent?.trim()).toBe('default search unreadable')
    expect(hint?.title).toContain('There is no class "server"')
    expect(hint?.getAttribute('href')).toBe('/settings/general#default-search')

    // Typing goes on over the built-in one, with no second refusal first.
    api.listThings.mockClear()
    await typeInto('lamp')
    await debounce()
    await flushPromises()
    expect(api.listThings.mock.calls.map((call) => call[0]?.q)).toEqual([
      'status:owned -is:place lamp',
    ])
  })

  it('a typo over a saved default is the typed part’s: the default stays', async () => {
    api.settings.mockResolvedValueOnce({
      default_currency: 'EUR',
      warranty_soon_days: 30,
      warranty_ended_days: 7,
      default_search: 'tag:lab',
    })
    await openThings()
    expect(lastQuery()).toBe('tag:lab')
    api.listThings.mockClear()
    api.listThings.mockRejectedValueOnce(
      rejected({
        detail: {
          code: 'thing.query_invalid',
          message: 'There is no class "nope"',
          // Of "tag:lab class:nope": the typed term, from the typed part's first character.
          params: { start: 8, end: 18 },
        },
      }),
    )
    await typeInto('class:nope')
    await debounce()
    await flushPromises()
    expect(api.listThings.mock.calls.map((call) => call[0]?.q)).toEqual(['tag:lab class:nope'])
    expect(document.body.querySelector('.t-query__problem')?.textContent).toBe(
      'There is no class "nope"',
    )
    // No count for the refused query, but it is still over the default search.
    expect(document.body.querySelector('.t-results__count')?.textContent?.trim()).toBe(
      'default search',
    )
    await typeInto('class:server')
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('tag:lab class:server')
    expect(document.body.querySelector('.t-results__count')?.textContent?.trim()).toBe(
      '2 things match · default search',
    )
  })

  it('holds no more than the server reads with the default search before it', async () => {
    await openThings()
    // 500 in all: the default's 22 characters and a space go first.
    expect(field()?.maxLength).toBe(477)
    await typeInto('status:any is:any')
    expect(field()?.maxLength).toBe(500)
    wrapper?.unmount()
    await openThings('/things?q=')
    expect(field()?.maxLength).toBe(500)
  })

  it("says so when what the server could not read is the default search's", async () => {
    await openThings()
    api.listThings.mockRejectedValueOnce(
      rejected({
        detail: {
          code: 'thing.query_invalid',
          message: 'There is no key "colour"',
          params: { start: 0, end: 6 },
        },
      }),
    )
    await typeInto('lamp')
    await debounce()
    await flushPromises()
    expect(document.body.querySelector('.t-query__problem')?.textContent).toBe(
      'In the default search: There is no key "colour"',
    )
  })

  it('has a short syntax help', async () => {
    await openThings()
    const help = document.body.querySelector('[data-testid="query-help"]')
    expect(help?.textContent).toContain('gpu.vram>=12')
    expect(help?.textContent).toContain('!server.board')
    // No filter on a key, and how it differs from the value "any".
    expect(help?.textContent).toContain('status:any')
    expect(help?.textContent).toContain('key:"any"')
    // The built-in classes' fields and the purchase filters.
    expect(help?.textContent).toContain('details.maker:AMD')
    expect(help?.textContent).toContain('purchase.x')
    expect(help?.textContent).toContain('price>1000')
    expect(help?.textContent).toContain('warranty<2026-01')
    expect(help?.textContent).toContain('price:100..500')
    expect(help?.textContent).toContain('price>1000eur')
    expect(help?.textContent).toContain('shop:aliexpress')
    expect(help?.textContent).toContain('qty>1')
    expect(help?.textContent).toContain('changed:2026-11')
    expect(help?.textContent).toContain('added>-7d')
    // Dates counted from today.
    expect(help?.textContent).toContain('<+60d')
    expect(help?.textContent).toContain('<today')
    expect(help?.textContent).toContain('place: list: name:')
    expect(help?.textContent).toContain('link: notes:')
    expect(help?.textContent).toContain('currency:eur')
    expect(help?.textContent).toContain('asset:000-123')
    expect(help?.textContent).toContain('price, asset…')
    expect(document.body.querySelector('button[aria-label="Search syntax"]')).not.toBeNull()
  })
})

describe('the query in the address', () => {
  it('comes from the address on arrival and goes back to it as typed', async () => {
    const router = await openThings('/things?q=class%3Aserver%20!server.gpu')
    expect(field()?.value).toBe('class:server !server.gpu')
    expect(api.listThings.mock.calls[0]?.[0]?.q).toBe('class:server !server.gpu')

    await typeInto('gpu.vram>=12')
    await debounce()
    await flushPromises()
    expect(router.currentRoute.value.query.q).toBe('gpu.vram>=12')
    expect(lastQuery()).toBe('gpu.vram>=12')
  })

  it('arriving with a query it cannot read, says only that: no count, no "Nothing matches"', async () => {
    api.listThings.mockReset().mockRejectedValue(
      rejected({
        detail: {
          code: 'thing.query_invalid',
          message: 'There is no class "srv"',
          params: { start: 6, end: 9 },
        },
      }),
    )
    await openThings('/things?q=class%3Asrv')
    await flushPromises()

    expect(document.body.querySelector('.t-query__problem')?.textContent).toBe(
      'There is no class "srv"',
    )
    // No count is coming for this query: the line does not wait for one.
    expect(document.body.querySelector('.t-count-pending')).toBeNull()
    expect(document.body.querySelector('.t-results__count')?.textContent?.trim()).toBe('')
    expect(document.body.textContent).not.toContain('Nothing matches')
  })

  it('says in the results what it cannot read, and clearing the search lists the Things again', async () => {
    api.listThings.mockRejectedValueOnce(
      rejected({
        detail: {
          code: 'thing.query_invalid',
          message: 'Expected a value after ">"',
          params: { start: 6, end: 7 },
        },
      }),
    )
    await openThings('/things?q=price%3E%3Eabc%20(')
    await flushPromises()

    // The list is not blank: its card says the search cannot be read, and why.
    const results = () => document.body.querySelector('.t-results')?.textContent ?? ''
    expect(results()).toContain("This search can't be read")
    expect(results()).toContain('Expected a value after ">"')
    expect(results()).not.toContain('Nothing matches')

    const clear = [...document.body.querySelectorAll<HTMLButtonElement>('.t-results button')].find(
      (button) => button.textContent?.trim() === 'Clear search',
    )
    clear?.click()
    await debounce()
    await flushPromises()
    expect((field() as HTMLInputElement).value).toBe('')
    expect(results()).not.toContain("This search can't be read")
    expect(results()).toContain('eva-01')
  })

  it('follows the browser back to an earlier query', async () => {
    const router = await openThings('/things?q=tag%3Alab')
    await router.push('/things?q=class%3Aserver')
    await flushPromises()
    expect(field()?.value).toBe('class:server')
    router.back()
    await new Promise((resolve) => setTimeout(resolve, 20))
    await flushPromises()
    expect(router.currentRoute.value.query.q).toBe('tag:lab')
    expect(field()?.value).toBe('tag:lab')
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('tag:lab')
  })
})

describe('the Class filter', () => {
  it('writes class:x into the query and shows the class the query names', async () => {
    const router = await openThings('/things?q=asus')
    const classPicker = () =>
      document.body.querySelector<HTMLInputElement>('input[aria-label="Class"]')
    expect(classPicker()).not.toBeNull()

    const combo = wrapper
      ?.findAllComponents({ name: 'ComboBox' })
      .find((node) => node.find('input').attributes('aria-label') === 'Class')
    combo?.vm.$emit('update:modelValue', 'memory_module')
    await flushPromises()
    expect(field()?.value).toBe('class:memory_module asus')
    await debounce()
    await flushPromises()
    expect(router.currentRoute.value.query.q).toBe('class:memory_module asus')
    expect(combo?.props('modelValue')).toBe('memory_module')

    await typeInto('class:Server asus')
    expect(combo?.props('modelValue')).toBe('server')
    combo?.vm.$emit('update:modelValue', '')
    await flushPromises()
    expect(field()?.value).toBe('asus')
  })
})

describe('the Status, Place and Tag filters', () => {
  const picker = (label: string) =>
    wrapper
      ?.findAllComponents({ name: label === 'Status' ? 'Select' : 'ComboBox' })
      .find(
        (node) =>
          node.find(label === 'Status' ? 'select' : 'input').attributes('aria-label') === label,
      )
  const count = () =>
    document.body.querySelector('.ik-filter-toolbar__count')?.textContent?.trim() ?? ''

  it('show what the typed query names, as the Class filter does, and count it', async () => {
    await openThings('/things?q=')
    await typeInto('status:wanted tag:LAB place="rack 2" asus')
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('status:wanted tag:LAB place="rack 2" asus')
    expect(api.listThings.mock.calls.at(-1)?.[0]).not.toHaveProperty('status')
    expect(picker('Status')?.props('modelValue')).toBe('wanted')
    expect(picker('Tag')?.props('modelValue')).toBe('lab')
    expect(picker('Place')?.props('modelValue')).toBe('019f0000-0000-7000-8000-00000000aaaa')
    expect(count()).toBe('3')
  })

  it('write status:, tag: and place= into the query, and take them out', async () => {
    const router = await openThings('/things?q=asus')
    picker('Status')?.vm.$emit('update:modelValue', 'gone')
    picker('Tag')?.vm.$emit('update:modelValue', 'lab')
    picker('Place')?.vm.$emit('update:modelValue', '019f0000-0000-7000-8000-00000000aaaa')
    await flushPromises()
    expect(field()?.value).toBe('asus status:gone tag:lab place="Rack 2"')
    await debounce()
    await flushPromises()
    expect(router.currentRoute.value.query.q).toBe('asus status:gone tag:lab place="Rack 2"')
    expect(lastQuery()).toBe('asus status:gone tag:lab place="Rack 2"')

    picker('Status')?.vm.$emit('update:modelValue', 'owned')
    picker('Tag')?.vm.$emit('update:modelValue', '')
    await flushPromises()
    expect(field()?.value).toBe('asus status:owned place="Rack 2"')
  })

  it('show no place for place:, which finds every place whose name holds the value', async () => {
    await openThings('/things?q=')
    await typeInto('place:"rack 2"')
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('place:"rack 2"')
    expect(picker('Place')?.props('modelValue')).toBe('')
  })

  it('search a place that shares its name with another by its id, and show the one picked', async () => {
    const GARAGE_SHELF = '019f0000-0000-7000-8000-00000000bb01'
    const OFFICE_SHELF = '019f0000-0000-7000-8000-00000000bb02'
    api.placeTree.mockResolvedValue({
      items: [
        { id: '019f0000-0000-7000-8000-00000000bb00', parent_id: null, name: 'Garage' },
        { id: GARAGE_SHELF, parent_id: '019f0000-0000-7000-8000-00000000bb00', name: 'Shelf' },
        { id: '019f0000-0000-7000-8000-00000000bb03', parent_id: null, name: 'Office' },
        { id: OFFICE_SHELF, parent_id: '019f0000-0000-7000-8000-00000000bb03', name: 'Shelf' },
      ],
    })
    await openThings('/things?q=asus')
    picker('Place')?.vm.$emit('update:modelValue', OFFICE_SHELF)
    await debounce()
    await flushPromises()
    expect(field()?.value).toBe('asus')
    expect(api.listThings.mock.calls.at(-1)?.[0]).toMatchObject({ q: 'asus', within: OFFICE_SHELF })
    expect(picker('Place')?.props('modelValue')).toBe(OFFICE_SHELF)

    // A place of a name of its own is a term again, and the id goes.
    picker('Place')?.vm.$emit('update:modelValue', '019f0000-0000-7000-8000-00000000bb03')
    await debounce()
    await flushPromises()
    expect(field()?.value).toBe('asus place=Office')
    expect(api.listThings.mock.calls.at(-1)?.[0]).not.toHaveProperty('within', OFFICE_SHELF)
  })

  it('leave a negated or either-or term to the query: it is sent, not shown as picked', async () => {
    await openThings('/things?q=')
    await typeInto('-status:wanted -tag:lab status:owned|gone')
    await debounce()
    await flushPromises()
    expect(lastQuery()).toBe('-status:wanted -tag:lab status:owned|gone')
    expect(picker('Status')?.props('modelValue')).toBe('')
    expect(picker('Tag')?.props('modelValue')).toBe('')
    expect(count()).toBe('')
  })
})
