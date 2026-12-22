// What the forms check and tidy before the server does: a purchase's quantity
// and price, the count behind "Also mark the N things inside", an order of
// photos already saved, tags typed twice, and an amount there is none of.
import { beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({ insideCount: vi.fn(), insideCountBySearch: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { editOf, emptyForm } from '../../src/lib/bulkEdit'
import { formatMoney } from '../../src/lib/currency'
import { savedOrder } from '../../src/lib/photoList'
import { newPurchaseDraft, purchaseErrors } from '../../src/lib/purchases'
import { useInsideCount } from '../../src/lib/statusInside'

describe('a purchase', () => {
  const errors = (typed: { quantity?: string; price?: string }) =>
    purchaseErrors({ ...newPurchaseDraft(null, 'EUR'), ...typed })

  it('takes a quantity from 1 to 1,000,000, whole', () => {
    for (const quantity of ['1', '1000000']) expect(errors({ quantity }), quantity).toEqual({})
    for (const quantity of ['', '0', '1.5', 'two', '1000001', '9999999']) {
      expect(errors({ quantity }), quantity).toEqual({ quantity: '1 to 1,000,000' })
    }
  })
  it('takes a price with a point or a comma, or none', () => {
    for (const price of ['', '49', '49.90', '49,9']) expect(errors({ price }), price).toEqual({})
    for (const price of ['49.901', '-1', '1 000', 'free']) {
      expect(errors({ price }), price).toEqual({ price: 'A price like 49.90' })
    }
  })
})

describe('how many things are inside', () => {
  const answers: ((count: number) => void)[] = []
  beforeEach(() => {
    answers.length = 0
    const later = () => new Promise((yes) => answers.push((count) => yes({ count })))
    api.insideCount.mockImplementation(later)
    api.insideCountBySearch.mockImplementation(later)
  })

  it('a count that answers after a newer one leaves it alone', async () => {
    const inside = useInsideCount()
    const first = inside.ask(['a'], 'gone')
    const second = inside.ask(['b'], 'gone')
    answers[1]?.(7)
    expect(await second).toBe(7)
    answers[0]?.(3)
    expect(await first).toBe(0)
    expect(inside.count.value).toBe(7)
  })
  it('nor does one of a whole search, or one whose question was closed', async () => {
    const inside = useInsideCount()
    const search = inside.askBySearch({ q: 'tag:x' }, [], 'gone')
    inside.forget()
    answers[0]?.(3)
    expect(await search).toBe(0)
    expect(inside.count.value).toBe(0)
  })
})

it('an order of photos that is the one saved already is not sent', () => {
  expect(savedOrder(['a', 'b'], new Map(), [], ['a', 'b', 'c'])).toBeNull()
  expect(savedOrder(['new', 'a'], new Map([['new', 'b']]), [], ['a', 'b'])).toEqual(['b', 'a'])
})
it('a tag typed twice is added once, whatever its case', () => {
  const form = emptyForm(null)
  form.addTags = 'Blue, blue , red'
  expect(editOf(form).add_tags).toEqual(['Blue', 'red'])
})
it('no amount is no text, not zero', () => {
  expect([null, undefined, ''].map((amount) => formatMoney(amount, 'EUR'))).toEqual(['', '', ''])
  expect(formatMoney(0, 'EUR')).toBe('€0')
})
