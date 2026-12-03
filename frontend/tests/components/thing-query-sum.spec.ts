// `sum(...)` in the browser: the name the search shows for what a Thing and
// everything inside it add up to (docs/reference/query-language.md); `total(...)` is the
// same key and keeps working. Its colours, what the search box offers for it
// (after `sort:` and where fields are offered), a sort by it read and written,
// and the "Price (sum)" column, saved lists and links with `total(...)` included.
import { describe, expect, it } from 'vitest'
import type { ThingList } from '../../src/api/contracts'
import { showsList, stateOf } from '../../src/lib/lists'
import {
  highlightTokens,
  keysAbout,
  querySorts,
  suggestions,
  withDefaultSearch,
  withQuerySort,
} from '../../src/lib/thingQuery'
import {
  classFieldColumns,
  pickerOptions,
  sortColumns,
  sortLine,
  tableColumns,
} from '../../src/lib/thingTable'
import { SEARCH } from './lists-support'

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

function offers(withCaret: string) {
  const caret = withCaret.indexOf('‸')
  const text = withCaret.replace('‸', '')
  return suggestions(text, caret, vocabulary).map((item) => ({
    at: `${item.text.slice(0, item.caret)}‸${item.text.slice(item.caret)}`,
    label: item.label,
    detail: item.detail,
  }))
}
const offered = (withCaret: string) => offers(withCaret).map((one) => one.at)

describe('sum( ) in colour', () => {
  it('colours sum(field) as one key, as total(field)', () => {
    expect(colours('sum(price)>1000eur')).toEqual(['key:sum(price)', 'op:>', 'value:1000eur'])
    expect(colours('!sum(price)')).toEqual(['op:!', 'key:sum(price)'])
    expect(colours('-SUM(server.ram):64..128')).toEqual([
      'logic:-',
      'key:SUM(server.ram)',
      'op::',
      'value:64..128',
    ])
    expect(colours('sort:sum(server.ram):desc')).toEqual([
      'key:sort',
      'op::',
      'key:sum(server.ram)',
      'op::',
      'value:desc',
    ])
  })

  it('leaves the word sum and a group as they were', () => {
    expect(colours('sum(ram OR cpu)')).toEqual([
      'text:sum',
      'logic:(',
      'text:ram',
      'logic:OR',
      'text:cpu',
      'logic:)',
    ])
  })
})

describe('what the search box offers for sum( )', () => {
  it('offers sum( among the keys, then price, qty and the number fields, closed', () => {
    expect(offered('su‸')).toContain('sum(‸')
    expect(offered('sum(‸')).toEqual(['sum(price)‸', 'sum(qty)‸', 'sum(server.ram)‸'])
    expect(offered('sum(se‸')).toEqual(['sum(server.ram)‸'])
    expect(offered('!sum(p‸')).toEqual(['!sum(price)‸'])
    // A total( ) as typed is completed as typed.
    expect(offered('total(se‸')).toEqual(['total(server.ram)‸'])
  })

  it('offers sum(price) right after price, hinted as everything inside', () => {
    const atSort = offers('sort:‸')
    const keys = atSort.map((one) => one.label)
    expect(keys.slice(keys.indexOf('price'), keys.indexOf('price') + 2)).toEqual([
      'price',
      'sum(price)',
    ])
    expect(atSort.find((one) => one.label === 'sum(price)')?.detail).toMatch(
      /^Price incl\. everything inside/,
    )
    expect(offered('sort:p‸')).toContain('sort:sum(price)‸')
  })

  it('offers the sum of every number field after sort:sum', () => {
    const sums = offers('sort:sum‸')
    expect(sums.map((one) => one.at)).toEqual([
      'sort:sum(price)‸',
      'sort:sum(qty)‸',
      'sort:sum(server.ram)‸',
    ])
    expect(sums.map((one) => one.detail)).toEqual([
      expect.stringMatching(/^Price incl\. everything inside/),
      expect.stringMatching(/^Quantity incl\. everything inside/),
      expect.stringMatching(/^Server · RAM incl\. everything inside/),
    ])
    expect(offered('sort:sum(price)‸')).toEqual(['sort:sum(price):desc ‸', 'sort:sum(price):asc ‸'])
  })

  it('offers sum( ) after sort: whatever letter the field starts with; total( ) only as typed', () => {
    const towers = {
      classes: [{ name: 'Tower', fields: [{ name: 'RAM', type: 'number' }] }],
      tags: [],
      places: [],
    }
    const at = (withCaret: string) => {
      const caret = withCaret.indexOf('‸')
      const text = withCaret.replace('‸', '')
      return suggestions(text, caret, towers).map((item) => item.label)
    }
    expect(at('sort:tow‸')).toEqual(['tower.ram', 'sum(tower.ram)'])
    expect(at('sort:t‸').filter((label) => label.includes('('))).toEqual(['sum(tower.ram)'])
    expect(at('sort:to‸').filter((label) => label.includes('('))).toEqual(['sum(tower.ram)'])
    expect(at('sort:tot‸')).toEqual(['total(price)', 'total(qty)', 'total(tower.ram)'])
    expect(at('sort:total(p‸')).toEqual(['total(price)'])
    expect(at('sort:total(tow‸')).toEqual(['total(tower.ram)'])
  })

  it('offers sum(price) where the price key is offered', () => {
    const found = offers('pri‸')
    expect(found.map((one) => one.at)).toEqual(['price:‸', 'sum(price)‸'])
    expect(found[1]?.detail).toMatch(/^Price incl\. everything inside/)
  })
})

describe('sum( ) as a sort and a key', () => {
  it('reads a sort by sum or by total as the one sort by sum, and writes sum', () => {
    expect(querySorts('class:server sort:SUM(Server.RAM):desc')).toEqual([
      { key: 'sum(server.ram)', direction: 'desc' },
    ])
    expect(querySorts('sort:total(price):desc')).toEqual([{ key: 'sum(price)', direction: 'desc' }])
    expect(withQuerySort('class:server', 'sum(price)', 'desc')).toBe(
      'class:server sort:sum(price):desc',
    )
  })

  it('is one key with total( ): a typed sum( ) takes the place of the default’s total( )', () => {
    expect([...keysAbout('sum(price)>5 total(price):any price>1')]).toEqual(['sum(price)', 'price'])
    expect(withDefaultSearch('status:owned total(price)>1', 'sum(price)>5')).toBe(
      'status:owned sum(price)>5',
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

describe('the table’s sum columns', () => {
  it('offers Price (sum) right after Price', () => {
    const options = pickerOptions(fields, [])
    const at = options.findIndex((one) => one.key === 'price')
    expect(options.slice(at, at + 2).map((one) => [one.key, one.label])).toEqual([
      ['price', 'Price'],
      ['sum(price)', 'Price (sum)'],
    ])
  })

  it('heads a sum short: Price (sum), RAM (sum), however the key was written', () => {
    const labels = tableColumns(
      ['name', 'sum(price)', 'total(server.ram)', 'sum(qty)'],
      fields,
    ).map((one) => one.label)
    expect(labels).toEqual(['Name', 'Price (sum)', 'RAM (sum)', 'Qty (sum)'])
    expect(sortLine(thing({ 'sum(server.ram)': '128' }), 'sum(server.ram)', fields)).toBe(
      'RAM (sum) · 128 GB',
    )
  })

  it('a sort by sum brings its column once', () => {
    expect(sortColumns(['sum(price)', 'sum(server.ram)', 'sum(nope.x)'], fields, [])).toEqual([
      'sum(price)',
      'sum(server.ram)',
    ])
  })

  it('a list saved with total( ) columns opens with the sum columns and still reads as saved', () => {
    const saved = {
      ...SEARCH,
      view: 'table',
      columns: ['name', 'total(price)', 'TOTAL(server.ram)'],
    } as unknown as ThingList
    const state = stateOf(saved)
    expect(state.columns).toEqual(['name', 'sum(price)', 'sum(server.ram)'])
    expect(showsList(state, saved)).toBe(true)
  })
})
