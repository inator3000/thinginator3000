import type { Purchase, PurchaseInput, PurchasePatch, PurchaseStats } from '../api/contracts'
import { formatMoney } from './currency'
import { linkError } from './links'
import { dayKey } from './maintenance'

/** What the price field holds: what one cost, or what they all cost together. */
type PriceBasis = 'unit' | 'total'

export type PurchaseDraft = {
  purchased_at: string | null
  vendor: string
  link: string
  quantity: string
  price: string
  basis: PriceBasis
  currency: string
  receipt_file_id: string | null
  /** A new purchase only: add its quantity to the Thing's. */
  add_to_stock: boolean
}

/** A price the form takes: `149.99` or `149,99`. */
const PRICE = /^\d{1,12}([.,]\d{1,2})?$/
/** A whole number of them, 1 to a million. */
const QUANTITY = /^[1-9]\d{0,6}$/
const QUANTITY_MAX = 1_000_000

/**
 * A new purchase's draft. `latest`: the Thing's latest purchase, whose vendor,
 * link, price of one and currency "Buy more" starts from (quantity 1, today).
 * "Buy more" is more of it: its quantity goes into the stock (the box can be
 * unticked; a Thing's one purchase is recorded in its own form instead).
 */
export function newPurchaseDraft(
  latest: Purchase | null,
  defaultCurrency: string,
  today: Date = new Date(),
): PurchaseDraft {
  return {
    purchased_at: dayKey(today),
    vendor: latest?.vendor ?? '',
    link: latest?.link ?? '',
    quantity: '1',
    price: latest?.unit_price ?? '',
    basis: 'unit',
    currency: latest?.currency ?? defaultCurrency,
    receipt_file_id: null,
    add_to_stock: true,
  }
}

/** A purchase's own draft, its price as it is stored: what they all cost. */
export function editPurchaseDraft(purchase: Purchase, defaultCurrency: string): PurchaseDraft {
  return {
    purchased_at: purchase.purchased_at,
    vendor: purchase.vendor ?? '',
    link: purchase.link ?? '',
    quantity: String(purchase.quantity),
    price: purchase.quantity === 1 ? (purchase.unit_price ?? '') : (purchase.total ?? ''),
    basis: purchase.quantity === 1 ? 'unit' : 'total',
    currency: purchase.currency ?? defaultCurrency,
    receipt_file_id: purchase.receipt_file_id,
    add_to_stock: false,
  }
}

export type PurchaseErrors = { quantity?: string; price?: string; link?: string }

export function purchaseErrors(draft: PurchaseDraft): PurchaseErrors {
  const errors: PurchaseErrors = {}
  const quantity = draft.quantity.trim()
  if (!QUANTITY.test(quantity) || Number(quantity) > QUANTITY_MAX) {
    errors.quantity = '1 to 1,000,000'
  }
  const price = draft.price.trim()
  if (price && !PRICE.test(price)) errors.price = 'A price like 49.90'
  const link = linkError(draft.link)
  if (link) errors.link = link
  return errors
}

/** The draft's price, `.` for a decimal comma; null when none is typed. */
function priceText(draft: PurchaseDraft): string | null {
  const price = draft.price.trim()
  return price ? price.replace(',', '.') : null
}

/**
 * The other side of the price, as the form shows it under the field: what
 * one cost when the total is typed, what they all cost when one's is. Empty
 * with one of them, or a price or quantity it cannot read.
 */
export function otherPriceText(draft: PurchaseDraft): string {
  const price = priceText(draft)
  const quantity = Number(draft.quantity.trim())
  if (!price || purchaseErrors(draft).price || !QUANTITY.test(draft.quantity.trim())) return ''
  if (quantity === 1) return ''
  const cents = Math.round(Number(price) * 100)
  if (draft.basis === 'total') {
    return `${formatMoney((Math.round(cents / quantity) / 100).toFixed(2), draft.currency)} each`
  }
  return `${formatMoney(((cents * quantity) / 100).toFixed(2), draft.currency)} in total`
}

function base(draft: PurchaseDraft) {
  const price = priceText(draft)
  return {
    purchased_at: draft.purchased_at,
    vendor: draft.vendor.trim() || null,
    link: draft.link.trim() || null,
    quantity: Number(draft.quantity.trim()),
    receipt_file_id: draft.receipt_file_id,
    total: draft.basis === 'total' ? price : null,
    unit_price: draft.basis === 'unit' ? price : null,
    currency: price ? draft.currency : null,
  }
}

/** What a new purchase saves: its price as typed, the other side follows on the server. */
export function addBody(draft: PurchaseDraft): PurchaseInput {
  const { total, unit_price, ...rest } = base(draft)
  return {
    ...rest,
    ...(total !== null ? { total } : {}),
    ...(unit_price !== null ? { unit_price } : {}),
    add_to_stock: draft.add_to_stock,
  }
}

/** What an edit saves: every field, the price as typed (none clears it). */
export function patchBody(draft: PurchaseDraft): PurchasePatch {
  const { total, unit_price, ...rest } = base(draft)
  if (unit_price !== null) return { ...rest, unit_price }
  return { ...rest, total }
}

/** `2 × €7 = €14`, `€14` for one, or nothing without a price. */
export function purchasePriceText(purchase: Purchase): string {
  const total = formatMoney(purchase.total, purchase.currency)
  if (!total) return ''
  if (purchase.quantity === 1) return total
  return `${purchase.quantity} × ${formatMoney(purchase.unit_price, purchase.currency)} = ${total}`
}

/**
 * The lines under the list: the average price of one and the cheapest, one
 * per currency bought in at least twice (one price is no average).
 */
export function statsLines(
  stats: readonly PurchaseStats[],
): { average: string; cheapest: string }[] {
  return stats
    .filter((line) => line.purchases >= 2)
    .map((line) => ({
      average: formatMoney(line.average_unit_price, line.currency),
      cheapest: [line.cheapest.vendor, formatMoney(line.cheapest.unit_price, line.currency)]
        .filter(Boolean)
        .join(' for '),
    }))
}
