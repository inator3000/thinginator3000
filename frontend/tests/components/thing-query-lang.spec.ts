// The search language in the browser: how a query is coloured, what is
// suggested at the caret, the server's span in a string with emoji, and the
// class selector's view of the query (docs/thing-query.md).
import { describe, expect, it } from 'vitest'
import {
  codePointIndex,
  defaultFilters,
  queryClass,
  queryLayout,
  queryPlaces,
  queryTerm,
  queryProblem,
  suggestions,
  tokenize,
  withDefaultSearch,
  withQueryAny,
  withQueryClass,
  withQueryLayout,
  withQueryPlaces,
  withQueryTerm,
  withoutLayout,
  withPlacesOnly,
  withQuerySorts,
} from '../../src/lib/thingQuery'
import { withQueryRange } from '../../src/lib/queryFilters'

/** The query's pieces as `kind:text`, spaces left out. */
function colours(text: string): string[] {
  return tokenize(text)
    .filter((token) => token.kind !== 'space')
    .map((token) => `${token.kind}:${text.slice(token.start, token.end)}`)
}

const vocabulary = {
  classes: [
    {
      name: 'Server',
      fields: [
        { name: 'Motherboard', type: 'text' },
        { name: 'GPU', type: 'item' },
        { name: 'RAM GB', type: 'number' },
      ],
    },
    { name: 'Memory module', fields: [{ name: 'Capacity', type: 'number' }] },
  ],
  tags: ['lab', 'Lab spares', 'kitchen'],
  places: ['Garage', 'Rack 2'],
  lists: ['Wish list', 'Gifts'],
}

/** Suggestions with the caret at `‸`: their labels and the query each makes. */
function offered(withCaret: string) {
  const caret = withCaret.indexOf('‸')
  const text = withCaret.replace('‸', '')
  return suggestions(text, caret, vocabulary).map((item) => ({
    label: item.label,
    then: `${item.text.slice(0, item.caret)}‸${item.text.slice(item.caret)}`,
  }))
}

describe('colours', () => {
  it('tells keys, operators, values, words and logic apart', () => {
    expect(colours('class:server !server.motherboard')).toEqual([
      'key:class',
      'op::',
      'value:server',
      'op:!',
      'key:server',
      'dot:.',
      'key:motherboard',
    ])
    expect(colours('gpu.vram>=12 OR -(tag:a "rack 2")')).toEqual([
      'key:gpu',
      'dot:.',
      'key:vram',
      'op:>=',
      'value:12',
      'logic:OR',
      'logic:-',
      'logic:(',
      'key:tag',
      'op::',
      'value:a',
      'phrase:"rack 2"',
      'logic:)',
    ])
    expect(colours('name:"rack 2" server.gpu:*')).toEqual([
      'key:name',
      'op::',
      'value:"rack 2"',
      'key:server',
      'dot:.',
      'key:gpu',
      'op::',
      'value:*',
    ])
  })

  it('leaves plain words plain, as the server reads them', () => {
    expect(colours('usb-c cable 12:30 or v1.2')).toEqual([
      'text:usb-c',
      'text:cable',
      'text:12:30',
      'text:or',
      'text:v1.2',
    ])
  })

  it('marks a quote that never closes', () => {
    expect(colours('name:"rack 2')).toEqual(['key:name', 'op::', 'error:"rack 2'])
    expect(colours('a "open')).toEqual(['text:a', 'error:"open'])
  })

  it('covers the whole query, spaces included', () => {
    const text = '  class:server  (a OR b) '
    const tokens = tokenize(text)
    expect(tokens.map((token) => text.slice(token.start, token.end)).join('')).toBe(text)
  })
})

describe('suggestions', () => {
  it('offers keys and class names where a word starts, nothing for other words', () => {
    expect(offered('st‸').map((item) => item.then)).toEqual(['status:‸'])
    expect(offered('se‸').map((item) => item.label)).toEqual(['serial:', 'server.'])
    expect(offered('mem‸')).toEqual([{ label: 'memory_module.', then: 'memory_module.‸' }])
    expect(offered('cable‸')).toEqual([])
    expect(offered('s‸')).toEqual([])
    expect(offered('‸')).toEqual([])
    expect(offered('"cla‸')).toEqual([])
  })

  it('offers the fields of a class after its dot, with : for all but numbers', () => {
    expect(offered('server.‸').map((item) => item.then)).toEqual([
      'server.motherboard:‸',
      'server.gpu:‸',
      'server.ram_gb‸',
    ])
    expect(offered('x Server.mo‸ y').map((item) => item.then)).toEqual(['x server.motherboard:‸ y'])
    // After ! the field is the whole term.
    expect(offered('!server.g‸').map((item) => item.then)).toEqual(['!server.gpu ‸'])
    expect(offered('nothing.‸')).toEqual([])
  })

  it('writes punctuation in names as _, and offers no name the parser cannot read', () => {
    const punctuated = {
      ...vocabulary,
      classes: [
        {
          name: 'Node.js box',
          fields: [
            { name: 'Size (in)', type: 'number' },
            { name: 'Price/month', type: 'text' },
            { name: '2024', type: 'text' },
          ],
        },
        { name: '(1)', fields: [] },
      ],
    }
    const then = (text: string) =>
      suggestions(text, text.length, punctuated).map((item) => item.text.slice(0, item.caret))
    expect(then('no')).toEqual(['notes:', 'node_js_box.'])
    expect(then('node_js_box.')).toEqual(['node_js_box.size_in', 'node_js_box.price_month:'])
    // What is offered reads back as one key and its operator.
    expect(colours('node_js_box.size_in>1')).toEqual([
      'key:node_js_box',
      'dot:.',
      'key:size_in',
      'op:>',
      'value:1',
    ])
  })

  it('offers values after class:, status:, tag: and place:, quoted where they need it', () => {
    expect(offered('class:‸').map((item) => item.then)).toEqual([
      'class:server ‸',
      'class:memory_module ‸',
      'class:any ‸',
    ])
    expect(offered('status:w‸').map((item) => item.then)).toEqual(['status:wanted ‸'])
    expect(offered('status:owned|g‸').map((item) => item.then)).toEqual(['status:owned|gone ‸'])
    expect(offered('tag:la‸').map((item) => item.then)).toEqual(['tag:lab ‸', 'tag:"Lab spares" ‸'])
    expect(offered('-place:r‸').map((item) => item.then)).toEqual(['-place:"Rack 2" ‸'])
    expect(offered('server.gpu:‸').map((item) => item.then)).toEqual([
      'server.gpu:* ‸',
      'server.gpu:any ‸',
    ])
    // Every key, a field of any kind too, takes any: no filter on it. Not
    // after -, which it cannot leave out, nor as one side of |.
    expect(offered('status:a‸').map((item) => item.then)).toEqual(['status:any ‸'])
    for (const key of ['is', 'tag', 'place', 'name', 'maker', 'manufacturer', 'model', 'serial'])
      expect(offered(`${key}:‸`).map((item) => item.then)).toContain(`${key}:any ‸`)
    expect(offered('server.ram_gb:‸').map((item) => item.then)).toEqual(['server.ram_gb:any ‸'])
    expect(offered('-status:‸').map((item) => item.label)).not.toContain('any')
    expect(offered('status:owned|a‸')).toEqual([])
    expect(offered('colour:‸')).toEqual([])
    // What is typed in full needs nothing more.
    expect(offered('status:gone‸')).toEqual([])
    expect(offered('server.ram_gb>=‸')).toEqual([])
  })

  it('offers list: and changed:, and after list: the lists by name', () => {
    expect(offered('li‸').map((item) => item.label)).toEqual(['list:', 'link:'])
    expect(offered('cha‸').map((item) => item.then)).toEqual(['changed:‸'])
    expect(offered('list:w‸').map((item) => item.then)).toEqual(['list:"Wish list" ‸'])
    expect(offered('-list:g‸').map((item) => item.then)).toEqual(['-list:Gifts ‸'])
    expect(offered('sort:cha‸').map((item) => item.then)).toContain('sort:changed‸')
  })

  it('offers in:, parent:, has: and maintenance:, and the values each takes', () => {
    expect(offered('in‸').map((item) => item.then)).toEqual(['in:‸'])
    expect(offered('pa‸').map((item) => item.then)).toEqual(['parent:‸'])
    expect(offered('ha‸').map((item) => item.then)).toEqual(['has:‸'])
    expect(offered('main‸').map((item) => item.then)).toEqual(['maintenance:‸'])
    expect(offered('is:‸').map((item) => item.then)).toEqual([
      'is:place ‸',
      'is:incomplete ‸',
      'is:any ‸',
    ])
    expect(offered('-is:inc‸').map((item) => item.then)).toEqual(['-is:incomplete ‸'])
    expect(offered('is:incomplete‸')).toEqual([])
    expect(offered('has:‸').map((item) => item.label)).toEqual(['photo', 'children', 'any'])
    expect(offered('-has:c‸').map((item) => item.then)).toEqual(['-has:children ‸'])
    expect(offered('maintenance:‸').map((item) => item.label)).toEqual(['due', 'overdue', 'any'])
    expect(offered('maintenance:due|o‸').map((item) => item.then)).toEqual([
      'maintenance:due|overdue ‸',
    ])
    // A Thing's name: the places are the names the page knows, and say so.
    expect(offered('in:r‸').map((item) => item.then)).toEqual(['in:"Rack 2" ‸'])
    expect(suggestions('in:r', 4, vocabulary)[0]?.detail).toBe('A place: anywhere inside it')
    expect(offered('parent:g‸').map((item) => item.then)).toEqual(['parent:Garage ‸'])
  })
})

describe('the server says where', () => {
  it('turns its code points into string indices past emoji', () => {
    const text = '🔌🔌 "open'
    expect(codePointIndex(text, 3)).toBe(5)
    const problem = queryProblem(text, {
      detail: {
        code: 'thing.query_invalid',
        message: 'This quote is never closed',
        params: { start: 3, end: 8 },
      },
    })
    expect(problem && text.slice(problem.start, problem.end)).toBe('"open')
    expect(
      queryProblem(text, {
        detail: { code: 'thing.sort_conflict', message: 'x' },
      }),
    ).toBeNull()
  })
})

describe('the class selector', () => {
  it('shows the one class the query is limited to at its top level', () => {
    expect(queryClass('class:server !server.motherboard')).toBe('server')
    expect(queryClass('cable class:"memory module"')).toBe('memory module')
    expect(queryClass('cable')).toBeNull()
    expect(queryClass('class:server OR class:switch')).toBeNull()
    expect(queryClass('-class:server')).toBeNull()
    expect(queryClass('(class:server a) b')).toBeNull()
    expect(queryClass('class:server|switch')).toBeNull()
    expect(queryClass('class:a class:b')).toBeNull()
  })

  it('writes class:x into the query and takes it out, the rest as typed', () => {
    expect(withQueryClass('', 'server')).toBe('class:server')
    expect(withQueryClass('asus  -tag:old', 'server')).toBe('class:server asus -tag:old')
    expect(withQueryClass('asus class:switch !switch.ports', 'server')).toBe(
      'class:server asus !switch.ports',
    )
    expect(withQueryClass('class:server asus', null)).toBe('asus')
    expect(withQueryClass('asus', 'memory module')).toBe('class:"memory module" asus')
    // A class inside a group or after - is part of the query's logic: left alone.
    expect(withQueryClass('(class:a OR b) -class:c', 'server')).toBe(
      'class:server (class:a OR b) -class:c',
    )
  })
})

describe('the status, tag and place filters', () => {
  it('show the one top-level term of their key that names one value', () => {
    expect(queryTerm('asus status:wanted', 'status')).toEqual({
      op: ':',
      value: 'wanted',
    })
    expect(queryTerm('place="rack 2"', 'place')).toEqual({
      op: '=',
      value: 'rack 2',
    })
    expect(queryTerm('tag:"a|b"', 'tag')).toEqual({ op: ':', value: 'a|b' })
    expect(queryTerm('tag:a|b', 'tag')).toBeNull()
    expect(queryTerm('tag:*', 'tag')).toBeNull()
    expect(queryTerm('-status:gone', 'status')).toBeNull()
    expect(queryTerm('status:owned OR tag:x', 'status')).toBeNull()
  })

  it('write their term where it stood, else at the end, quoting what needs it', () => {
    expect(withQueryTerm('', 'status', 'wanted')).toBe('status:wanted')
    expect(withQueryTerm('asus status:owned lamp', 'status', 'gone')).toBe('asus status:gone lamp')
    expect(withQueryTerm('asus', 'place', 'Rack 2', '=')).toBe('asus place="Rack 2"')
    expect(withQueryTerm('asus', 'tag', 'a|b')).toBe('asus tag:"a|b"')
    expect(withQueryTerm('asus', 'tag', '*')).toBe('asus tag:"*"')
    expect(withQueryTerm('tag:x asus tag:y', 'tag', null)).toBe('asus')
    // A negated term is the query's logic: left alone.
    expect(withQueryTerm('-status:gone asus', 'status', 'owned')).toBe(
      '-status:gone asus status:owned',
    )
  })
})

describe('the Places filter', () => {
  it('shows a top-level -is:place as without, is:place as only, anything else as neither', () => {
    expect(queryPlaces('status:owned -is:place')).toBe('without')
    expect(queryPlaces('lamp IS:"Place"')).toBe('only')
    expect(queryPlaces('lamp')).toBe('')
    // Both at once, an OR, a group or a double minus: the query's own logic.
    expect(queryPlaces('is:place -is:place')).toBe('')
    expect(queryPlaces('-is:place OR tag:x')).toBe('')
    expect(queryPlaces('(-is:place tag:x)')).toBe('')
    expect(queryPlaces('--is:place')).toBe('')
  })

  it('writes one term at the end and takes out those it shows, the rest as typed', () => {
    expect(withQueryPlaces('status:owned', 'without')).toBe('status:owned -is:place')
    expect(withQueryPlaces('-is:place status:owned', 'only')).toBe('status:owned is:place')
    expect(withQueryPlaces('lamp -is:place tag:x', '')).toBe('lamp tag:x')
    expect(withQueryPlaces('', 'without')).toBe('-is:place')
    // A negated status stays: only is:place is the filter's.
    expect(withQueryPlaces('-status:gone -is:place', '')).toBe('-status:gone')
  })
})

describe('the default search', () => {
  const base =
    'status:owned -is:place class:gpu tag:lab place=rack name:eva maker:asus model:x1 serial:* server.ram_gb>=8'

  it('is sent alone while nothing is typed, and what is typed comes after it', () => {
    expect(withDefaultSearch('status:owned -is:place', '')).toBe('status:owned -is:place')
    expect(withDefaultSearch('status:owned -is:place', '  lamp ')).toBe(
      'status:owned -is:place lamp',
    )
    expect(withDefaultSearch('', 'lamp')).toBe('lamp')
  })

  it.each([
    ['status:wanted', 'status:owned'],
    ['is:place', '-is:place'],
    ['class:server', 'class:gpu'],
    ['!tag', 'tag:lab'],
    ['place:shed', 'place=rack'],
    ['name:rack', 'name:eva'],
    ['manufacturer:hp', 'maker:asus'],
    ['model:t480', 'model:x1'],
    ['serial:abc', 'serial:*'],
    ['Server.RAM_GB<4', 'server.ram_gb>=8'],
  ])('a typed %s takes the place of the default’s %s, the rest kept', (typed, replaced) => {
    const sent = withDefaultSearch(base, typed)
    expect(sent).toBe(`${base.replace(`${replaced} `, '').replace(` ${replaced}`, '')} ${typed}`)
  })

  it.each([
    'status',
    'is',
    'class',
    'tag',
    'place',
    'name',
    'maker',
    'model',
    'serial',
    'server.ram_gb',
  ])('%s:any drops the default’s term on the key', (key) => {
    const sent = withDefaultSearch(base, `${key}:any`)
    expect(sent.endsWith(` ${key}:any`)).toBe(true)
    expect(sent.split(' ').filter((term) => term.replace(/^-/u, '').startsWith(key))).toEqual([
      `${key}:any`,
    ])
  })

  it('keeps a term of the default that is about another key as well', () => {
    expect(withDefaultSearch('(status:owned OR tag:lab) -is:place', 'status:gone')).toBe(
      '-is:place status:gone',
    )
    expect(withDefaultSearch('status:owned OR tag:lab', 'tag:old')).toBe('tag:old')
    expect(withDefaultSearch('status:owned "is:place"', 'is:any')).toBe(
      'status:owned "is:place" is:any',
    )
  })

  it('a filter cleared over it writes key:any in place of the typed term', () => {
    expect(withQueryAny('lamp status:wanted', 'status')).toBe('lamp status:any')
    expect(withQueryAny('', 'is')).toBe('is:any')
  })
})

describe('layout:', () => {
  it('reads the last top-level term, as the server does; layout:any lets go of those before it', () => {
    expect(queryLayout('lamp layout:cards')).toBe('cards')
    expect(queryLayout('layout:cards tag:x LAYOUT:Table')).toBe('table')
    expect(queryLayout('layout:cards layout:any')).toBeNull()
    expect(queryLayout('lamp')).toBeNull()
    // Out of place or naming no layout, it is the server's to refuse: none here.
    expect(queryLayout('(layout:cards)')).toBeNull()
    expect(queryLayout('-layout:cards')).toBeNull()
    expect(queryLayout('layout:grid')).toBeNull()
    // The tree by the switcher's word; rows is no layout.
    expect(queryLayout('lamp layout:tree')).toBe('tree')
    expect(queryLayout('lamp layout:rows')).toBeNull()
  })

  it('is written in place of the terms there were, and taken out', () => {
    expect(withQueryLayout('lamp layout:cards tag:x', 'table')).toBe('lamp layout:table tag:x')
    expect(withQueryLayout('lamp', 'tree')).toBe('lamp layout:tree')
    expect(withQueryLayout('layout:cards lamp layout:table', null)).toBe('lamp')
  })

  it('finds every Thing: what a query finds is the same without it, unless one names no layout', () => {
    expect(withoutLayout('lamp layout:table sort:name')).toBe('lamp sort:name')
    expect(withoutLayout('layout:any')).toBe('')
    expect(withoutLayout('lamp layout:grid')).toBeNull()
    expect(withoutLayout('lamp layout:rows')).toBeNull()
    expect(withoutLayout('lamp layout="table"')).toBeNull()
  })

  it('is offered with its values, and is no filter of the default search', () => {
    expect(offered('lay‸').map((item) => item.then)).toEqual(['layout:‸'])
    expect(offered('layout:‸').map((item) => item.label)).toEqual(['tree', 'cards', 'table', 'any'])
    expect(offered('layout:c‸').map((item) => item.then)).toEqual(['layout:cards ‸'])
    expect(offered('-layout:‸')).toEqual([])
    expect(defaultFilters('status:owned layout:cards', 'lamp')).toEqual([
      { terms: ['status:owned'], keys: ['status'] },
    ])
  })
})

// Rei, #474 r2: taking a term out made every run of spaces one, those in a
// quoted value too, so a filter picked, the default search's "what it hid"
// and Places only searched for something other than typed. A quoted value is
// one token: its spaces stay; the ones between terms are still made one.
describe('spaces in a quoted value', () => {
  it('stay as typed when a term is put in or taken out', () => {
    expect(withQueryClass('name:"a  b"   asus', 'server')).toBe('class:server name:"a  b" asus')
    expect(withQueryTerm('tag:"x  y"  status:gone', 'status', null)).toBe('tag:"x  y"')
    expect(withQueryAny('name:"a  b"', 'status')).toBe('name:"a  b" status:any')
    expect(withQueryPlaces('-is:place  name:"a  b"', 'only')).toBe('name:"a  b" is:place')
    // A sort picked, and a range set (Rei, #476 r1: these two had no case).
    expect(withQuerySorts('name:"a  b"  sort:price', [{ key: 'name', direction: 'desc' }])).toBe(
      'name:"a  b" sort:name:desc',
    )
    expect(withQueryRange('name:"a  b"  price>=5', 'price', { from: '10', to: '' })).toBe(
      'name:"a  b" price>=10',
    )
  })

  it("stay in the default search's part of what Places only sends, and in what is typed", () => {
    expect(withPlacesOnly('status:owned -is:place tag:"a  b"', 'rack  "c  d"')).toBe(
      'is:place status:owned tag:"a  b" rack  "c  d"',
    )
  })
})
