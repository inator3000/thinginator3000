// A tile says how many there are as a "×N" chip on its frame, whatever the
// list is sorted by and whether or not the Thing has a price (Misaka: the ×2
// used to show only in place of a price, so most sorts hid it). One of a
// Thing says nothing. The line under the name keeps what the sort shows.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingSummary } from '../../src/api/contracts'
import ThingTile from '../../src/components/ThingTile.vue'
import { sortFigure } from '../../src/lib/view'

// Every way the Things list sorts.
const SORTS = ['name', 'added', 'price', 'warranty'] as const

const summary = (extra: Partial<ThingSummary> = {}): ThingSummary =>
  ({
    id: '019f0000-0000-7000-8000-0000000000f1',
    parent_id: '019f0000-0000-7000-8000-0000000000f0',
    name: 'Lanberg Rackowa szafa',
    asset_id: null,
    asset_label: '000-285',
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: 'Lanberg',
    model: null,
    purchased_at: null,
    price: null,
    currency: null,
    warranty_until: '2027-03-01',
    tags: [],
    path: [{ id: '019f0000-0000-7000-8000-0000000000f0', name: 'Rack', is_place: true }],
    children_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    ...extra,
  }) as unknown as ThingSummary

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

function tile(thing: ThingSummary, props: Record<string, unknown> = {}) {
  wrapper?.unmount()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(() => h(ThingTile, { thing, ...props }), { global: { plugins: [router] } })
  const root = wrapper.element.parentElement ?? wrapper.element
  return {
    frame: root.querySelector('.t-tile__art')!.textContent ?? '',
    body: root.querySelector('.t-tile__body')!.textContent ?? '',
  }
}

describe("a tile's quantity", () => {
  it('says nothing for one of a Thing', () => {
    for (const price of [null, '329.00']) {
      const { frame, body } = tile(summary({ quantity: 1, price, currency: 'EUR' }))
      expect(frame).not.toContain('×')
      expect(body).not.toContain('×')
    }
  })

  for (const field of SORTS)
    for (const price of [null, '2.10'])
      it(`shows ×12 on the frame, sorted by ${field}, ${price ? 'with' : 'without'} a price`, () => {
        const thing = summary({ quantity: 12, price, currency: price && 'EUR' })
        const figure = sortFigure(field, thing)
        const { frame, body } = tile(thing, { figure })
        expect(frame).toContain('×12')
        // Said once, on the frame, and not again under the name.
        expect(body).not.toContain('×')
        // The line under the name still shows what the sort is by.
        if (figure) expect(body).toContain(figure)
      })

  it('keeps the price total under the name when sorted by price', () => {
    const thing = summary({ quantity: 3, price: '420.00', currency: 'UAH' })
    const { frame, body } = tile(thing, { figure: sortFigure('price', thing) })
    expect(frame).toContain('×3')
    expect(body).toContain('₴1,260')
  })

  it('leaves the line under the name to where it lives once ×N is on the frame', () => {
    const bare = { quantity: 2, manufacturer: null }
    const placed = tile(summary(bare))
    expect(placed.frame).toContain('×2')
    expect(placed.body).toContain('Rack')
    // A Thing with no place has no line to say so: "Top level" said nothing.
    const top = tile(summary({ ...bare, parent_id: null, path: [] }))
    expect(top.frame).toContain('×2')
    expect(top.body).toBe('Lanberg Rackowa szafa')
  })

  it('says Out of stock on the frame for none left', () => {
    const { frame, body } = tile(summary({ quantity: 0, price: '2.10', currency: 'EUR' }))
    expect(frame).toContain('Out of stock')
    expect(body).not.toContain('Out of stock')
  })

  it('sits beside a status and an asset ID on the frame', () => {
    const { frame } = tile(summary({ quantity: 2, status: 'wanted' }))
    expect(frame).toContain('Wanted')
    expect(frame).toContain('×2')
    expect(frame).toContain('000-285')
  })
})
