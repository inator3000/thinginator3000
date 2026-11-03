// Empty fields on the Thing page fold under one quiet "N empty fields" row per
// card, which opens them in place; a required empty field never folds, and a
// card with nothing filled shows only that row.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const LAMP = '019f0000-0000-7000-8000-0000000000d1'
const DESK = '019f0000-0000-7000-8000-0000000000d2'

function field(name: string, value: string | null, extra: Record<string, unknown> = {}) {
  return {
    id: `f-${name.toLowerCase()}`,
    name,
    type: 'text',
    unit: null,
    required: false,
    value,
    missing: false,
    slot: null,
    ...extra,
  }
}

const quietSlot = field('Bulb', null, {
  type: 'item',
  slot: {
    min: 0,
    max: 1,
    class_min: 0,
    class_max: 1,
    overridden: false,
    count: 0,
    missing: 0,
    free: 1,
    accepts_class: null,
    children: [],
    off_class_ids: [],
  },
})

function thing(overrides: Record<string, unknown> = {}) {
  return {
    id: LAMP,
    parent_id: null,
    name: 'Lamp',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: 'IKEA',
    model: null,
    serial_number: null,
    purchased_at: null,
    price: null,
    currency: null,
    vendor: null,
    warranty_until: null,
    tags: [],
    notes: null,
    path: [],
    children_count: 0,
    descendants_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    applied_classes: [],
    details_shown: true,
    hidden_fields: [],
    builtin_fields: { details: [field('Socket', null, { required: true })], purchase: [] },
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
let router: Router

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** Turns the page's "Edit mode" switch on: the cards' pencils and empty fields show in it. */
async function editMode() {
  const toggle = document.body.querySelector<HTMLElement>('[role="switch"][aria-label="Edit mode"]')
  if (!toggle) return
  if (toggle.getAttribute('aria-checked') !== 'true') {
    toggle.click()
    await flushPromises()
  }
}

async function open(things: Record<string, ReturnType<typeof thing>>, id: string) {
  api.getThing.mockImplementation(async (thingId: string) => things[thingId])
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${id}`)
  wrapper = mount(
    {
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
  await editMode()
}

/** A card of the page by its title. */
function card(title: string): HTMLElement {
  const found = [...document.body.querySelectorAll<HTMLElement>('.inator-page-card')].find(
    (node) => node.querySelector('.inator-section-header__title')?.textContent?.trim() === title,
  )
  if (!found) throw new Error(`no ${title} card`)
  return found
}
/** The node's text, a space between its pieces as a reader sees them. */
function text(node: Element): string {
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT)
  const parts: string[] = []
  while (walker.nextNode()) parts.push(walker.currentNode.textContent?.trim() ?? '')
  return parts.filter(Boolean).join(' ').replace(/\s+/g, ' ')
}
const toggle = (node: Element) => node.querySelector<HTMLButtonElement>('.t-fold__toggle')
const tiles = (node: Element) =>
  [...node.querySelectorAll('.t-spec__label')].map((label) => label.textContent?.trim())

async function press(element: HTMLElement | null | undefined) {
  if (!element) throw new Error('no such control')
  element.click()
  await flushPromises()
}

describe('the Details card', () => {
  it('shows the filled and the required empty fields, the rest under one row', async () => {
    await open({ [LAMP]: thing() }, LAMP)
    const details = card('Details')
    expect(tiles(details)).toEqual(['Manufacturer', 'Quantity', 'Socket'])
    expect(text(toggle(details)!)).toBe('2 empty fields')
    expect(toggle(details)!.getAttribute('aria-expanded')).toBe('false')
  })

  it('opens the folded fields in place and folds them again', async () => {
    await open({ [LAMP]: thing() }, LAMP)
    const details = card('Details')
    await press(toggle(details))
    expect(tiles(details)).toEqual(['Manufacturer', 'Quantity', 'Socket', 'Model', 'Serial number'])
    expect(text(toggle(details)!)).toBe('Hide empty fields')
    expect(toggle(details)!.getAttribute('aria-expanded')).toBe('true')
    await press(toggle(details))
    expect(tiles(details)).toEqual(['Manufacturer', 'Quantity', 'Socket'])
  })

  it('has no row when nothing is empty but the required', async () => {
    await open(
      { [LAMP]: thing({ model: 'Ranarp', serial_number: 'S-1', hidden_fields: [] }) },
      LAMP,
    )
    expect(toggle(card('Details'))).toBeNull()
    expect(text(card('Details'))).toContain('Socket tap to set')
  })

  it('opens folded on the next Thing the page shows', async () => {
    await open({ [LAMP]: thing(), [DESK]: thing({ id: DESK, name: 'Desk' }) }, LAMP)
    await press(toggle(card('Details')))
    expect(text(toggle(card('Details'))!)).toBe('Hide empty fields')
    await router.push(`/things/${DESK}`)
    await flushPromises()
    expect(text(document.body.querySelector('header')!)).toContain('Desk')
    // The next Thing opens in view mode; its edit mode starts with the fold closed.
    await editMode()
    expect(text(toggle(card('Details'))!)).toBe('2 empty fields')
  })
})

describe('the Purchase & warranty card', () => {
  it('with nothing recorded shows only its row', async () => {
    await open({ [LAMP]: thing() }, LAMP)
    const purchase = card('Purchase & warranty')
    expect(purchase.querySelectorAll('dl')).toHaveLength(0)
    expect(text(toggle(purchase)!)).toBe('4 empty fields')
    await press(toggle(purchase))
    expect(text(purchase)).toMatch(
      /Bought tap to set Price tap to set Shop tap to set Warranty tap to set/,
    )
  })

  it('keeps a required empty field out of the fold', async () => {
    const receipt = field('Receipt', null, { required: true })
    await open(
      {
        [LAMP]: thing({
          price: '25.00',
          currency: 'EUR',
          builtin_fields: { details: [], purchase: [receipt] },
        }),
      },
      LAMP,
    )
    const purchase = card('Purchase & warranty')
    expect(text(purchase.querySelector('dl')!)).toMatch(/^Price €25 Receipt required tap to set$/)
    // Named by its field, like the folded ones.
    expect(purchase.querySelector('button[aria-label="Receipt: tap to set"]')).not.toBeNull()
    expect(text(toggle(purchase)!)).toBe('3 empty fields')
  })
})

describe('a class card', () => {
  const block = (fields: ReturnType<typeof field>[]) => ({
    id: 'c-lamp',
    name: 'Light',
    description: '',
    fields,
  })

  it('folds the empty values and the empty slots, never a required one', async () => {
    const lamp = thing({
      applied_classes: [
        block([
          field('Wattage', '9 W'),
          field('Colour', null, { required: true, missing: true }),
          field('Dimmable', null),
          quietSlot,
        ]),
      ],
    })
    await open({ [LAMP]: lamp }, LAMP)
    const light = card('Light')
    expect(tiles(light)).toEqual(['Wattage', 'Colour'])
    expect(text(toggle(light)!)).toBe('2 empty fields')
    await press(toggle(light))
    expect(text(light)).toContain('Dimmable tap to set')
    expect(text(light)).toContain('Bulb tap to add')
  })

  it('with every field empty shows only its row', async () => {
    await open({ [LAMP]: thing({ applied_classes: [block([field('Dimmable', null)])] }) }, LAMP)
    const light = card('Light')
    expect(light.querySelector('.t-specs')).toBeNull()
    expect(text(toggle(light)!)).toBe('1 empty field')
  })
})
