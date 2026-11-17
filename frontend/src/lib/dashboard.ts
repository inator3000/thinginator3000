import type { DashboardCard, DashboardCardResult } from '../api/contracts'
import { formatMoney } from './currency'

/** A built-in card's key, as the layout names it. */
export type BuiltinKey = NonNullable<DashboardCard['builtin_key']>

/** The built-in cards in the order a workspace that saved no layout sees them. */
const DEFAULT_ORDER: readonly BuiltinKey[] = [
  'counts',
  'recently_added',
  'places',
  'paid',
  'warranties_ending',
  'maintenance_due',
  'needs_attention',
  'classes',
]

const BUILTIN_TITLES: Record<BuiltinKey, string> = {
  counts: 'Counts',
  recently_added: 'Recently added',
  places: 'Places',
  paid: 'What it cost',
  warranties_ending: 'Warranties ending',
  maintenance_due: 'Maintenance due',
  needs_attention: 'Needs attention',
  classes: 'Classes',
}

/** The cards from lists a dashboard holds at most (the server's cap). */
export const MAX_LIST_CARDS = 12

/** The dashboard as every built-in card in the built-in order, all shown. */
export function defaultCards(): DashboardCard[] {
  return DEFAULT_ORDER.map((key) => ({ key, kind: 'builtin', builtin_key: key, hidden: false }))
}

/** What a card is called in Customize: a list card's title, a built-in card's name. */
export function cardTitle(card: DashboardCard): string {
  if (card.kind === 'builtin' && card.builtin_key) return BUILTIN_TITLES[card.builtin_key]
  return card.title ?? card.list?.name ?? 'Card'
}

/**
 * Which column a card takes from 1024px: the wide main one (tiles and rows
 * of Things, and the counts) or the narrow side one (totals, short lists).
 * The default order puts Recently added and Places beside the rest, as the
 * dashboard always looked. A phone shows the main column's cards, then the
 * side one's.
 */
export function column(card: DashboardCard): 'main' | 'side' {
  if (card.kind === 'list') return card.aggregate === 'top' ? 'main' : 'side'
  return card.builtin_key === 'counts' ||
    card.builtin_key === 'recently_added' ||
    card.builtin_key === 'places'
    ? 'main'
    : 'side'
}

/**
 * `order` with the cards of `group` (keys, in their order in `order`) put
 * in a new order, the one with the card at `from` (in `group`) moved to
 * `to`; every other card keeps its place. A column's cards move among
 * themselves without passing the other column's.
 */
export function moveWithin(
  order: readonly string[],
  group: readonly string[],
  from: number,
  to: number,
): string[] {
  const moved = [...group]
  const [card] = moved.splice(from, 1)
  if (card === undefined) return [...order]
  moved.splice(Math.max(0, Math.min(to, moved.length)), 0, card)
  const members = new Set(group)
  let next = 0
  return order.map((key) => (members.has(key) ? (moved[next++] ?? key) : key))
}

/** "9 things", "1 thing". */
export function thingsText(count: number): string {
  return count === 1 ? '1 thing' : `${count} things`
}

/** A number as a card shows it: grouped, at most two decimals. */
export function numberText(value: string | number, unit?: string | null): string {
  const number = Number(value)
  const text = Number.isFinite(number)
    ? new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 }).format(number)
    : String(value)
  return unit ? `${text} ${unit}` : text
}

/** How many of a card's Things the total or average counts: "7 of 9 with a value". */
export function valuedText(result: DashboardCardResult, price: boolean): string {
  const things = result.things ?? 0
  const valued = result.valued ?? 0
  if (valued === things) return `of ${thingsText(things)}`
  if (price) {
    const without = things - valued
    return `of ${thingsText(things)} · ${without} without a price`
  }
  return `${valued} of ${things} with a value`
}

/** The money lines of a price card: "€1,240", one per currency, the default first. */
export function moneyLines(result: DashboardCardResult): string[] {
  return (result.lines ?? []).map((line) => formatMoney(line.amount, line.currency))
}

/** The value of a top row: its price, or the number with the field's unit. */
export function rowValueText(
  row: NonNullable<DashboardCardResult['rows']>[number],
  unit?: string | null,
): string {
  return row.currency ? formatMoney(row.value, row.currency) : numberText(row.value, unit)
}

/** The body of `PUT /dashboard/layout` from the order and the hidden cards. */
export function layoutBody(order: readonly string[], hidden: ReadonlySet<string>) {
  return { order: [...order], hidden: order.filter((key) => hidden.has(key)) }
}
