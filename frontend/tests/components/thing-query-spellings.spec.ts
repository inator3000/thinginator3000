// Two spellings the server reads as one: `!key:*` as `!key`, and a filter
// alone in parentheses as the filter. The page reads them so too.
import { expect, it } from 'vitest'
import {
  queryMaintenance,
  queryPhoto,
  withQueryMaintenance,
  withQueryPhoto,
} from '../../src/lib/queryFilters'
import {
  queryClass,
  queryLayout,
  querySorts,
  queryTerm,
  tokenize,
  withDefaultSearch,
  withQueryTerm,
} from '../../src/lib/thingQuery'

const errors = (text: string) => tokenize(text).filter((token) => token.kind === 'error').length

it('`!tag:*` is no error, and takes the place of the default search’s tag as `!tag` does', () => {
  expect(['!tag', '!tag:*', '!server.ram:*', '!sum(price):*'].map(errors)).toEqual([0, 0, 0, 0])
  expect(errors('!tag:x')).toBe(1)
  expect(withDefaultSearch('tag:lab status:owned', '!tag')).toBe('status:owned !tag')
  expect(withDefaultSearch('tag:lab status:owned', '!tag:*')).toBe('status:owned !tag:*')
  // It names no tag for the Tag filter.
  expect(queryTerm('!tag:*', 'tag')).toBeNull()
})
it('the Maintenance filter reads and replaces `!maintenance:*`', () => {
  expect(queryMaintenance('!maintenance:*')).toBe('none')
  expect(withQueryMaintenance('nas !maintenance:*', 'due')).toBe('nas maintenance:due')
})
it('a filter alone in parentheses shows in the panel, and another value replaces it whole', () => {
  expect(queryClass('(class:server) nas')).toBe('server')
  expect(withQueryTerm('(class:server) nas', 'class', 'phone')).toBe('class:phone nas')
  expect(withQueryTerm('nas ((status:owned))', 'status', 'gone')).toBe('nas status:gone')
  expect(queryPhoto('(-has:photo)')).toBe('without')
  expect(withQueryPhoto('nas (-has:photo)', 'with')).toBe('nas has:photo')
  expect(queryMaintenance('(!maintenance)')).toBe('none')
})
it('left out, in a choice or beside another term, it is not the filter', () => {
  for (const text of [
    '-(class:server)',
    '(class:server) OR nas',
    'nas OR (class:server)',
    '(class:server nas)',
    '(class:server OR class:phone)',
    '((class:server) nas)',
  ]) {
    expect(queryClass(text), text).toBeNull()
  }
})
it('a sort or a layout in parentheses stays the server’s to refuse', () => {
  expect(querySorts('(sort:price)')).toEqual([])
  expect(queryLayout('(layout:cards)')).toBeNull()
})
