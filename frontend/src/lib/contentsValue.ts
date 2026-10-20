import type { ContentsValue, CurrencyTotal } from '../api/contracts'
import { formatMoney } from './currency'

/** `₴14,340 + $89`: one total per currency, never converted. */
export function moneyText(lines: CurrencyTotal[]): string {
  return lines.map((line) => formatMoney(line.total, line.currency)).join(' + ')
}

/** Whether a Thing holds anything the value chip can speak of. */
export function hasContentsValue(value: ContentsValue | null | undefined): value is ContentsValue {
  return !!value && (value.total.length > 0 || value.unpriced > 0)
}

export function unpricedText(count: number): string {
  return count ? `${count} without price` : ''
}
