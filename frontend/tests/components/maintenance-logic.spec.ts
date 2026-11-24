// How a maintenance entry reads (due, overdue, done, what it cost) and what
// its form sends: marking done keeps the planned day, a planned entry has no
// done day, a currency goes only with a cost.
import { describe, expect, it } from 'vitest'
import type { MaintenanceEntry } from '../../src/api/contracts'
import {
  draftBody,
  draftChanged,
  draftErrors,
  dueChip,
  dueState,
  entryMeta,
  maintenanceDraft,
  spentText,
} from '../../src/lib/maintenance'
import { describeEvent } from '../../src/lib/thingEvents'

const TODAY = new Date(2026, 10, 2, 15, 30)

const planned: MaintenanceEntry = {
  id: '019f0000-0000-7000-8000-0000000000e1',
  thing_id: '019f0000-0000-7000-8000-0000000000b1',
  title: 'Заміна фільтра',
  notes: null,
  cost: '450.00',
  currency: 'UAH',
  scheduled_on: '2026-11-07',
  done_on: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
}

describe('dueState', () => {
  it('counts the days to a planned day in the browser’s calendar', () => {
    expect(dueState(planned, TODAY)).toEqual({ days: 5, text: 'due in 5 days', tone: 'warning' })
    expect(dueState({ ...planned, scheduled_on: '2026-11-03' }, TODAY)?.text).toBe('due in 1 day')
    expect(dueState({ ...planned, scheduled_on: '2026-11-02' }, TODAY)).toEqual({
      days: 0,
      text: 'due today',
      tone: 'warning',
    })
  })

  it('turns red once the day has passed and blue beyond 30 days', () => {
    expect(dueState({ ...planned, scheduled_on: '2026-10-30' }, TODAY)).toEqual({
      days: -3,
      text: 'overdue 3 days',
      tone: 'danger',
    })
    expect(dueState({ ...planned, scheduled_on: '2026-11-01' }, TODAY)?.text).toBe('overdue 1 day')
    expect(dueState({ ...planned, scheduled_on: '2026-12-02' }, TODAY)?.tone).toBe('warning')
    expect(dueState({ ...planned, scheduled_on: '2026-12-03' }, TODAY)?.tone).toBe('info')
  })

  it('says nothing for a done entry or one planned without a day', () => {
    expect(dueState({ ...planned, done_on: '2026-11-01' }, TODAY)).toBeNull()
    expect(dueState({ ...planned, scheduled_on: null }, TODAY)).toBeNull()
  })
})

describe('dueChip', () => {
  it('is red once the day has passed, amber today and until it comes', () => {
    expect(dueChip('2026-10-29', TODAY)).toEqual({ text: 'overdue 4 days', tone: 'danger' })
    expect(dueChip('2026-11-01', TODAY)).toEqual({ text: 'overdue 1 day', tone: 'danger' })
    expect(dueChip('2026-11-02', TODAY)).toEqual({ text: 'today', tone: 'warning' })
    expect(dueChip('2026-11-06', TODAY)).toEqual({ text: 'in 4 days', tone: 'warning' })
  })
})

describe('what a row and the header say', () => {
  it('names the day and the cost', () => {
    expect(entryMeta(planned)).toBe('7 Nov 2026 · ₴450')
    expect(entryMeta({ ...planned, done_on: '2026-11-01', cost: '45.50', currency: 'EUR' })).toBe(
      'Done 1 Nov 2026 · €45.50',
    )
    expect(entryMeta({ ...planned, scheduled_on: null, cost: null, currency: null })).toBe(
      'Planned, no date',
    )
  })

  it('sums what was spent per currency, never converted', () => {
    expect(spentText([])).toBe('')
    expect(
      spentText([
        { currency: 'UAH', total: '1500.00', entries: 2 },
        { currency: 'USD', total: '80.00', entries: 1 },
      ]),
    ).toBe('₴1,500 · $80 spent')
  })
})

describe('the form', () => {
  it('marks a planned entry done today and keeps the day it was planned for', () => {
    const draft = maintenanceDraft(planned, 'EUR', true, TODAY)
    expect(draft.done_on).toBe('2026-11-02')
    expect(draftBody(draft, TODAY)).toEqual({
      title: 'Заміна фільтра',
      notes: null,
      cost: '450.00',
      currency: 'UAH',
      scheduled_on: '2026-11-07',
      done_on: '2026-11-02',
    })
  })

  it('sends no done day for a planned entry, and a currency only with a cost', () => {
    const draft = maintenanceDraft({ ...planned, done_on: '2026-10-01' }, 'EUR', false, TODAY)
    draft.done = false
    draft.cost = ' 12,5 '
    expect(draftBody(draft, TODAY)).toMatchObject({ done_on: null, cost: '12.5', currency: 'UAH' })
    draft.cost = ''
    expect(draftBody(draft, TODAY)).toMatchObject({ cost: null, currency: null })
  })

  it('starts a new entry planned, in the workspace’s currency', () => {
    const draft = maintenanceDraft(null, 'PLN', false, TODAY)
    expect(draft).toMatchObject({ title: '', done: false, done_on: null, currency: 'PLN' })
    expect(draftErrors(draft)).toEqual({ title: 'Give it a name' })
    draft.title = 'Oil'
    draft.cost = '1.999'
    expect(draftErrors(draft)).toEqual({ cost: 'A cost like 49.90' })
  })

  it('counts as changed only what the user changed', () => {
    const start = maintenanceDraft(planned, 'EUR', false, TODAY)
    expect(draftChanged({ ...start }, start)).toBe(false)
    expect(draftChanged({ ...start, notes: '  ' }, start)).toBe(false)
    expect(draftChanged({ ...start, title: 'Other' }, start)).toBe(true)
    expect(draftChanged({ ...start, done: true }, start)).toBe(true)
    // A done entry's day moved: a change (closing asks first).
    const done = maintenanceDraft({ ...planned, done_on: '2026-11-01' }, 'EUR', false, TODAY)
    expect(draftChanged({ ...done, done_on: '2026-10-31' }, done)).toBe(true)
    // Another currency without a cost changes nothing that is saved.
    expect(draftChanged({ ...start, cost: '', currency: 'USD' }, { ...start, cost: '' })).toBe(
      false,
    )
  })
})

describe('history rows', () => {
  const entry = { id: planned.id, title: 'Заміна фільтра' }

  it('reads each maintenance event as a sentence', () => {
    expect(
      describeEvent({
        event_type: 'maintenance_added',
        payload: {
          maintenance: entry,
          cost: '450.00',
          currency: 'UAH',
          scheduled_on: '2026-11-07',
          done_on: null,
        },
      }),
    ).toEqual({
      kind: 'maintenance',
      title: 'Maintenance planned: Заміна фільтра',
      meta: 'for 7 Nov 2026 · ₴450',
    })
    expect(
      describeEvent({
        event_type: 'maintenance_added',
        payload: { maintenance: entry, cost: null, done_on: '2026-11-01' },
      }),
    ).toEqual({
      kind: 'maintenance',
      title: 'Maintenance logged: Заміна фільтра',
      meta: 'done 1 Nov 2026',
    })
    expect(
      describeEvent({
        event_type: 'maintenance_done',
        payload: {
          maintenance: entry,
          fields: ['done_on'],
          changes: { done_on: { from: null, to: '2026-11-02' } },
        },
      }),
    ).toEqual({
      kind: 'maintenance',
      title: 'Maintenance done: Заміна фільтра',
      meta: '2 Nov 2026',
    })
    expect(
      describeEvent({
        event_type: 'maintenance_updated',
        payload: { maintenance: entry, fields: ['cost', 'scheduled_on', 'notes'], changes: {} },
      }),
    ).toEqual({
      kind: 'maintenance',
      title: 'Maintenance changed: Заміна фільтра',
      meta: 'cost, planned day, notes',
    })
    expect(
      describeEvent({ event_type: 'maintenance_removed', payload: { maintenance: entry } }),
    ).toEqual({ kind: 'removed', title: 'Maintenance removed', meta: 'Заміна фільтра' })
  })
})
