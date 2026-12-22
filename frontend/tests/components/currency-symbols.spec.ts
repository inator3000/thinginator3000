// Money says which currency it is in: dollars of three countries do not all read `$`.
import { expect, it } from 'vitest'
import { formatMoney } from '../../src/lib/currency'

it('gives each currency its own sign', () => {
  const shown = ['USD', 'CAD', 'AUD', 'NZD', 'JPY', 'CNY', 'SEK', 'NOK', 'DKK', 'GBP', 'EGP'].map(
    (code) => formatMoney(5, code),
  )
  expect(new Set(shown).size).toBe(shown.length)
})
it('keeps the short sign of the common ones, and of one no other shares', () => {
  expect(formatMoney(320, 'USD')).toBe('$320')
  expect(formatMoney('399.99', 'EUR')).toBe('€399.99')
  expect(formatMoney(12000, 'UAH')).toBe('₴12,000')
  expect(formatMoney(5, 'CAD')).toBe('CA$5')
  expect(formatMoney(5, 'TRY')).toBe('₺5')
})
