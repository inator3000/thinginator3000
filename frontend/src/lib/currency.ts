import type { FormSelectOption } from '@inator/ui-kit'

/** Offered first, in this order; every other ISO 4217 code follows A–Z. */
const COMMON_CURRENCIES = ['UAH', 'EUR', 'USD', 'PLN', 'GBP', 'CHF', 'CZK'] as const

const LOCALE = 'en-GB'
const CODE = /^[A-Z]{3}$/

function knownCodes(): string[] {
  try {
    return Intl.supportedValuesOf('currency')
  } catch {
    return []
  }
}

function currencyName(code: string): string {
  try {
    return new Intl.DisplayNames([LOCALE], { type: 'currency' }).of(code) ?? code
  } catch {
    return code
  }
}

function currencySymbol(code: string): string {
  try {
    return (
      new Intl.NumberFormat(LOCALE, {
        style: 'currency',
        currency: code,
        currencyDisplay: 'narrowSymbol',
      })
        .formatToParts(0)
        .find((part) => part.type === 'currency')?.value ?? code
    )
  } catch {
    return code
  }
}

function option(code: string) {
  const symbol = currencySymbol(code)
  const name = currencyName(code)
  const label = symbol === code ? `${code} · ${name}` : `${code} · ${symbol} · ${name}`
  return { value: code, label }
}

/**
 * The currency select's options: the common ones, then every ISO 4217 code.
 * A code the list lacks (`current`, a price saved elsewhere) stays choosable.
 */
/** The common codes, then every other known one; `current` is kept even when unknown. */
function currencyLists(current?: string | null): { common: string[]; rest: string[] } {
  const common: string[] = [...COMMON_CURRENCIES]
  const rest = knownCodes()
    .filter((code) => !common.includes(code))
    .sort()
  if (current && CODE.test(current) && !common.includes(current) && !rest.includes(current)) {
    rest.unshift(current)
  }
  return { common, rest }
}

export function currencyOptions(current?: string | null): FormSelectOption[] {
  const { common, rest } = currencyLists(current)
  return [
    { type: 'group', label: 'Common', key: 'common', children: common.map(option) },
    { type: 'group', label: 'All currencies', key: 'all', children: rest.map(option) },
  ]
}

/** One choice of the kit's v2 `ComboBox`, under its group's heading. */
export type CurrencyChoice = { value: string; label: string; group: string }

/** The same choices as `currencyOptions`, for the kit's v2 `ComboBox`: one list, grouped by heading. */
export function currencyChoices(current?: string | null): CurrencyChoice[] {
  const { common, rest } = currencyLists(current)
  return [
    ...common.map((code) => ({ ...option(code), group: 'Common' })),
    ...rest.map((code) => ({ ...option(code), group: 'All currencies' })),
  ]
}

/** `₴12,000`, `€399.99`, `$320`: the currency's symbol, cents only when there are any. */
export function formatMoney(
  amount: string | number | null | undefined,
  currency: string | null | undefined,
): string {
  if (amount === null || amount === undefined || amount === '') return ''
  const value = Number(amount)
  if (!Number.isFinite(value)) return String(amount)
  const whole = Number.isInteger(value)
  try {
    return new Intl.NumberFormat(LOCALE, {
      style: 'currency',
      currency: currency || 'EUR',
      currencyDisplay: 'narrowSymbol',
      minimumFractionDigits: whole ? 0 : 2,
      maximumFractionDigits: 2,
    }).format(value)
  } catch {
    return `${amount} ${currency ?? ''}`.trim()
  }
}

const AMOUNT = /^(\d+)(?:\.(\d{1,2}))?$/

/**
 * What `quantity` pieces at `price` (what one cost) come to, exact to the
 * cent: `lineTotal('4199.00', 3)` is `'12597.00'`. Empty for a price it
 * cannot read. Shown through `formatMoney`, which rounds past 2^53 cents.
 */
export function lineTotal(price: string, quantity: number): string {
  const match = AMOUNT.exec(price.trim())
  if (!match || !Number.isSafeInteger(quantity) || quantity < 0) return ''
  const cents =
    (BigInt(match[1]) * 100n + BigInt((match[2] ?? '').padEnd(2, '0'))) * BigInt(quantity)
  return `${cents / 100n}.${(cents % 100n).toString().padStart(2, '0')}`
}
