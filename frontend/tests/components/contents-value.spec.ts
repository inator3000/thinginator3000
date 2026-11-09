// The Thing page header tells what the Thing's contents cost: one chip with a
// total per currency, the breakdown on hover, focus or tap, nothing when it
// holds nothing.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const KITCHEN = '019f0000-0000-7000-8000-0000000000c1'
const SHELF = '019f0000-0000-7000-8000-0000000000c2'
const JACKET = '019f0000-0000-7000-8000-0000000000c3'

type Path = { id: string; name: string; is_place: boolean }[]

function thing(path: Path, overrides: Record<string, unknown> = {}) {
  return {
    id: JACKET,
    parent_id: path.at(-1)?.id ?? null,
    name: 'EVA-01',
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
    vendor: null,
    warranty_until: null,
    tags: [],
    notes: null,
    path,
    children_count: 0,
    descendants_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    applied_classes: [],
    details_shown: true,
    hidden_fields: [],
    builtin_fields: { details: [], purchase: [] },
    purchase_shown: true,
    slot: null,
    cover: null,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
    ...overrides,
  }
}
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingView from '../../src/views/things/ThingView.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(path: Path, overrides: Record<string, unknown> = {}) {
  api.getThing.mockResolvedValue(thing(path, overrides))
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${JACKET}`)
  wrapper = mount(
    {
      components: { NDialogProvider },
      template: '<n-dialog-provider><router-view /></n-dialog-provider>',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  const header = document.body.querySelector('header')
  if (!header) throw new Error('no page header')
  return header
}

const line = (currency: string, total: string, things = 1) => ({ currency, total, things })
const nothing = { parts: [], inside: [], total: [], own: [], with_self: [], unpriced: 0 }
const server = {
  parts: [line('UAH', '12720.00', 4), line('USD', '89.00')],
  inside: [line('UAH', '1620.00', 2)],
  total: [line('UAH', '14340.00', 6), line('USD', '89.00')],
  own: [line('UAH', '4199.00')],
  with_self: [line('UAH', '18539.00', 7), line('USD', '89.00')],
  unpriced: 2,
}
const text = (node: Element | null | undefined) => node?.textContent?.replace(/\s+/g, ' ').trim()
/** What the header says, without its closed ⋮ menu's rows ("Add inside" is an action, not a value). */
function said(header: Element) {
  const copy = header.cloneNode(true) as Element
  for (const menu of copy.querySelectorAll('[role="menu"]')) menu.remove()
  return copy.textContent ?? ''
}
// The priced chip is a button (the tip's trigger) around the chip; the unpriced one is the chip.
const chip = (header: Element) =>
  header.querySelector('.t-value-chip-trigger button') ?? header.querySelector('.t-value-chip')

/** The breakdown a screen reader is told of: the tip the open trigger describes (its rows
 * stay in the DOM while it is closed, as every v2 popover's). */
function tipLines() {
  const button = document.body.querySelector('.t-value-chip-trigger button')
  const id =
    button?.getAttribute('aria-expanded') === 'true' && button.getAttribute('aria-describedby')
  const tip = id ? document.getElementById(id)?.querySelector('.t-value-tip') : null
  return [...(tip?.querySelectorAll('dt') ?? [])].map(
    (dt) => `${text(dt)}: ${text(dt.nextElementSibling)}`,
  )
}

async function breakdown(header: Element) {
  chip(header)?.dispatchEvent(new MouseEvent('mouseenter'))
  await flushPromises()
  return tipLines()
}

/** A real pointer sequence: the kit's outside-press listens to pointerdown, the chip to click. */
async function tap(target: Element) {
  target.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))
  target.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, detail: 1 }))
  target.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, detail: 1 }))
  target.dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 1 }))
  await flushPromises()
}

/** A phone: no hover, so a tap opens and closes the breakdown. */
function touchScreen() {
  const real = window.matchMedia.bind(window)
  vi.spyOn(window, 'matchMedia').mockImplementation((query: string) => {
    const result = real(query)
    if (!query.includes('hover')) return result
    return Object.create(result, {
      matches: { value: false },
      addEventListener: { value: () => {} },
      removeEventListener: { value: () => {} },
    })
  })
}

describe('the contents value chip', () => {
  it('totals each currency apart and breaks the total down on hover', async () => {
    const header = await open([], { contents_value: server, descendants_count: 9 })
    expect(text(chip(header))).toBe('₴14,340 + $89 inside')
    expect(await breakdown(header)).toEqual([
      'Parts & slots: ₴12,720 + $89',
      'Inside: ₴1,620',
      'With EVA-01: ₴18,539 + $89',
    ])
    expect(text(document.body.querySelector('.t-value-tip__note'))).toBe('2 without price')
  })

  it('opens and closes the breakdown with a tap where there is no hover', async () => {
    touchScreen()
    const header = await open([], { contents_value: server, descendants_count: 9 })
    const button = chip(header) as HTMLElement
    button.dispatchEvent(new MouseEvent('mouseenter'))
    await flushPromises()
    expect(tipLines()).toEqual([])
    await tap(button)
    expect(tipLines()).toHaveLength(3)
    expect(button.getAttribute('aria-expanded')).toBe('true')
    // The second tap on the chip closes it (the pointer-up there is not "outside").
    await tap(button)
    expect(button.getAttribute('aria-expanded')).toBe('false')
    await tap(button)
    expect(button.getAttribute('aria-expanded')).toBe('true')
    await tap(document.body)
    expect(button.getAttribute('aria-expanded')).toBe('false')
  })

  it('toggles with Enter or Space after Escape closed it', async () => {
    const header = await open([], { contents_value: server, descendants_count: 9 })
    const button = chip(header) as HTMLElement
    button.dispatchEvent(new MouseEvent('mouseenter'))
    await flushPromises()
    expect(button.getAttribute('aria-expanded')).toBe('true')
    button.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    expect(button.getAttribute('aria-expanded')).toBe('false')
    // A keyboard-activated click carries no pointer (detail 0).
    button.dispatchEvent(new MouseEvent('click', { bubbles: true, detail: 0 }))
    await flushPromises()
    expect(button.getAttribute('aria-expanded')).toBe('true')
    // A mouse click while hovering leaves it open.
    await tap(button)
    expect(button.getAttribute('aria-expanded')).toBe('true')
  })

  it('leaves out the lines a place has nothing for', async () => {
    const header = await open([], {
      is_place: true,
      contents_value: {
        ...nothing,
        inside: server.total,
        total: server.total,
        with_self: server.total,
      },
    })
    expect(await breakdown(header)).toEqual(['Inside: ₴14,340 + $89'])
    expect(document.body.querySelector('.t-value-tip__note')).toBeNull()
  })

  it('shows nothing for a Thing that holds nothing, priced or not', async () => {
    const header = await open([], {
      price: '21999.00',
      currency: 'UAH',
      contents_value: {
        ...nothing,
        own: [line('UAH', '21999.00')],
        with_self: [line('UAH', '21999.00')],
      },
    })
    expect(chip(header)).toBeNull()
    expect(said(header)).not.toContain('inside')
  })

  it('says how many inside have no price when none has one', async () => {
    const header = await open([], { contents_value: { ...nothing, unpriced: 3 } })
    expect(text(chip(header))).toBe('3 inside without price')
    expect(chip(header)?.tagName).not.toBe('BUTTON')
  })
})
