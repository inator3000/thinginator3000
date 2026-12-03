// `total(...)` in the browser, the other name of `sum(...)` (thing-query-sum.spec):
// what a Thing and everything inside it add up to (docs/reference/query-language.md). Its
// colours, what the search box offers for it, a sort by it read and written,
// and the table's "Price (sum)" column.
import { describe, expect, it } from 'vitest'
import { formatMoney } from '../../src/lib/currency'
import {
  highlightTokens,
  keysAbout,
  querySorts,
  suggestions,
  withDefaultSearch,
  withQuerySort,
} from '../../src/lib/thingQuery'
import {
  cellText,
  classFieldColumns,
  fieldColumns,
  pickerOptions,
  sortColumns,
  sortLine,
  tableColumns,
} from '../../src/lib/thingTable'

function colours(text: string): string[] {
  return highlightTokens(text)
    .filter((token) => token.kind !== 'space')
    .map((token) => `${token.kind}:${text.slice(token.start, token.end)}`)
}

const vocabulary = {
  classes: [
    {
      name: 'Server',
      fields: [
        { name: 'RAM', type: 'number', unit: 'GB' },
        { name: 'Rack unit', type: 'text' },
        { name: 'Bays', type: 'item' },
      ],
    },
  ],
  tags: [],
  places: [],
}

function offered(withCaret: string) {
  const caret = withCaret.indexOf('‸')
  const text = withCaret.replace('‸', '')
  return suggestions(text, caret, vocabulary).map(
    (item) => `${item.text.slice(0, item.caret)}‸${item.text.slice(item.caret)}`,
  )
}

describe('total( ) in colour', () => {
  it('colours total(field) as one key, its operator and its value', () => {
    expect(colours('total(price)>1000eur')).toEqual(['key:total(price)', 'op:>', 'value:1000eur'])
    expect(colours('-total(server.ram):64..128')).toEqual([
      'logic:-',
      'key:total(server.ram)',
      'op::',
      'value:64..128',
    ])
    expect(colours('!total(price)')).toEqual(['op:!', 'key:total(price)'])
    expect(colours('sort:total(server.ram):desc')).toEqual([
      'key:sort',
      'op::',
      'key:total(server.ram)',
      'op::',
      'value:desc',
    ])
  })

  it('leaves a word and a group as they were when no field stands alone inside', () => {
    expect(colours('total(ram OR cpu)')).toEqual([
      'text:total',
      'logic:(',
      'text:ram',
      'logic:OR',
      'text:cpu',
      'logic:)',
    ])
  })

  it('marks a total with nothing to compare as the mistake the server names', () => {
    expect(colours('total(price) nas')).toEqual(['error:total(price)', 'text:nas'])
  })
})

describe('total( ) offered', () => {
  it('offers total( among the keys, then price, qty and the number fields, closed', () => {
    expect(offered('tot‸')).toContain('total(‸')
    expect(offered('total(‸')).toEqual(['total(price)‸', 'total(qty)‸', 'total(server.ram)‸'])
    expect(offered('total(se‸')).toEqual(['total(server.ram)‸'])
    // A parenthesis already typed is not doubled.
    expect(offered('total(pr‸)')).toEqual(['total(price)‸'])
    expect(offered('!total(p‸')).toEqual(['!total(price)‸'])
  })

  it('offers the totals after sort:, and the directions once one is whole', () => {
    expect(offered('sort:tot‸')).toEqual([
      'sort:total(price)‸',
      'sort:total(qty)‸',
      'sort:total(server.ram)‸',
    ])
    expect(offered('sort:total(price)‸')).toEqual([
      'sort:total(price):desc ‸',
      'sort:total(price):asc ‸',
    ])
  })
})

describe('total( ) as a sort and a key', () => {
  it('reads and writes a sort by a total', () => {
    expect(querySorts('class:server sort:total(Server.RAM):desc')).toEqual([
      { key: 'sum(server.ram)', direction: 'desc' },
    ])
    expect(withQuerySort('class:server', 'total(price)', 'desc')).toBe(
      'class:server sort:total(price):desc',
    )
  })

  it('is a key of its own: a typed total( ) leaves the default search’s price term in place', () => {
    expect([...keysAbout('total(price)>5 price>1')]).toEqual(['sum(price)', 'price'])
    expect(withDefaultSearch('status:owned price>1', 'total(price)>5')).toBe(
      'status:owned price>1 total(price)>5',
    )
  })
})

const fields = classFieldColumns([
  {
    id: 'c1',
    name: 'Server',
    fields: [{ id: 'f1', name: 'RAM', type: 'number', unit: 'GB', required: false }],
  },
] as never)

const thing = (values: Record<string, string | null>) =>
  ({
    name: 'Rack',
    price: '100.00',
    currency: 'EUR',
    quantity: 1,
    hidden_fields: [],
    fields: values,
  }) as never

describe('the table’s total columns', () => {
  it('offers Price (sum) right after Price, and asks the server for its values', () => {
    const keys = pickerOptions(fields, []).map((one) => one.key)
    expect(keys.slice(keys.indexOf('price'), keys.indexOf('price') + 2)).toEqual([
      'price',
      'sum(price)',
    ])
    expect(fieldColumns(['name', 'total(price)', 'total(server.ram)', 'price'])).toEqual([
      'total(price)',
      'total(server.ram)',
    ])
  })

  it('heads a total with its field and sorts it from the largest first', () => {
    const [, price, ram] = tableColumns(['name', 'total(price)', 'total(server.ram)'], fields)
    expect(price).toMatchObject({
      label: 'Price (sum)',
      align: 'end',
      firstDirection: 'desc',
    })
    expect(ram).toMatchObject({ label: 'RAM (sum)', align: 'end', firstDirection: 'desc' })
  })

  it('shows each currency as money, never added together, and a number with its unit', () => {
    const rack = thing({
      'total(price)': '1760.00 EUR + 30.50 USD',
      'total(server.ram)': '128',
    })
    expect(cellText(rack, 'total(price)', fields)).toBe(
      `${formatMoney('1760', 'EUR')} + ${formatMoney('30.5', 'USD')}`,
    )
    expect(cellText(rack, 'total(price)', fields)).toContain(' + ')
    expect(cellText(rack, 'total(server.ram)', fields)).toBe('128 GB')
    expect(cellText(thing({ 'total(price)': null }), 'total(price)', fields)).toBeNull()
  })

  it('a sort by a total brings its column and its line', () => {
    expect(sortColumns(['total(price)', 'total(server.ram)', 'total(nope.x)'], fields, [])).toEqual(
      ['total(price)', 'total(server.ram)'],
    )
    expect(sortLine(thing({ 'total(server.ram)': '128' }), 'total(server.ram)', fields)).toBe(
      'RAM (sum) · 128 GB',
    )
  })
})
