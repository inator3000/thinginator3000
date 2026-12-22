// A Thing's purchases on its Purchase & warranty card: bought once, the card
// reads as it always has; bought two times or more, it lists each purchase
// with what it cost, the average price of one and the cheapest, per currency
// (two currencies are never averaged together). "Buy more" starts from the
// latest purchase: its vendor, link, price of one and currency, quantity 1,
// added to the quantity.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import type { Purchase, PurchaseList, Thing } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  purchases: vi.fn(),
  addPurchase: vi.fn(),
  documents: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingPurchaseCard from '../../src/components/ThingPurchaseCard.vue'
import { describeEvent } from '../../src/lib/thingEvents'
import {
  addBody,
  newPurchaseDraft,
  otherPriceText,
  type PurchaseDraft,
} from '../../src/lib/purchases'

const THING_ID = '019f0000-0000-7000-8000-0000000000a1'

function purchase(fields: Partial<Purchase>): Purchase {
  return {
    id: `019f0000-0000-7000-8000-00000000${Math.random().toString(16).slice(2, 6)}`,
    purchased_at: null,
    vendor: null,
    link: null,
    quantity: 1,
    total: null,
    unit_price: null,
    currency: null,
    receipt_file_id: null,
    receipt_name: null,
    created_at: '2026-11-30T10:00:00Z',
    ...fields,
  }
}

const latest = purchase({
  purchased_at: '2026-11-20',
  vendor: 'AliExpress',
  link: 'https://aliexpress.example/item/1',
  quantity: 5,
  total: '30.00',
  unit_price: '6.00',
  currency: 'EUR',
})
const first = purchase({
  purchased_at: '2026-09-01',
  vendor: 'M5Stack',
  quantity: 2,
  total: '16.00',
  unit_price: '8.00',
  currency: 'EUR',
})
const pounds = purchase({
  purchased_at: '2026-05-01',
  vendor: 'Pimoroni',
  quantity: 1,
  total: '9.00',
  unit_price: '9.00',
  currency: 'GBP',
})

const thing = {
  id: THING_ID,
  updated_at: '2026-11-30T10:00:00Z',
  purchased_at: '2026-11-20',
  price: '6.00',
  currency: 'EUR',
  vendor: 'AliExpress',
  link: 'https://aliexpress.example/item/1',
  warranty_until: null,
  quantity: 7,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
} as unknown as Thing

function listOf(items: Purchase[], stats: PurchaseList['stats'] = []): PurchaseList {
  return { items, stats }
}

beforeEach(() => {
  setActivePinia(createPinia())
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.settings.mockResolvedValue({ default_currency: 'EUR' })
})

afterEach(() => {
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

async function card() {
  const wrapper = mount(() => h(ThingPurchaseCard, { thing }), {
    attachTo: document.body,
    global: { plugins: [createPinia()] },
  })
  await flushPromises()
  return wrapper
}

describe('the Purchase & warranty card', () => {
  it('bought once, reads as it always has: no list of purchases', async () => {
    api.purchases.mockResolvedValue(listOf([latest]))
    const wrapper = await card()

    expect(api.purchases).toHaveBeenCalledWith(THING_ID)
    expect(wrapper.find('[aria-label="Purchases"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="purchase-stats"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('its fields cleared while a purchase stays, lists that purchase', async () => {
    api.purchases.mockResolvedValue(listOf([first]))
    const cleared = { ...thing, purchased_at: null, price: null, vendor: null, link: null }
    const wrapper = mount(() => h(ThingPurchaseCard, { thing: cleared as Thing }), {
      attachTo: document.body,
      global: { plugins: [createPinia()] },
    })
    await flushPromises()

    expect(wrapper.find('[aria-label="Purchases"]').text()).toContain('M5Stack')
    wrapper.unmount()
  })

  it('bought more times, lists each with its price and the stats per currency bought in twice', async () => {
    api.purchases.mockResolvedValue(
      listOf(
        [latest, first, pounds],
        [
          {
            currency: 'EUR',
            purchases: 2,
            average_unit_price: '6.29',
            cheapest: { purchase_id: latest.id, vendor: 'AliExpress', unit_price: '6.00' },
          },
          {
            currency: 'GBP',
            purchases: 1,
            average_unit_price: '9.00',
            cheapest: { purchase_id: pounds.id, vendor: 'Pimoroni', unit_price: '9.00' },
          },
        ],
      ),
    )
    const wrapper = await card()

    const rows = wrapper.find('[aria-label="Purchases"]').text().replace(/\s+/g, ' ')
    expect(rows).toContain('20 Nov 2026 · AliExpress')
    expect(rows).toContain('5 × €6 = €30')
    expect(rows).toContain('Pimoroni')
    const stats = wrapper.find('[data-test="purchase-stats"]').text().replace(/\s+/g, ' ')
    expect(stats).toContain('€6.29')
    expect(stats).toContain('AliExpress for €6')
    // Bought once in pounds: one price is no average.
    expect(stats).not.toContain('£')
    wrapper.unmount()
  })
})

describe('Buy more', () => {
  it('starts from the latest purchase: one of it, at its price of one, into the stock', () => {
    const draft = newPurchaseDraft(latest, 'UAH', new Date(2026, 10, 30, 12))

    expect(draft).toMatchObject({
      purchased_at: '2026-11-30',
      vendor: 'AliExpress',
      link: 'https://aliexpress.example/item/1',
      quantity: '1',
      price: '6.00',
      basis: 'unit',
      currency: 'EUR',
      add_to_stock: true,
    })
    // Never bought before: an empty form in the workspace's currency, still more of it.
    expect(newPurchaseDraft(null, 'UAH')).toMatchObject({
      vendor: '',
      price: '',
      currency: 'UAH',
      add_to_stock: true,
    })
  })

  it('saves the price as typed, the price of one or of them all', () => {
    const draft: PurchaseDraft = {
      ...newPurchaseDraft(latest, 'EUR'),
      quantity: '3',
      price: '10',
      basis: 'total',
    }
    expect(otherPriceText(draft)).toBe('€3.33 each')
    expect(addBody(draft)).toMatchObject({ quantity: 3, total: '10', currency: 'EUR' })
    expect(addBody(draft)).not.toHaveProperty('unit_price')

    const each = { ...draft, basis: 'unit' as const, price: '1,99' }
    expect(otherPriceText(each)).toBe('€5.97 in total')
    expect(addBody(each)).toMatchObject({ unit_price: '1.99', add_to_stock: true })
  })

  it('opens from the card with the latest purchase and adds it', async () => {
    api.purchases.mockResolvedValue(listOf([latest, first]))
    api.addPurchase.mockResolvedValue({ purchase: latest, thing_quantity: 8 })
    const wrapper = await card()

    await wrapper.find('[aria-label="Buy more"]').trigger('click')
    await flushPromises()
    const vendor = document.body.querySelector<HTMLInputElement>(
      'input[placeholder="Shop or seller"]',
    )
    expect(vendor?.value).toBe('AliExpress')
    const add = [...document.body.querySelectorAll('button')].find(
      (button) => button.textContent?.trim() === 'Add purchase',
    )
    add?.click()
    await flushPromises()

    expect(api.addPurchase).toHaveBeenCalledWith(
      THING_ID,
      expect.objectContaining({
        vendor: 'AliExpress',
        quantity: 1,
        unit_price: '6.00',
        currency: 'EUR',
        add_to_stock: true,
      }),
    )
    wrapper.unmount()
  })
})

describe('a purchase in History', () => {
  it('says what was bought and the quantity it added, in one entry', () => {
    expect(
      describeEvent({
        event_type: 'purchase_added',
        payload: {
          purchase: {
            purchased_at: '2026-11-20',
            vendor: 'AliExpress',
            quantity: 5,
            total: '30.00',
            currency: 'EUR',
          },
          quantity: { from: 2, to: 7 },
        },
      }),
    ).toEqual({
      kind: 'edited',
      title: 'Bought 5',
      meta: '20 Nov 2026 · AliExpress · €30 · quantity 2 → 7',
    })
  })

  it('names a purchase changed or removed', () => {
    const purchase = { vendor: 'M5Stack', quantity: 2, total: null, currency: null }
    expect(describeEvent({ event_type: 'purchase_removed', payload: { purchase } })).toEqual({
      kind: 'removed',
      title: 'Purchase removed',
      meta: 'M5Stack',
    })
    expect(
      describeEvent({ event_type: 'purchase_updated', payload: { purchase, changes: {} } }).title,
    ).toBe('Purchase changed')
  })

  it('says that a repair took out the pieces split off before', () => {
    const purchase = { quantity: 12, total: '120.00', currency: 'EUR' }
    const repaired = describeEvent({
      event_type: 'purchase_updated',
      payload: { purchase, changes: {}, reason: 'split_repair' },
    })
    expect(repaired.meta).toContain('without the pieces split off before')
  })
})
