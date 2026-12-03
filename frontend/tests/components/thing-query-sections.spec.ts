// Details and Purchase & warranty in the search box: their fields, built-in
// and added, are suggested after details. and purchase.; price, bought and
// warranty are keys; a term or sort about a built-in field is the same key
// however it is written (docs/reference/query-language.md).
import { describe, expect, it } from 'vitest'
import {
  builtinSections,
  querySorts,
  suggestions,
  withDefaultSearch,
} from '../../src/lib/thingQuery'

const vocabulary = {
  classes: [{ name: 'Server', fields: [{ name: 'Motherboard', type: 'text' }] }],
  tags: [],
  places: [],
  sections: builtinSections([
    { key: 'details', custom_fields: [{ name: 'Firmware', type: 'text' }] },
    { key: 'purchase', custom_fields: [{ name: 'Order no', type: 'number' }] },
  ]),
}

function offered(withCaret: string, words = vocabulary) {
  const caret = withCaret.indexOf('‸')
  const text = withCaret.replace('‸', '')
  return suggestions(text, caret, words, 20).map(
    (item) => `${item.text.slice(0, item.caret)}‸${item.text.slice(item.caret)}`,
  )
}

describe('the built-in classes in suggestions', () => {
  it('offers details. and purchase. where a word starts, and price, bought and warranty', () => {
    expect(offered('det‸')).toEqual(['details.‸'])
    expect(offered('pur‸')).toEqual(['purchase.‸'])
    expect(offered('pri‸')).toEqual(['price:‸', 'sum(price)‸'])
    expect(offered('bo‸')).toEqual(['bought:‸'])
    expect(offered('war‸')).toEqual(['warranty:‸'])
  })

  it('offers their own fields, then those the workspace added, numbers and dates without :', () => {
    expect(offered('details.‸')).toEqual([
      'details.quantity‸',
      'details.manufacturer:‸',
      'details.model:‸',
      'details.serial_number:‸',
      'details.firmware:‸',
    ])
    expect(offered('purchase.‸')).toEqual([
      'purchase.bought_on‸',
      'purchase.warranty_until‸',
      'purchase.shop:‸',
      'purchase.link:‸',
      'purchase.price‸',
      'purchase.currency:‸',
      'purchase.order_no‸',
    ])
    expect(offered('details.manufacturer:‸')).toEqual([
      'details.manufacturer:* ‸',
      'details.manufacturer:any ‸',
    ])
  })

  it('offers the added fields to sort: by', () => {
    expect(offered('sort:purchase.‸')).toEqual([
      'sort:purchase.order_no‸',
      'sort:sum(purchase.order_no)‸',
    ])
    expect(offered('sort:purchase.price‸')).toEqual([
      'sort:purchase.price:desc ‸',
      'sort:purchase.price:asc ‸',
    ])
  })
})

describe('ranges and currencies in suggestions', () => {
  it('name a range and a currency where price, bought and a number or date field are offered', () => {
    const detail = (text: string, label: string) =>
      suggestions(text, text.length, vocabulary, 20).find((item) => item.label === label)?.detail
    expect(detail('pri', 'price:')).toContain('price:100..500')
    expect(detail('pri', 'price:')).toContain('price>1000eur')
    expect(detail('bou', 'bought:')).toContain('bought:2025-01..2025-06')
    expect(detail('purchase.', 'purchase.order_no')).toContain('a..b')
    expect(detail('purchase.', 'purchase.bought_on')).toContain('a..b')
    expect(detail('purchase.', 'purchase.bought_on')).toContain(':* filled')
  })
})

describe('one key however it is written', () => {
  it('lets details.manufacturer and purchase.price replace the default search terms on them', () => {
    expect(withDefaultSearch('maker:asus price>5 status:owned', 'details.manufacturer:amd')).toBe(
      'price>5 status:owned details.manufacturer:amd',
    )
    expect(withDefaultSearch('maker:asus price>5', 'purchase.price:any')).toBe(
      'maker:asus purchase.price:any',
    )
    expect(withDefaultSearch('bought:2025', 'purchase.bought_on>2024')).toBe(
      'purchase.bought_on>2024',
    )
    expect(withDefaultSearch('details.firmware:1', 'maker:amd')).toBe(
      'details.firmware:1 maker:amd',
    )
  })

  it('keeps a field added under a short name its own key', () => {
    const mine = {
      ...vocabulary,
      sections: builtinSections([
        { key: 'purchase', custom_fields: [{ name: 'Vendor', type: 'text' }] },
      ]),
    }
    expect(withDefaultSearch('purchase.vendor:kabel', 'purchase.shop:any', mine)).toBe(
      'purchase.vendor:kabel purchase.shop:any',
    )
    // Without it `vendor` is the shop.
    expect(withDefaultSearch('purchase.vendor:kabel', 'purchase.shop:any')).toBe(
      'purchase.shop:any',
    )
  })

  it('reads a sort by a built-in field as the Sort menu names it', () => {
    expect(querySorts('sort:purchase.price:desc sort:details.manufacturer')).toEqual([
      { key: 'price', direction: 'desc' },
      { key: 'maker', direction: 'asc' },
    ])
    expect(querySorts('sort:Purchase.Warranty sort:details.firmware')).toEqual([
      { key: 'warranty', direction: 'asc' },
      { key: 'details.firmware', direction: 'asc' },
    ])
  })
})

describe('shop: as maker: is', () => {
  it('is offered as a key, with :any after it as maker: is, and to sort by', () => {
    expect(offered('sho‸')).toEqual(['shop:‸'])
    expect(offered('shop:‸')).toEqual(['shop:any ‸'])
    expect(offered('sort:sho‸')).toEqual(['sort:shop‸'])
  })

  it('is one key with purchase.shop, in the default search and in a sort', () => {
    expect(withDefaultSearch('shop:ikea status:owned', 'purchase.shop:aliexpress')).toBe(
      'status:owned purchase.shop:aliexpress',
    )
    expect(withDefaultSearch('purchase.shop:ikea status:owned', 'shop:any')).toBe(
      'status:owned shop:any',
    )
    expect(querySorts('sort:purchase.shop:desc sort:Shop')).toEqual([
      { key: 'shop', direction: 'desc' },
      { key: 'shop', direction: 'asc' },
    ])
  })
})

describe('the other built-in fields as keys', () => {
  it('offers qty, quantity, added, link, currency, notes and asset as keys, and sort:asset', () => {
    expect(offered('qt‸')).toEqual(['qty:‸', 'sum(qty)‸'])
    expect(offered('quan‸')).toEqual(['quantity:‸'])
    expect(offered('add‸')).toEqual(['added:‸'])
    expect(offered('lin‸')).toEqual(['link:‸'])
    expect(offered('curr‸')).toEqual(['currency:‸'])
    expect(offered('not‸')).toEqual(['notes:‸'])
    expect(offered('ass‸')).toEqual(['asset:‸'])
    expect(offered('asset:‸')).toEqual(['asset:any ‸'])
    expect(offered('sort:ass‸')).toEqual(['sort:asset‸'])
    expect(offered('sort:qty‸')).toEqual(['sort:qty:desc ‸', 'sort:qty:asc ‸'])
  })

  it('makes each one key with its section name, and qty one with quantity', () => {
    expect(withDefaultSearch('qty>1 status:owned', 'details.quantity=1')).toBe(
      'status:owned details.quantity=1',
    )
    expect(withDefaultSearch('quantity>1 status:owned', 'qty:any')).toBe('status:owned qty:any')
    expect(withDefaultSearch('purchase.link:ikea', 'link:any')).toBe('link:any')
    expect(withDefaultSearch('currency:eur', 'purchase.currency=usd')).toBe('purchase.currency=usd')
    expect(withDefaultSearch('added:2026 asset:*', 'added:any')).toBe('asset:* added:any')
    expect(querySorts('sort:qty:desc sort:details.quantity sort:asset')).toEqual([
      { key: 'quantity', direction: 'desc' },
      { key: 'quantity', direction: 'asc' },
      { key: 'asset', direction: 'asc' },
    ])
  })
})
