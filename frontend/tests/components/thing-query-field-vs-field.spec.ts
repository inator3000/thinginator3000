// One field against another in the search box (docs/reference/query-language.md, "One field
// against another"): after < <= > >= a value written as a field is coloured as
// a key, and typing one offers the fields of the same type.
import { describe, expect, it } from 'vitest'
import { highlightTokens, suggestions } from '../../src/lib/thingQuery'

function colours(text: string): string[] {
  return highlightTokens(text)
    .filter((token) => token.kind !== 'space')
    .map((token) => `${token.kind}:${text.slice(token.start, token.end)}`)
}

const vocabulary = {
  classes: [
    {
      name: 'Consumable',
      fields: [
        { name: 'Keep', type: 'number' },
        { name: 'Restock by', type: 'date' },
        { name: 'Shop note', type: 'text' },
      ],
    },
  ],
  tags: [],
  places: [],
}

function offered(withCaret: string): string[] {
  const caret = withCaret.indexOf('‸')
  const text = withCaret.replace('‸', '')
  return suggestions(text, caret, vocabulary).map(
    (item) => `${item.text.slice(0, item.caret)}‸${item.text.slice(item.caret)}`,
  )
}

describe('a field as the value, in colour', () => {
  it('colours a field after an ordering comparison as a key', () => {
    expect(colours('quantity<consumable.keep')).toEqual([
      'key:quantity',
      'op:<',
      'key:consumable',
      'dot:.',
      'key:keep',
    ])
    expect(colours('bought>=warranty')).toEqual(['key:bought', 'op:>=', 'key:warranty'])
  })

  it('keeps a value a value where the server reads one', () => {
    // After : = != the value is as written.
    expect(colours('notes:consumable.keep')).toEqual(['key:notes', 'op::', 'value:consumable.keep'])
    // A word that is no field, a date, an amount in a currency.
    expect(colours('warranty<today')).toEqual(['key:warranty', 'op:<', 'value:today'])
    expect(colours('price<1000eur')).toEqual(['key:price', 'op:<', 'value:1000eur'])
    expect(colours('quantity<3')).toEqual(['key:quantity', 'op:<', 'value:3'])
  })
})

describe('a field as the value, offered', () => {
  it('offers the fields of the same type once a letter is typed', () => {
    expect(offered('quantity<co‸')).toEqual(['quantity<consumable.keep ‸'])
    expect(offered('consumable.keep>q‸')).toEqual(['consumable.keep>quantity ‸'])
    expect(offered('warranty<consumable.r‸')).toEqual(['warranty<consumable.restock_by ‸'])
    expect(offered('consumable.restock_by>=b‸')).toEqual(['consumable.restock_by>=bought ‸'])
  })

  it('offers nothing for a number being typed, or after a text field', () => {
    expect(offered('quantity<3‸')).toEqual([])
    expect(offered('maker<co‸')).toEqual([])
    // A date's own words are typed as they are.
    expect(offered('warranty<to‸')).toEqual([])
  })
})
