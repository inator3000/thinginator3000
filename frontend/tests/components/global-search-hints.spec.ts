import type { GlobalSearchContext, GlobalSearchSource } from '@inator3000/ui-kit/v2'
import { menuItem } from '@inator3000/ui-kit/v2'
import { describe, expect, it, vi } from 'vitest'

// The "/" dialog's sources as thinginator wires them: the Things language's
// hints (its keys on the empty field, keys and the workspace's values as
// typed, only where things are searched), the saved searches on the empty
// field, and the menu's pages, off the empty field in All and matched by a
// query's plain words.
// What the dialog reads, by route (`searchRequest`).
const routes = vi.hoisted(
  (): Record<string, unknown> => ({
    '/classes': {
      items: [
        { name: 'Server', fields: [{ name: 'RAM', type: 'number' }] },
        { name: 'Network switch', fields: [] },
      ],
    },
    '/things/tags': [{ name: 'lab' }, { name: 'loaned' }],
    '/places/tree': { items: [{ name: 'Rack' }, { name: 'Closet' }] },
    '/lists': {
      items: [
        { id: 'l1', kind: 'static', name: 'SSD upgrades', q: '' },
        { id: 'l2', kind: 'dynamic', name: 'All servers', q: 'class:server' },
      ],
    },
    '/classes/builtin': { items: [] },
  }),
)
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return {
    ...real,
    searchRequest: vi.fn(async (route: string) => {
      const answer = routes[route]
      if (answer instanceof Error) throw answer
      return answer
    }),
  }
})

import { searchSources, thingColours, thingHints } from '../../src/lib/globalSearch'
import { queryWords } from '../../src/lib/thingQuery'

const at = (text: string, scope: string | null = null) => ({ caret: text.length, scope })
const nav = [
  menuItem('Things', '/things'),
  menuItem('Lists', '/lists'),
  menuItem('Settings', '/settings'),
]
const context = (scope: string | null = null): GlobalSearchContext => ({
  signal: new AbortController().signal,
  scope,
})
const sources = () => searchSources(nav)
const pages = () => sources()[2] as GlobalSearchSource
const saved = () => sources()[1] as GlobalSearchSource
const titles = async (source: GlobalSearchSource, text: string, scope: string | null = null) =>
  (await source.search(text, context(scope))).flatMap((group) => group.hits.map((hit) => hit.title))

describe('the Things language in the dialog', () => {
  it('offers its keys as chips on the empty field, each going in as the field', async () => {
    const hints = await thingHints('', at(''))
    expect(hints.chips?.map((chip) => chip.label)).toEqual([
      'class:',
      'tag:',
      'place:',
      'status:',
      'is:',
      'sort:',
    ])
    expect(hints.chips?.[0]).toMatchObject({ text: 'class:', caret: 6 })
    expect(hints.completions ?? []).toEqual([])
  })

  it('completes a key prefix to the key', async () => {
    const { completions = [] } = await thingHints('cla', at('cla'))
    expect(completions[0]).toMatchObject({ label: 'class:', text: 'class:', caret: 6 })
  })

  it("after class:, tag: and place: offers the workspace's own, each taken without losing the rest", async () => {
    const classes = await thingHints('nas class:', at('nas class:'))
    const tags = await thingHints('tag:l', at('tag:l'))
    const places = await thingHints('place:', at('place:'))
    expect(classes.completions?.map((one) => one.label)).toEqual(
      expect.arrayContaining(['server', 'network_switch']),
    )
    expect(classes.completions?.find((one) => one.label === 'server')).toMatchObject({
      text: 'nas class:server ',
      caret: 'nas class:server '.length,
    })
    expect(tags.completions?.map((one) => one.label)).toEqual(['lab', 'loaned'])
    expect(places.completions?.map((one) => one.label)).toEqual(
      expect.arrayContaining(['Rack', 'Closet']),
    )
  })

  it('completes the word at the caret, not the end of the text', async () => {
    const { completions = [] } = await thingHints('class:se hulk', { caret: 8, scope: null })
    expect(completions.map((one) => one.text)).toEqual(['class:server hulk'])
  })

  it('says nothing where things are not searched (Lists, Classes, Pages)', async () => {
    for (const scope of ['lists', 'classes', 'pages'])
      expect(await thingHints('cla', at('cla', scope))).toEqual({})
    expect((await thingHints('cla', at('cla', 'places'))).completions?.length).toBeGreaterThan(0)
  })
})

describe('the plain words of a query', () => {
  it('are its words and phrases, not its terms nor a word left out', () => {
    expect(queryWords('class:server nas')).toBe('nas')
    expect(queryWords('status:owned -nas "big box" ssd')).toBe('big box ssd')
    expect(queryWords('class:server')).toBe('')
    expect(queryWords('-(nas) ssd')).toBe('ssd')
    expect(queryWords('(nas OR box) -(old used) ssd')).toBe('nas box ssd')
    expect(queryWords('Monitor 27"')).toBe('Monitor 27"')
  })
})

describe('the empty field and the pages', () => {
  it('opens in All on the saved searches (the dynamic lists), without the pages', async () => {
    const answer = await saved().search('', context())
    expect(answer.map((group) => group.label)).toEqual(['Saved searches'])
    expect(answer[0]?.hits).toEqual([
      expect.objectContaining({
        title: 'All servers',
        url: '/things?list=l2',
        subtitle: 'class:server',
      }),
    ])
    expect(await titles(pages(), '')).toEqual([])
    expect(await saved().search('ssd', context())).toEqual([])
  })

  it('lists the pages in the Pages scope, and finds one by name, also beside terms', async () => {
    expect(await titles(pages(), '', 'pages')).toEqual(['Things', 'Lists', 'Settings'])
    expect(await titles(pages(), 'set')).toEqual(['Settings'])
    expect(await titles(pages(), 'class:server set')).toEqual(['Settings'])
    expect(await titles(pages(), 'class:server')).toEqual([])
  })
})

describe("the field in the Things box's colours", () => {
  it("colours class:server as key, colon and value, with the Things box's classes", () => {
    expect(thingColours('class:server')).toEqual([
      { start: 0, end: 5, className: 't-q-key' },
      { start: 5, end: 6, className: 't-q-op' },
      { start: 6, end: 12, className: 't-q-value' },
    ])
  })

  it('leaves plain words plain', () => {
    expect(thingColours('hulk nas')).toEqual([])
  })

  it('colours status:any amid words, the words left plain', () => {
    const text = 'nas status:any'
    expect(
      thingColours(text).map((one) => [text.slice(one.start, one.end), one.className]),
    ).toEqual([
      ['status', 't-q-key'],
      [':', 't-q-op'],
      ['any', 't-q-value'],
    ])
  })
})

describe('a workspace read that fails', () => {
  it("still offers the keys, and the other reads' values", async () => {
    const classes = routes['/classes']
    routes['/classes'] = new Error('classes are down')
    try {
      // The saved searches read the workspace again, as each opening of the dialog does.
      expect((await saved().search('', context())).map((group) => group.label)).toEqual([
        'Saved searches',
      ])
      expect((await thingHints('cla', at('cla'))).completions?.[0]?.label).toBe('class:')
      expect((await thingHints('tag:', at('tag:'))).completions?.map((one) => one.label)).toEqual([
        'lab',
        'loaned',
        'any',
      ])
    } finally {
      routes['/classes'] = classes
      await saved().search('', context())
    }
  })
})
