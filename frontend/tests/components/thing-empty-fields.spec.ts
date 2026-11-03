// Empty fields on the Thing page: in edit mode every card shows them right
// away as a "tap to set" (a required one marked), after the filled ones; in
// view mode none of them show.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const LAMP = '019f0000-0000-7000-8000-0000000000d1'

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

const modeSwitch = () =>
  document.body.querySelector<HTMLElement>('[role="switch"][aria-label="Edit mode"]')!

async function setEdit(on: boolean) {
  if ((modeSwitch().getAttribute('aria-checked') === 'true') !== on) {
    modeSwitch().click()
    await flushPromises()
  }
}

async function open(lamp: ReturnType<typeof thing>, edit = true) {
  api.getThing.mockResolvedValue(lamp)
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
  await router.push(`/things/${LAMP}`)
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
  await setEdit(edit)
}

/** A card of the page by its title, if it shows. */
function card(title: string): HTMLElement | undefined {
  return [...document.body.querySelectorAll<HTMLElement>('.ik-card')].find(
    (node) => node.querySelector('.ik-card__title')?.textContent?.trim() === title,
  )
}
/** The node's text, a space between its pieces as a reader sees them. */
function text(node: Element): string {
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT)
  const parts: string[] = []
  while (walker.nextNode()) parts.push(walker.currentNode.textContent?.trim() ?? '')
  return parts.filter(Boolean).join(' ').replace(/\s+/g, ' ')
}
const tiles = (node: Element) =>
  [...node.querySelectorAll('.t-spec__label')].map((label) => label.textContent?.trim())
/** The tiles that say "required" in their own text, by label. */
const required = (node: Element) =>
  [...node.querySelectorAll('.t-spec')]
    .filter((tile) => /\brequired\b/.test(text(tile)))
    .map((tile) => tile.querySelector('.t-spec__label')?.textContent?.trim())

describe('the Details card', () => {
  it('shows every field in edit mode: the filled, the required empty, then the rest', async () => {
    await open(thing())
    const details = card('Details')!
    expect(tiles(details)).toEqual(['Manufacturer', 'Quantity', 'Socket', 'Model', 'Serial number'])
    expect(required(details)).toEqual(['Socket'])
    expect(
      details.querySelector('button[aria-label="Socket: required, tap to set"]'),
    ).not.toBeNull()
    expect(details.querySelector('button[aria-label="Model: tap to set"]')).not.toBeNull()
    expect(text(details)).not.toContain('empty field')
  })

  it('shows only the filled fields in view mode', async () => {
    await open(thing(), false)
    expect(tiles(card('Details')!)).toEqual(['Manufacturer', 'Quantity'])
    expect(text(card('Details')!)).not.toContain('tap to set')
  })

  it('keeps the fields in place when the mode switches', async () => {
    await open(thing())
    await setEdit(false)
    expect(tiles(card('Details')!)).toEqual(['Manufacturer', 'Quantity'])
    await setEdit(true)
    expect(tiles(card('Details')!)).toHaveLength(5)
  })
})

describe('the Purchase & warranty card', () => {
  it('with nothing recorded lists every field as a tap to set in edit mode', async () => {
    await open(thing())
    const purchase = card('Purchase & warranty')!
    expect(text(purchase)).toMatch(
      /Bought tap to set Price tap to set Shop tap to set Warranty tap to set/,
    )
    expect(purchase.querySelector('button[aria-label="Shop: tap to set"]')).not.toBeNull()
  })

  it('marks a required empty field and lists it before the other empty ones', async () => {
    const receipt = field('Receipt', null, { required: true })
    await open(
      thing({
        price: '25.00',
        currency: 'EUR',
        builtin_fields: { details: [], purchase: [receipt] },
      }),
    )
    const purchase = card('Purchase & warranty')!
    expect(text(purchase.querySelector('dl')!)).toMatch(
      /^Price €25 Receipt required tap to set Bought tap to set Shop tap to set Warranty tap to set$/,
    )
  })

  it('does not show in view mode with nothing recorded', async () => {
    await open(thing(), false)
    expect(card('Purchase & warranty')).toBeUndefined()
  })
})

describe('a class card', () => {
  const block = (fields: ReturnType<typeof field>[]) => ({
    id: 'c-lamp',
    name: 'Light',
    description: '',
    fields,
  })

  it('shows the empty values and the empty slots in edit mode, the required marked', async () => {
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
    await open(lamp)
    const light = card('Light')!
    expect(tiles(light)).toEqual(['Wattage', 'Colour', 'Dimmable', 'Bulb'])
    expect(required(light)).toEqual(['Colour'])
    expect(light.querySelector('button[aria-label="Colour: required, tap to set"]')).not.toBeNull()
    expect(text(light)).toContain('Dimmable tap to set')
    expect(text(light)).toContain('Bulb tap to add')
    expect(text(light)).not.toContain('empty field')
  })

  it('shows only the recorded values in view mode', async () => {
    const lamp = thing({
      applied_classes: [block([field('Wattage', '9 W'), field('Dimmable', null), quietSlot])],
    })
    await open(lamp, false)
    expect(tiles(card('Light')!)).toEqual(['Wattage'])
  })
})
