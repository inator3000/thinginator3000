// Details and Purchase & warranty in the search box: their fields, built-in
// and added, are suggested after details. and purchase.; price, bought and
// warranty are keys; a term or sort about a built-in field is the same key
// however it is written (docs/thing-query.md).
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
    expect(offered('pri‸')).toEqual(['price:‸'])
    expect(offered('bo‸')).toEqual(['bought:‸'])
    expect(offered('war‸')).toEqual(['warranty:‸'])
  })

  it('offers their own fields, then those the workspace added, numbers and dates without :', () => {
    expect(offered('details.‸')).toEqual([
      'details.manufacturer:‸',
      'details.model:‸',
      'details.serial_number:‸',
      'details.quantity‸',
      'details.firmware:‸',
    ])
    expect(offered('purchase.‸')).toEqual([
      'purchase.bought_on‸',
      'purchase.price‸',
      'purchase.currency:‸',
      'purchase.shop:‸',
      'purchase.link:‸',
      'purchase.warranty_until‸',
      'purchase.order_no‸',
    ])
    expect(offered('details.manufacturer:‸')).toEqual([
      'details.manufacturer:* ‸',
      'details.manufacturer:any ‸',
    ])
  })

  it('offers a class of ones own called Details with its fields first', () => {
    const mine = {
      ...vocabulary,
      classes: [
        {
          name: 'Details',
          fields: [
            { name: 'Model', type: 'text' },
            { name: 'Grade', type: 'text' },
          ],
        },
      ],
    }
    expect(offered('det‸', mine)).toEqual(['details.‸'])
    expect(offered('details.‸', mine).slice(0, 4)).toEqual([
      'details.model:‸',
      'details.grade:‸',
      'details.manufacturer:‸',
      'details.serial_number:‸',
    ])
  })

  it('offers the added fields to sort: by', () => {
    expect(offered('sort:purchase.‸')).toEqual(['sort:purchase.order_no‸'])
    expect(offered('sort:purchase.price‸')).toEqual([
      'sort:purchase.price:desc ‸',
      'sort:purchase.price:asc ‸',
    ])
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

  it('keeps a field of ones own class Details, or one added under a short name, its own key', () => {
    const mine = {
      ...vocabulary,
      classes: [{ name: 'Details', fields: [{ name: 'Model', type: 'text' }] }],
      sections: builtinSections([
        { key: 'purchase', custom_fields: [{ name: 'Vendor', type: 'text' }] },
      ]),
    }
    expect(withDefaultSearch('details.model:x1', 'model:any', mine)).toBe(
      'details.model:x1 model:any',
    )
    expect(withDefaultSearch('details.manufacturer:amd', 'maker:any', mine)).toBe('maker:any')
    expect(withDefaultSearch('purchase.vendor:kabel', 'purchase.shop:any', mine)).toBe(
      'purchase.vendor:kabel purchase.shop:any',
    )
    // A sort by it is the class's field, not the built-in column.
    expect(querySorts('sort:details.model:desc', mine)).toEqual([
      { key: 'details.model', direction: 'desc' },
    ])
    expect(querySorts('sort:details.model')).toEqual([{ key: 'model', direction: 'asc' }])
    // Without them it is the built-in field.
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
