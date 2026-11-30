// What the Things pages say about a Thing, and what the edit form sends: an edit
// sends only the fields it changed (a stale form must not overwrite the rest),
// and history rows read as sentences rather than field dumps.
import { describe, expect, it } from 'vitest'
import type { Thing } from '../../src/api/contracts'
import {
  createPayload,
  draftErrors,
  draftFrom,
  emptyDraft,
  patchPayload,
} from '../../src/lib/thingForm'
import { currencyChoices, formatMoney, lineTotal } from '../../src/lib/currency'
import { describeEvent } from '../../src/lib/thingEvents'
import { thingSubtitle, warrantyState } from '../../src/lib/things'

const monitor: Thing = {
  id: '019f0000-0000-7000-8000-000000000001',
  parent_id: '019f0000-0000-7000-8000-000000000002',
  name: 'LG 27GP850-B',
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'LG',
  model: '27GP850-B',
  serial_number: '0123',
  purchased_at: '2026-02-03',
  price: '399.90',
  currency: 'EUR',
  vendor: 'Rozetka',
  warranty_until: '2028-02-03',
  tags: ['desk', 'monitor'],
  notes: 'Main monitor',
  path: [],
  children_count: 0,
  descendants_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  applied_classes: [],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: true,
  slot: null,
  created_at: '2026-02-03T10:00:00Z',
  updated_at: '2026-02-03T10:00:00Z',
}

describe('the edit form', () => {
  it('sends nothing for an untouched Thing', () => {
    expect(patchPayload(draftFrom(monitor, 'UAH'), monitor)).toEqual({})
  })

  it('sends only the fields that changed, cleared ones as null', () => {
    const draft = {
      ...draftFrom(monitor, 'UAH'),
      vendor: '  ',
      price: '399.9',
      serial_number: '123',
    }
    expect(patchPayload(draft, monitor)).toEqual({ vendor: null, serial_number: '123' })
  })

  it('sends the currency with a new price', () => {
    const draft = { ...draftFrom(monitor, 'UAH'), price: '420,50', currency: 'uah' }
    expect(patchPayload(draft, monitor)).toEqual({ price: '420.50', currency: 'UAH' })
  })

  it('prices a new Thing in the workspace default unless another currency is picked', () => {
    const priced = { ...emptyDraft('UAH'), name: 'Kettle', price: '1200' }
    expect(createPayload(priced, null)).toMatchObject({ price: '1200', currency: 'UAH' })
    expect(createPayload({ ...priced, currency: 'PLN' }, null)).toMatchObject({ currency: 'PLN' })
  })

  it('offers the workspace default for a price added to an unpriced Thing', () => {
    const lamp: Thing = { ...monitor, price: null, currency: null }
    const draft = { ...draftFrom(lamp, 'UAH'), price: '15' }
    expect(patchPayload(draft, lamp)).toEqual({ price: '15', currency: 'UAH' })
  })

  it('creates with blanks as nulls and no currency without a price', () => {
    const payload = createPayload(
      emptyDraft('EUR', { name: ' Drill ', tags: [' tools ', ''] }),
      null,
    )
    expect(payload).toMatchObject({
      name: 'Drill',
      parent_id: null,
      price: null,
      currency: null,
      manufacturer: null,
      tags: ['tools'],
    })
  })

  it('sends no name for a thing left unnamed, and clearing a typed one names it automatically', () => {
    expect(createPayload(emptyDraft('EUR', { name: '  ' }), null)).toMatchObject({ name: null })
    const auto: Thing = { ...monitor, name: 'Display Dell U2720Q', name_is_auto: true }
    const untouched = draftFrom(auto, 'EUR')
    expect(untouched.name).toBe('')
    expect(patchPayload(untouched, auto)).toEqual({})
    expect(patchPayload({ ...untouched, name: 'Desk monitor' }, auto)).toEqual({
      name: 'Desk monitor',
    })
    const typed: Thing = { ...monitor, name_is_auto: false }
    expect(patchPayload({ ...draftFrom(typed, 'EUR'), name: ' ' }, typed)).toEqual({ name: null })
  })

  it('names what keeps a draft from saving', () => {
    // No name is no problem: its class's template names it.
    expect(draftErrors(emptyDraft('EUR', { name: ' ', quantity: -1, price: '12.345' }))).toEqual({
      quantity: '0 or more',
      price: 'A price like 149.99',
    })
    expect(draftErrors(emptyDraft('EUR', { name: 'Lamp', price: '20', currency: 'E' }))).toEqual({
      currency: 'Pick a currency',
    })
  })
})

describe('list rows', () => {
  it('still say how many there are, with or without maker and model', () => {
    expect(thingSubtitle({ manufacturer: null, model: null, quantity: 3 })).toBe('×3')
    expect(thingSubtitle({ manufacturer: 'LG', model: '27GP850-B', quantity: 2 })).toBe(
      'LG · 27GP850-B · ×2',
    )
    expect(thingSubtitle({ manufacturer: 'LG', model: null, quantity: 1 })).toBe('LG')
  })

  it('say a Thing at 0 is out of stock', () => {
    expect(thingSubtitle({ manufacturer: null, model: null, quantity: 0 })).toBe('Out of stock')
    expect(thingSubtitle({ manufacturer: 'M5Stack', model: 'Atom Lite', quantity: 0 })).toBe(
      'M5Stack · Atom Lite · out of stock',
    )
    expect(draftErrors(emptyDraft('EUR', { name: 'Fuse', quantity: 0 }))).toEqual({})
  })
})

describe('warranty', () => {
  const today = new Date(2026, 9, 19)

  it('is green with time left, amber within 30 days by default, grey once over', () => {
    expect(warrantyState('2027-10-19', today)).toEqual({
      days: 365,
      text: '365 days left',
      tone: 'success',
    })
    expect(warrantyState('2026-11-02', today)).toEqual({
      days: 14,
      text: '14 days left',
      tone: 'warning',
    })
    expect(warrantyState('2026-10-19', today)?.text).toBe('ends today')
    expect(warrantyState('2026-10-18', today)).toEqual({
      days: -1,
      text: 'ended 1 day ago',
      tone: 'neutral',
    })
    expect(warrantyState(null, today)).toBeNull()
  })
})

describe('money', () => {
  it('drops cents only from whole amounts', () => {
    expect(formatMoney('1849.00', 'EUR')).toBe('€1,849')
    expect(formatMoney('399.90', 'EUR')).toBe('€399.90')
    expect(formatMoney(null, 'EUR')).toBe('')
  })

  it('multiplies a price by its quantity to the cent', () => {
    expect(lineTotal('4199.00', 3)).toBe('12597.00')
    expect(lineTotal('0.1', 3)).toBe('0.30')
    expect(lineTotal('19.99', 1)).toBe('19.99')
    // Past what a float holds exactly: the API's largest price times its largest quantity.
    expect(lineTotal('999999999999.99', 1_000_000)).toBe('999999999999990000.00')
    expect(lineTotal('not a price', 2)).toBe('')
  })

  it('shows each currency with its own symbol', () => {
    expect(formatMoney('12000', 'UAH')).toBe('₴12,000')
    expect(formatMoney('320', 'USD')).toBe('$320')
    expect(formatMoney('49.5', 'PLN')).toBe('zł\u00a049.50')
    expect(formatMoney('10', 'CHF')).toBe('CHF\u00a010')
  })

  it('offers the common currencies first, then every other code once', () => {
    const choices = currencyChoices()
    const common = choices.filter((choice) => choice.group === 'Common')
    expect(common.map((choice) => choice.value)).toEqual([
      'UAH',
      'EUR',
      'USD',
      'PLN',
      'GBP',
      'CHF',
      'CZK',
    ])
    expect(choices.slice(0, common.length)).toEqual(common)
    const rest = choices.slice(common.length)
    expect(rest.every((choice) => choice.group === 'All currencies')).toBe(true)
    const codes = rest.map((choice) => choice.value)
    expect(codes).toContain('JPY')
    expect(codes).not.toContain('EUR')
    expect(new Set(codes).size).toBe(codes.length)
  })

  it('keeps a stored code the list does not know choosable', () => {
    const first = currencyChoices('XQQ').find((choice) => choice.group === 'All currencies')
    expect(first?.value).toBe('XQQ')
  })
})

describe('history rows', () => {
  it('tells a move, including one caused by deleting the old place', () => {
    expect(
      describeEvent({
        event_type: 'moved',
        payload: { from: { id: 'a', name: 'Desk' }, to: { id: 'b', name: 'Office' } },
      }),
    ).toEqual({ kind: 'moved', title: 'Moved to Office', meta: 'from Desk' })
    expect(
      describeEvent({
        event_type: 'moved',
        payload: { from: { id: 'a', name: 'Desk' }, to: null, reason: 'parent_deleted' },
      }),
    ).toEqual({ kind: 'moved', title: 'Moved to the top level', meta: 'Desk was deleted' })
  })

  it('shows a single change with its old and new value', () => {
    expect(
      describeEvent({
        event_type: 'updated',
        payload: {
          fields: ['warranty_until'],
          changes: { warranty_until: { from: null, to: '2027-01-01' } },
        },
      }),
    ).toEqual({ kind: 'edited', title: 'Set warranty: 1 Jan 2027', meta: '' })
  })

  it('lists several changed fields, and tag changes as + and −', () => {
    expect(
      describeEvent({
        event_type: 'updated',
        payload: { fields: ['notes', 'vendor'], changes: { vendor: { from: 'A', to: 'B' } } },
      }),
    ).toEqual({ kind: 'edited', title: 'Edited 2 fields', meta: 'notes, shop' })
    expect(
      describeEvent({
        event_type: 'updated',
        payload: { fields: ['tags'], changes: {}, tags: { added: ['winter'], removed: ['old'] } },
      }).meta,
    ).toBe('+winter −old')
  })

  it('tells what happened to the things inside a deleted one', () => {
    expect(
      describeEvent({
        event_type: 'child_deleted',
        payload: {
          child: { id: 'x', name: 'Box' },
          children: 'delete_subtree',
          moved_children: 0,
          deleted_descendants: 3,
        },
      }),
    ).toEqual({ kind: 'removed', title: 'Deleted Box', meta: '3 inside deleted with it' })
    expect(
      describeEvent({ event_type: 'status_changed', payload: { from: 'owned', to: 'gone' } }),
    ).toEqual({ kind: 'status', title: 'Marked gone', meta: 'was owned' })
  })
})
