// What the Things Filters panel reads from the query and writes into it, for
// the keys it gained: Incomplete (`is:incomplete`), Photo (`has:photo`, `-has:photo`),
// Maintenance, and the From/To ranges of Price, Bought, Warranty, Added and
// Changed. The query stays the one truth: each control shows the query's own
// top-level term and a change rewrites just that term, so the two read the
// same both ways (docs/reference/query-language.md).
import { describe, expect, it } from 'vitest'
import {
  queryFlag,
  queryMaintenance,
  queryPhoto,
  queryRange,
  withQueryFlag,
  withQueryMaintenance,
  withQueryPhoto,
  withQueryRange,
} from '../../src/lib/queryFilters'
import { queryPlaces, withQueryPlaces } from '../../src/lib/thingQuery'

describe('a date range From/To', () => {
  it('reads a range, a year, a month, a day and its bounds as days', () => {
    expect(queryRange('bought:2025-01-01..2025-06-30', 'bought')).toEqual({
      from: '2025-01-01',
      to: '2025-06-30',
    })
    expect(queryRange('class:server bought:2025', 'bought')).toEqual({
      from: '2025-01-01',
      to: '2025-12-31',
    })
    expect(queryRange('bought:2024-02', 'bought')).toEqual({ from: '2024-02-01', to: '2024-02-29' })
    expect(queryRange('bought:2025-01..2025-06', 'bought')).toEqual({
      from: '2025-01-01',
      to: '2025-06-30',
    })
    expect(queryRange('warranty=2026-03-04', 'warranty')).toEqual({
      from: '2026-03-04',
      to: '2026-03-04',
    })
    expect(queryRange('warranty>=2026-01-01 warranty<=2026-12-31', 'warranty')).toEqual({
      from: '2026-01-01',
      to: '2026-12-31',
    })
    // `>` and `<` leave the day out: the From/To fields count both of theirs.
    expect(queryRange('added>2026-10-31', 'added')).toEqual({ from: '2026-11-01', to: '' })
    expect(queryRange('changed<2026-03-01', 'changed')).toEqual({ from: '', to: '2026-02-28' })
    expect(queryRange('changed<2026', 'changed')).toEqual({ from: '', to: '2025-12-31' })
  })

  it('shows nothing for what two dates cannot say, or what is not the panel’s term', () => {
    for (const q of [
      'added>-7d',
      'bought:-1y..-1m',
      '-bought:2025',
      '(bought:2025 OR tag:x)',
      'bought:2025 OR tag:x',
      'bought:*',
      'bought:any',
      'bought:"2025"',
      'bought:2025-13',
      'bought:2025-01-01..2025-02-01 bought:2024',
      'details.bought:2025',
      // One end it could say beside a term it cannot: the fields would show less than the query does.
      'bought>=2025-01-01 bought<-1m',
    ])
      expect(queryRange(q, 'bought'), q).toEqual({ from: '', to: '' })
  })

  it('shows the panel’s own terms beside a negated, grouped or != one, which a pick keeps', () => {
    for (const other of ['-bought:2025-06', '(bought<2025-06-01 OR gpu)', 'bought!=2025-03-01']) {
      const q = `bought>=2025-01-01 ${other}`
      expect(queryRange(q, 'bought'), q).toEqual({ from: '2025-01-01', to: '' })
      expect(withQueryRange(q, 'bought', { from: '2025-01-01', to: '2025-12-31' })).toBe(
        `bought:2025-01-01..2025-12-31 ${other}`,
      )
    }
  })

  it('writes one term: a range, from or until, and none', () => {
    const q = 'class:server bought:2025 tag:lab'
    expect(withQueryRange(q, 'bought', { from: '2025-03-01', to: '2025-04-30' })).toBe(
      'class:server bought:2025-03-01..2025-04-30 tag:lab',
    )
    expect(withQueryRange(q, 'bought', { from: '2025-03-01', to: '' })).toBe(
      'class:server bought>=2025-03-01 tag:lab',
    )
    expect(withQueryRange(q, 'bought', { from: '', to: '2025-04-30' })).toBe(
      'class:server bought<=2025-04-30 tag:lab',
    )
    expect(withQueryRange(q, 'bought', { from: '2025-03-01', to: '2025-03-01' })).toBe(
      'class:server bought:2025-03-01 tag:lab',
    )
    expect(withQueryRange(q, 'bought', { from: '', to: '' })).toBe('class:server tag:lab')
    // Several terms on the key become the one, where the first stood.
    expect(
      withQueryRange('added>=2026-01-01 gpu added<2026-02-01', 'added', {
        from: '2026-01-01',
        to: '2026-01-15',
      }),
    ).toBe('added:2026-01-01..2026-01-15 gpu')
    // At the end without one; a negated or grouped term is the typist's, kept.
    expect(withQueryRange('-warranty:2020 gpu', 'warranty', { from: '2026-01-01', to: '' })).toBe(
      '-warranty:2020 gpu warranty>=2026-01-01',
    )
  })

  it('reads back what it wrote, both ways', () => {
    const ranges = [
      { from: '2025-01-01', to: '2025-12-31' },
      { from: '2025-02-03', to: '' },
      { from: '', to: '2026-07-08' },
      { from: '2026-07-08', to: '2026-07-08' },
      { from: '', to: '' },
    ]
    for (const key of ['bought', 'warranty', 'added', 'changed'])
      for (const range of ranges) {
        const written = withQueryRange('status:owned gpu', key, range)
        expect(queryRange(written, key), written).toEqual(range)
        expect(withQueryRange(written, key, queryRange(written, key))).toBe(written)
      }
  })
})

describe('a price From/To', () => {
  it('reads and writes amounts', () => {
    expect(queryRange('price:100..500', 'price')).toEqual({ from: '100', to: '500' })
    expect(queryRange('price>=99.5', 'price')).toEqual({ from: '99.5', to: '' })
    expect(queryRange('price<=20', 'price')).toEqual({ from: '', to: '20' })
    // In one currency, or open at a side the fields cannot say: not the panel's.
    expect(queryRange('price:100..500eur', 'price')).toEqual({ from: '', to: '' })
    expect(queryRange('price>100', 'price')).toEqual({ from: '', to: '' })
    expect(withQueryRange('gpu', 'price', { from: '100', to: '500' })).toBe('gpu price:100..500')
    expect(withQueryRange('gpu price:1..2', 'price', { from: '', to: '50' })).toBe('gpu price<=50')
  })
})

describe('Incomplete', () => {
  it('reads and writes is:incomplete beside is:place, one key', () => {
    expect(queryFlag('status:owned is:incomplete', 'is', 'incomplete')).toBe(true)
    expect(queryFlag('status:owned IS:Incomplete', 'is', 'incomplete')).toBe(true)
    expect(queryFlag('-is:incomplete', 'is', 'incomplete')).toBe(false)
    expect(queryFlag('is:place|incomplete', 'is', 'incomplete')).toBe(false)
    expect(queryFlag('(is:incomplete OR tag:x)', 'is', 'incomplete')).toBe(false)
    expect(withQueryFlag('status:owned -is:place', 'is', 'incomplete', true)).toBe(
      'status:owned -is:place is:incomplete',
    )
    expect(withQueryFlag('is:incomplete gpu -is:place', 'is', 'incomplete', false)).toBe(
      'gpu -is:place',
    )
    // The Places filter keeps Incomplete, and the other way round.
    const both = 'is:incomplete -is:place'
    expect(queryPlaces(both)).toBe('without')
    expect(withQueryPlaces(both, 'only')).toBe('is:incomplete is:place')
    expect(queryFlag(withQueryPlaces(both, ''), 'is', 'incomplete')).toBe(true)
  })
})

describe('Photo: Any, With, Without', () => {
  it('reads has:photo as With and -has:photo as Without, any case, has:children aside', () => {
    expect(queryPhoto('gpu')).toBe('')
    expect(queryPhoto('has:children has:photo')).toBe('with')
    expect(queryPhoto('gpu -has:photo')).toBe('without')
    expect(queryPhoto('-HAS:Photo gpu')).toBe('without')
    expect(queryPhoto('-has:children')).toBe('')
    // What no one of the three says shows Any, as the other filters do.
    expect(queryPhoto('has:photo -has:photo')).toBe('')
    expect(queryPhoto('has:photo|children')).toBe('')
    expect(queryPhoto('(-has:photo OR tag:x)')).toBe('')
    expect(queryPhoto('--has:photo')).toBe('')
  })

  it('writes each as one term in place of the ones there, the rest as typed', () => {
    for (const shown of ['with', 'without', ''] as const) {
      const written = withQueryPhoto('gpu has:photo -has:photo has:children', shown)
      expect(queryPhoto(written), written).toBe(shown)
    }
    expect(withQueryPhoto('gpu', 'without')).toBe('gpu -has:photo')
    expect(withQueryPhoto('gpu has:photo', 'without')).toBe('gpu -has:photo')
    expect(withQueryPhoto('-has:photo gpu', 'with')).toBe('gpu has:photo')
    expect(withQueryPhoto('gpu -has:photo has:children', '')).toBe('gpu has:children')
    expect(withQueryPhoto('has:photo|children', 'without')).toBe('has:photo|children -has:photo')
    expect(withQueryPhoto('(-has:photo OR tag:x)', '')).toBe('(-has:photo OR tag:x)')
  })
})

describe('Maintenance', () => {
  it('reads any planned, due, overdue and none, and writes each', () => {
    expect(queryMaintenance('gpu')).toBe('')
    expect(queryMaintenance('maintenance:*')).toBe('planned')
    expect(queryMaintenance('maintenance:due')).toBe('due')
    expect(queryMaintenance('maintenance:Overdue')).toBe('overdue')
    expect(queryMaintenance('!maintenance gpu')).toBe('none')
    expect(queryMaintenance('maintenance:due|overdue')).toBe('')
    for (const shown of ['planned', 'due', 'overdue', 'none', ''] as const) {
      const written = withQueryMaintenance('gpu !maintenance maintenance:due', shown)
      expect(queryMaintenance(written), written).toBe(shown)
    }
    expect(withQueryMaintenance('gpu maintenance:due', 'none')).toBe('gpu !maintenance')
    expect(withQueryMaintenance('!maintenance gpu', '')).toBe('gpu')
  })
})
