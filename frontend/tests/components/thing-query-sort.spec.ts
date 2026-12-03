// `sort:` in the search language in the browser: its colours, what is offered
// after it, what the Sort menu reads of it, a default search's sort given way
// to, and a dynamic list saved sorted by a class field before `sort:` (docs/reference/query-language.md).
import { describe, expect, it } from 'vitest'
import type { ThingList } from '../../src/api/contracts'
import { listInput, showsList, stateOf } from '../../src/lib/lists'
import {
  highlightTokens,
  querySorts,
  suggestions,
  withDefaultSearch,
  withQuerySort,
  withQuerySorts,
  withQueryTerm,
} from '../../src/lib/thingQuery'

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
        { name: 'RAM', type: 'number' },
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

describe('sort: in colour', () => {
  it("colours a sort's class field as a key and its direction as a value", () => {
    expect(colours('sort:server.ram:desc')).toEqual([
      'key:sort',
      'op::',
      'key:server',
      'dot:.',
      'key:ram',
      'op::',
      'value:desc',
    ])
    expect(colours('sort:price')).toEqual(['key:sort', 'op::', 'key:price'])
    // Not a direction: the whole of it is the key the server will name as wrong.
    expect(colours('sort:price:up')).toEqual(['key:sort', 'op::', 'key:price:up'])
    // Another key's value with a colon in it stays one value.
    expect(colours('name:a:desc')).toEqual(['key:name', 'op::', 'value:a:desc'])
  })
})

describe('sort: suggestions', () => {
  it('offers sort: among the keys, then its keys and the fields that have a value', () => {
    expect(offered('so‸')).toEqual(['sort:‸'])
    expect(offered('sort:pr‸')).toEqual(['sort:price‸', 'sort:sum(price)‸'])
    expect(offered('sort:se‸')).toEqual([
      'sort:serial‸',
      'sort:server.ram‸',
      'sort:server.rack_unit‸',
      'sort:sum(server.ram)‸',
    ])
    // A slot has no value to sort by.
    expect(offered('sort:server.b‸')).toEqual([])
    expect(offered('sort:a‸')).toEqual(['sort:added‸', 'sort:asset‸', 'sort:any ‸'])
  })

  it('offers the directions once the key is whole, or after its colon', () => {
    expect(offered('sort:price‸')).toEqual(['sort:price:desc ‸', 'sort:price:asc ‸'])
    expect(offered('sort:server.ram:d‸')).toEqual(['sort:server.ram:desc ‸'])
    expect(offered('-sort:pr‸')).toEqual([])
  })
})

describe('the sort the search says', () => {
  it('reads the top-level sort: terms in order, each ascending unless it says :desc', () => {
    expect(querySorts('lamp sort:Server.RAM:desc sort:name')).toEqual([
      { key: 'server.ram', direction: 'desc' },
      { key: 'name', direction: 'asc' },
    ])
    expect(querySorts('sort:price:asc')).toEqual([{ key: 'price', direction: 'asc' }])
    expect(querySorts('lamp')).toEqual([])
  })

  it('lets go of the sorts before sort:any, and of none inside OR, ( ) or after -', () => {
    expect(querySorts('sort:price sort:any')).toEqual([])
    expect(querySorts('sort:any sort:name:desc')).toEqual([{ key: 'name', direction: 'desc' }])
    expect(querySorts('tag:a OR sort:price')).toEqual([])
    expect(querySorts('tag:b (tag:a sort:price)')).toEqual([])
    expect(querySorts('(tag:a) OR (sort:price)')).toEqual([])
    // Nor in a group that is the whole query: the server refuses it there too.
    expect(querySorts('((tag:a sort:price))')).toEqual([])
    expect(querySorts('-sort:price')).toEqual([])
  })

  it("replaces the search's sort with one, the rest as typed", () => {
    expect(withQuerySort('lamp sort:price sort:name', 'server.ram', 'desc')).toBe(
      'lamp sort:server.ram:desc',
    )
    expect(withQuerySort('', 'server.ram', 'asc')).toBe('sort:server.ram')
    expect(withQueryTerm('lamp sort:server.ram:desc', 'sort', null)).toBe('lamp')
  })

  it("writes the search's sorts where the first stood, the rest as typed", () => {
    const sorts = [
      { key: 'added', direction: 'desc' as const },
      { key: 'name', direction: 'asc' as const },
    ]
    expect(withQuerySorts('sort:price lamp sort:name:desc tag:a', sorts)).toBe(
      'sort:added:desc sort:name lamp tag:a',
    )
    expect(withQuerySorts('lamp', sorts)).toBe('lamp sort:added:desc sort:name')
    expect(withQuerySorts('lamp sort:any', sorts.slice(0, 1))).toBe('lamp sort:added:desc')
  })

  it("a typed sort takes the place of the default search's", () => {
    const base = 'status:owned sort:price:desc'
    expect(withDefaultSearch(base, 'sort:server.ram')).toBe('status:owned sort:server.ram')
    expect(withDefaultSearch(base, 'sort:any')).toBe('status:owned sort:any')
    expect(withDefaultSearch(base, 'lamp')).toBe('status:owned sort:price:desc lamp')
  })
})

describe('a dynamic list saved sorted by a class field', () => {
  const saved = {
    id: 'l1',
    kind: 'dynamic',
    item_count: null,
    name: 'Big servers',
    q: 'class:server',
    status: null,
    place_id: null,
    tag: null,
    view: 'table',
    columns: ['name', 'server.ram'],
    sort: 'field',
    sort_field: 'server.ram',
    direction: 'desc',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  } as ThingList

  it('reads as its search sorting by that field, the page sorted by that term', () => {
    const state = stateOf(saved)
    // Its view saved beside it is a layout: term in it too, last.
    expect(state).toMatchObject({
      q: 'class:server sort:server.ram:desc layout:table',
      sort: 'server.ram',
      direction: 'desc',
    })
    expect(showsList(state, saved)).toBe(true)
    // Saved again, the sort is in its search.
    expect(listInput('Big servers', state)).toMatchObject({
      q: 'class:server sort:server.ram:desc layout:table',
      view: 'table',
    })
  })

  it('a menu sort saved beside the search reads as a term in it too; names A to Z as none', () => {
    const priced = { ...saved, sort: 'price', sort_field: null, direction: 'desc' } as ThingList
    expect(stateOf(priced)).toMatchObject({
      q: 'class:server sort:price:desc layout:table',
      sort: 'price',
    })
    expect(showsList(stateOf(priced), priced)).toBe(true)
    const named = { ...saved, sort: 'name', sort_field: null, direction: 'asc' } as ThingList
    expect(stateOf(named)).toMatchObject({
      q: 'class:server layout:table',
      sort: 'name',
      direction: 'asc',
    })
  })

  it("keeps its search's own sort where it has one", () => {
    expect(stateOf({ ...saved, q: 'class:server sort:name' }).q).toBe(
      'class:server sort:name layout:table',
    )
  })

  it('a static list keeps its field sort: it has no search', () => {
    expect(stateOf({ ...saved, kind: 'static' })).toMatchObject({
      q: 'class:server',
      sort: 'server.ram',
      direction: 'desc',
    })
  })
})
