// The Mark done preview's next day follows the backend's rule: both read the
// same vectors (backend/tests/fixtures/maintenance-next-dates.json). A form's
// repeat becomes the request the API takes.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import {
  doneBody,
  draftBody,
  draftErrors,
  maintenanceDraft,
  nextPreview,
  seriesBody,
  splitEntries,
} from '../../src/lib/maintenance'
import { nextOn, type RepeatRule, repeatText } from '../../src/lib/recurrence'
import { describeEvent } from '../../src/lib/thingEvents'

type Vector = RepeatRule & {
  name: string
  starts_on: string
  scheduled_on: string | null
  closed_on: string
  next: string | null
}

const vectors: Vector[] = JSON.parse(
  readFileSync(
    resolve(__dirname, '../../../backend/tests/fixtures/maintenance-next-dates.json'),
    'utf8',
  ),
).vectors

describe('the next day', () => {
  for (const vector of vectors) {
    it(vector.name, () => {
      expect(nextOn(vector, vector.starts_on, vector.scheduled_on, vector.closed_on)).toBe(
        vector.next,
      )
    })
  }
})

const SERIES = {
  id: 's1',
  thing_id: 't1',
  title: 'Oil',
  notes: null,
  cost: '40.00',
  currency: 'EUR',
  every: 3,
  unit: 'month' as const,
  anchor: 'done' as const,
  starts_on: '2026-11-17',
  open_id: 'e1',
  created_at: '2026-11-17T00:00:00Z',
  updated_at: '2026-11-17T00:00:00Z',
}

it('previews where Mark done puts the next one, and nothing for a one-off', () => {
  expect(nextPreview({ scheduled_on: '2026-11-17' }, SERIES, '2026-11-17')).toBe(
    'Next: 17 Feb 2027',
  )
  expect(nextPreview({ scheduled_on: '2026-11-17' }, null, '2026-11-17')).toBe('')
})

it('says how often a series repeats', () => {
  expect(repeatText({ every: 3, unit: 'month' })).toBe('every 3 months')
  expect(repeatText({ every: 1, unit: 'year' })).toBe('every year')
})

describe('a repeat in the form', () => {
  const base = () => ({ ...maintenanceDraft(null, 'EUR'), title: 'Oil' })

  it('sends no repeat while it is off', () => {
    expect(draftBody(base())).not.toHaveProperty('repeat')
  })

  it('sends the rule a planned entry repeats by', () => {
    const draft = base()
    draft.scheduled_on = '2026-12-01'
    draft.repeat = { on: true, every: '6', unit: 'month', anchor: 'calendar' }
    expect(draftBody(draft).repeat).toEqual({ every: 6, unit: 'month', anchor: 'calendar' })
  })

  it('refuses a count outside 1 to 999 and a calendar without a day', () => {
    const draft = base()
    draft.repeat = { on: true, every: '0', unit: 'week', anchor: 'calendar' }
    expect(draftErrors(draft)).toMatchObject({
      every: '1 to 999',
      repeat: 'Pick a day to count from',
    })
    draft.repeat.every = '1000'
    expect(draftErrors(draft).every).toBe('1 to 999')
    draft.repeat = { on: true, every: '2', unit: 'week', anchor: 'done' }
    expect(draftErrors(draft)).toEqual({})
  })

  it('Edit repeat sends the rule and the template, Mark done the day and the cost', () => {
    const draft = base()
    draft.cost = '55,5'
    draft.repeat = { on: true, every: '1', unit: 'year', anchor: 'done' }
    expect(seriesBody(draft)).toEqual({
      title: 'Oil',
      notes: null,
      cost: '55.5',
      currency: 'EUR',
      every: 1,
      unit: 'year',
      anchor: 'done',
    })
    draft.done_on = '2026-11-20'
    expect(doneBody(draft)).toEqual({
      done_on: '2026-11-20',
      notes: null,
      cost: '55.5',
      currency: 'EUR',
    })
  })
})

it('splits entries into Scheduled and History, opening on History when nothing is scheduled', () => {
  const entry = (state: 'planned' | 'done' | 'skipped') =>
    ({ id: state, state }) as unknown as Parameters<typeof splitEntries>[0][number]
  const both = splitEntries([entry('planned'), entry('done'), entry('skipped')])
  expect(both.scheduled.map((item) => item.id)).toEqual(['planned'])
  expect(both.history.map((item) => item.id)).toEqual(['done', 'skipped'])
  expect(both.opensOn).toBe('scheduled')
  expect(splitEntries([entry('done')]).opensOn).toBe('history')
  expect(splitEntries([]).opensOn).toBe('scheduled')
})

describe('the history of a repeating entry', () => {
  const entry = { id: 'e1', title: 'Oil' }
  const series = { id: 's1', title: 'Oil' }

  it('names the next one a Mark done or a Skip planned', () => {
    expect(
      describeEvent({
        event_type: 'maintenance_done',
        payload: {
          maintenance: entry,
          fields: ['done_on'],
          changes: { done_on: { from: null, to: '2026-11-17' } },
          next: { id: 'e2', scheduled_on: '2027-02-17' },
        },
      }),
    ).toEqual({
      kind: 'maintenance',
      title: 'Maintenance done: Oil',
      meta: '17 Nov 2026 · next 17 Feb 2027',
    })
    expect(
      describeEvent({
        event_type: 'maintenance_skipped',
        payload: {
          maintenance: entry,
          skipped_on: '2026-11-17',
          next: { id: 'e2', scheduled_on: '2026-12-17' },
        },
      }),
    ).toEqual({
      kind: 'maintenance',
      title: 'Maintenance skipped: Oil',
      meta: '17 Nov 2026 · next 17 Dec 2026',
    })
  })

  it('says when an entry starts or stops repeating, and what a repeat edit changed', () => {
    expect(
      describeEvent({
        event_type: 'maintenance_series_added',
        payload: { series, every: 6, unit: 'month', anchor: 'done', starts_on: '2026-11-17' },
      }),
    ).toEqual({ kind: 'maintenance', title: 'Maintenance repeats: Oil', meta: 'every 6 months' })
    expect(
      describeEvent({
        event_type: 'maintenance_series_updated',
        payload: { series, fields: ['every', 'unit', 'notes'], changes: {} },
      }),
    ).toEqual({ kind: 'maintenance', title: 'Repeat changed: Oil', meta: 'how often, notes' })
    expect(
      describeEvent({
        event_type: 'maintenance_series_removed',
        payload: { series, removed: null },
      }),
    ).toEqual({ kind: 'removed', title: 'Stopped repeating', meta: 'Oil' })
  })
})
