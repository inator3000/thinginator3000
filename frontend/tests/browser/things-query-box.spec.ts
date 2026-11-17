// The Things search box measured in Chromium with the kit's and the app's
// styles: a query the server cannot read is said in a panel over the page,
// so neither the toolbar nor the header under the title moves; the panel of
// suggestions is as wide as the field, edge to edge; the complaint is the
// field's description and is spoken as it comes; and while the query is
// wrong the results show nothing of an earlier search: no Things, no count,
// no "Nothing matches", in each view.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { ApiError } from '@inator/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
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
  classes: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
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

const listed = (total: number) => ({
  items: [thing('batteries'), thing('box')],
  next_cursor: null,
  has_more: false,
  total,
})

const MESSAGE = 'Put a value after class:'

/** The server's answer to a query it cannot read: the 422 of `class:`. */
const unreadable = () =>
  new ApiError(
    new Response(null, { status: 422 }),
    'invalid',
    {
      detail: {
        code: 'thing.query_invalid',
        message: MESSAGE,
        params: { start: 0, end: 6 },
      },
    },
    'GET',
  )

const LONG_CLASS =
  'Rack-mounted uninterruptible power supply with a network management card and an external battery pack extension'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(async () => {
  localStorage.clear()
  await page.viewport(1280, 800)
  api.listThings.mockImplementation(async (params: { q?: string; status?: string[] }) => {
    // As the server: a key with no value after it, anywhere in the query.
    if (/(^|\s)-?[\w.]+:(\s|$)/.test(params.q ?? '')) throw unreadable()
    if (params.q) return listed(2)
    // Without the query: 7 things, 5 of them owned.
    return listed(params.status ? 5 : 7)
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({
    items: [
      { name: 'Server', fields: [] },
      { name: LONG_CLASS, fields: [{ name: 'a rather long field name', type: 'text' }] },
    ],
  })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const frame = () => new Promise((resolve) => requestAnimationFrame(resolve))

// All things, as typed alone: these are about the field and its line, not the default search.
async function openThings(path = '/things?q=') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await flushPromises()
  await frame()
}

const search = () => document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')!
const control = () => search().closest('.ik-control')!
const toolbar = () => document.querySelector('.ik-filter-toolbar')!
const header = () => document.querySelector('.ik-page-header')!
const description = () => document.querySelector('.t-results__count')
const box = (element: Element) => {
  const { left, top, width, height } = element.getBoundingClientRect()
  return { left, top, width, height }
}
/** The search's own suggestions (the Class filter has a list of its own). */
const listbox = () => document.getElementById(search().getAttribute('aria-controls') ?? '')!
const options = () => [...listbox().querySelectorAll<HTMLElement>('[role="option"]')]

/** Types `text` into the search at the caret, as a keyboard would. */
async function typeInto(text: string) {
  const input = search()
  input.focus()
  input.value = text
  input.setSelectionRange(text.length, text.length)
  input.dispatchEvent(new Event('input'))
  await flushPromises()
  await frame()
}

/** Waits out the search's debounce and the answer. */
async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await frame()
  await frame()
}

/** The element the field names as its description, with its words. */
const describedBy = () =>
  (search().getAttribute('aria-describedby') ?? '')
    .split(/\s+/u)
    .filter(Boolean)
    .map((id) => document.getElementById(id)?.textContent?.trim() ?? '')
    .join(' ')

const visibleText = (text: string) =>
  [...document.querySelectorAll<HTMLElement>('body *')].some(
    (element) =>
      element.childElementCount === 0 &&
      element.textContent?.trim() === text &&
      element.checkVisibility({ opacityProperty: false, visibilityProperty: true }) &&
      element.getBoundingClientRect().height > 0,
  )

describe.each([
  ['desktop', 1280],
  ['phone', 390],
])('on a %s', (_name, width) => {
  beforeEach(async () => {
    await page.viewport(width, 800)
  })

  it('says what the server could not read without moving the toolbar or the header', async () => {
    await openThings()
    await typeInto('class:server')
    await settle()
    // A word that has no suggestions: the field holds still, as if valid.
    await typeInto('box')
    await settle()
    const toolbarBefore = box(toolbar())
    const headerBefore = box(header())
    expect(description()?.textContent).toContain('2 things match')

    await typeInto('class:')
    await settle()

    expect(search().getAttribute('aria-invalid')).toBe('true')
    expect(visibleText(MESSAGE)).toBe(true)
    expect(box(toolbar())).toEqual(toolbarBefore)
    expect(box(header())).toEqual(headerBefore)
    // The results' head counts nothing it was not given.
    expect(description()?.textContent?.trim()).toBe('')

    // The bad part keeps its red underline.
    const wrong = [...document.querySelectorAll('.t-q-wrong')]
    expect(wrong.map((piece) => piece.textContent).join('')).toBe('class:')
    for (const piece of wrong) expect(getComputedStyle(piece).textDecorationStyle).toBe('wavy')
  })

  it('opens its suggestions exactly as wide as the field, long ones whole inside it', async () => {
    await openThings()
    await typeInto('class:')
    await frame()
    expect(options().length).toBeGreaterThan(0)
    const field = control().getBoundingClientRect()
    const list = listbox().closest('[popover]')!.getBoundingClientRect()
    // As wide as the field, under it: the kit places the popover on whole
    // pixels, so its edges sit within a pixel of the field's.
    expect(list.width).toBeCloseTo(field.width, 1)
    expect(Math.abs(list.left - field.left)).toBeLessThan(1)
    for (const option of options()) {
      expect(option.getBoundingClientRect().right).toBeLessThanOrEqual(list.right)
      for (const part of option.children) {
        expect(part.getBoundingClientRect().right).toBeLessThanOrEqual(list.right)
      }
    }
    // The long class is there whole, broken inside the panel rather than cut or running past it.
    const labels = options().map((option) => option.querySelector('.t-query__label') as HTMLElement)
    for (const label of labels) expect(label.scrollWidth).toBeLessThanOrEqual(label.clientWidth + 1)
    expect(labels.some((label) => label.getBoundingClientRect().height > 24)).toBe(true)
  })

  it('keeps the complaint under the suggestions, not over them', async () => {
    await openThings()
    await typeInto('class:')
    await settle()
    expect(options().length).toBeGreaterThan(0)
    expect(visibleText(MESSAGE)).toBe(true)
    const message = document.getElementById(search().getAttribute('aria-describedby') ?? '')!
    expect(message.textContent?.trim()).toBe(MESSAGE)
    expect(listbox().checkVisibility()).toBe(true)
    const last = options().at(-1)!.getBoundingClientRect()
    expect(last.height).toBeGreaterThan(0)
    const said = message.getBoundingClientRect()
    expect(said.top).toBeGreaterThanOrEqual(last.bottom)
    // Nothing lies over it: the point in its middle is its own.
    const over = document.elementFromPoint(said.left + said.width / 2, said.top + said.height / 2)
    expect(over === message || message.contains(over)).toBe(true)
    // Picking one goes on as before.
    expect(search().getAttribute('aria-expanded')).toBe('true')
  })
})

it('gives the complaint to assistive technology', async () => {
  await openThings()
  await typeInto('class:')
  await settle()
  expect(search().getAttribute('aria-invalid')).toBe('true')
  expect(describedBy()).toBe(MESSAGE)
  const live = [
    ...document.querySelectorAll<HTMLElement>('[aria-live], [role="alert"], [role="status"]'),
  ]
  expect(live.some((region) => region.textContent?.trim() === MESSAGE)).toBe(true)
})

it('arriving with a query it cannot read, says only that: no count, no "Nothing matches"', async () => {
  await openThings()
  const headerShown = box(header())
  wrapper?.unmount()
  document.body.innerHTML = ''

  await openThings('/things?q=class%3A')
  await settle()
  expect(search().getAttribute('aria-invalid')).toBe('true')
  expect(visibleText(MESSAGE)).toBe(true)
  expect(description()?.textContent?.trim()).toBe('')
  expect(visibleText('Nothing matches')).toBe(false)
  expect(box(header())).toEqual(headerShown)
})

it('holds its place when the list fails to load', async () => {
  await openThings()
  const headerShown = box(header())
  api.listThings.mockRejectedValue(new Error('offline'))
  await typeInto('box')
  await settle()
  expect(box(header())).toEqual(headerShown)
})

describe('the complaint as a tip, the field not in hand', () => {
  /** The complaint the field is described by, as shown in the panel. */
  const said = () => document.getElementById(search().getAttribute('aria-describedby') ?? '')
  const showing = () =>
    !!said()?.checkVisibility({ opacityProperty: false, visibilityProperty: true })

  it('stays while the pointer crosses from the field onto it', async () => {
    await openThings('/things?q=class%3A')
    await settle()
    expect(document.activeElement).not.toBe(search())
    expect(showing()).toBe(false)

    await userEvent.hover(control())
    await frame()
    expect(showing()).toBe(true)

    await userEvent.hover(said()!, { timeout: 1000 })
    await new Promise((resolve) => setTimeout(resolve, 400))
    expect(showing()).toBe(true)

    await userEvent.hover(header())
    await new Promise((resolve) => setTimeout(resolve, 400))
    expect(showing()).toBe(false)
  })

  it('goes away on Escape wherever focus is', async () => {
    await openThings('/things?q=class%3A')
    await settle()
    await userEvent.hover(control())
    await frame()
    expect(showing()).toBe(true)
    expect(document.activeElement).not.toBe(search())

    await userEvent.keyboard('{Escape}')
    await frame()
    expect(showing()).toBe(false)
  })
})

const PLACE = '019f0000-0000-7000-8000-00000000aaaa'

it('arriving with a query it cannot read beside a status and a tag, puts them in it', async () => {
  await openThings(`/things?q=class%3A&status=owned&place=${PLACE}&tag=lab`)
  await settle()
  // Status and Tag are query terms: an older link's are written into the query.
  expect(search().value).toBe('class: status:owned tag:lab')
  expect(search().getAttribute('aria-invalid')).toBe('true')
  expect(description()?.textContent?.trim()).toBe('')
})

/** A Thing's name shown in the results, in whichever view. */
const shown = (name: string) =>
  [...document.querySelectorAll<HTMLElement>('.t-results *')].some(
    (element) =>
      element.childElementCount === 0 &&
      element.textContent?.trim() === name &&
      element.getBoundingClientRect().height > 0,
  )

describe.each([
  ['desktop', 1280],
  ['phone', 390],
])('a query it cannot read on a %s', (_name, width) => {
  const selectToggle = () => document.querySelector<HTMLButtonElement>('.t-select-toggle')!

  beforeEach(async () => {
    await page.viewport(width, 800)
    // An editor's page: it has Select, which picks only what is shown.
    workspaceStore.sync({
      workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
      default_workspace_id: 'w1',
    })
  })
  afterEach(() => workspaceStore.clear())

  it.each(['rows', 'cards', 'table'])(
    'in %s, shows only the complaint until the query reads again',
    async (view) => {
      await openThings(`/things?q=&view=${view}`)
      await typeInto('box')
      await settle()
      expect(shown('batteries')).toBe(true)
      expect(description()?.textContent?.trim()).toBe('2 things match')

      await typeInto('box class:')
      await settle()
      expect(visibleText(MESSAGE)).toBe(true)
      // Nothing of the search before: its Things, its count, or an empty state.
      expect(shown('batteries')).toBe(false)
      expect(document.querySelector('.t-results table')).toBeNull()
      expect(description()?.textContent?.trim()).toBe('')
      expect(visibleText('Nothing matches')).toBe(false)
      expect(visibleText('Custom search')).toBe(true)
      // Nothing is shown to pick: Select would pick the earlier search's Things.
      expect(selectToggle().disabled).toBe(true)

      await typeInto('box')
      await settle()
      expect(visibleText(MESSAGE)).toBe(false)
      expect(shown('batteries')).toBe(true)
      expect(description()?.textContent?.trim()).toBe('2 things match')
      expect(selectToggle().disabled).toBe(false)
    },
  )
})
