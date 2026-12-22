import {
  addLocalDays,
  calendarParts,
  formatDate as kitFormatDate,
  formatShortDay,
  formatTime,
  parseLocalDate,
  preferredTimeZone,
  todayKey,
} from '@inator3000/ui-kit/v2'
import type { PlaceNode, ThingRef, ThingStatus, ThingSummary } from '../api/contracts'
import { formatMoney, lineTotal } from './currency'

const DAY_MS = 86_400_000

export const STATUS_LABELS: Record<ThingStatus, string> = {
  owned: 'Owned',
  wanted: 'Wanted',
  gone: 'Gone',
}

export const STATUS_TONES: Record<ThingStatus, 'success' | 'warning' | 'neutral'> = {
  owned: 'success',
  wanted: 'warning',
  gone: 'neutral',
}

/**
 * The calendar day an ISO value names, as a local-midnight `Date`. A pure date
 * (`2026-02-03`) is that day; a timestamp (`2026-02-02T22:30:00Z`) is the day
 * of that moment on the page's zone's clock (the account's zone, else the
 * browser's), which east of UTC is often the day after its first ten characters.
 */
function localDay(value: string): Date | null {
  if (value.length > 10) {
    const at = new Date(value)
    if (!Number.isNaN(at.getTime())) return parseLocalDate(zoneDayKey(at))
  }
  return parseLocalDate(value.slice(0, 10))
}

/** The day `now` is on the page's zone's clock, as a local-midnight `Date`. */
function zoneDay(now: Date): Date {
  return parseLocalDate(todayKey(now)) as Date
}

/**
 * An ISO date or timestamp in the account's date format (Settings → Account →
 * Preferences: `3 Feb 2026`, `03.02.2026`, `2026-02-03` or the browser's own).
 * A pure date is that day; a timestamp is the day of that moment on the
 * account's zone's clock (the browser's unless it chose one).
 */
export function formatDate(value: string | null | undefined): string {
  return kitFormatDate(value, { empty: '' })
}

/** How long ago an ISO day or moment was, short: "today", "3d ago", "5mo ago", "2y ago";
 * whole days, then whole calendar months, then whole years. Nothing for a day
 * still to come or one that cannot be read. */
export function agoText(value: string | null | undefined, today: Date = new Date()): string {
  if (!value) return ''
  const day = localDay(value)
  if (!day) return ''
  const days = -daysUntil(value, today)
  if (days < 0) return ''
  if (days === 0) return 'today'
  const on = zoneDay(today)
  let months = (on.getFullYear() - day.getFullYear()) * 12 + on.getMonth() - day.getMonth()
  if (on.getDate() < day.getDate()) months -= 1
  if (months < 1) return `${days}d ago`
  if (months < 12) return `${months}mo ago`
  return `${Math.floor(months / 12)}y ago`
}

/** Whole days from `today` (its day on the page's zone's clock) to the ISO date or timestamp; negative once it has passed. */
export function daysUntil(value: string, today: Date = new Date()): number {
  const day = localDay(value)
  if (!day) return Number.NaN
  const start = zoneDay(today)
  return Math.round((day.getTime() - start.getTime()) / DAY_MS)
}

export type WarrantyState = { days: number; text: string; tone: 'success' | 'warning' | 'neutral' }

/** A new workspace's "ends soon" window; each workspace may set its own in Settings. */
export const WARRANTY_SOON_DAYS = 30

/**
 * How a warranty end reads: green with time left, amber within `soonDays`
 * (the workspace's "ends soon"), grey once over.
 */
export function warrantyState(
  until: string | null | undefined,
  today?: Date,
  soonDays: number = WARRANTY_SOON_DAYS,
): WarrantyState | null {
  if (!until) return null
  const days = daysUntil(until, today)
  if (Number.isNaN(days)) return null
  if (days < 0) {
    const ago = -days
    return { days, text: `ended ${ago} ${ago === 1 ? 'day' : 'days'} ago`, tone: 'neutral' }
  }
  if (days === 0) return { days, text: 'ends today', tone: 'warning' }
  return {
    days,
    text: `${days} ${days === 1 ? 'day' : 'days'} left`,
    tone: days <= soonDays ? 'warning' : 'success',
  }
}

export function pathText(path: readonly ThingRef[]): string {
  return path.map((step) => step.name).join(' › ')
}

/** Where a Thing lives below `within`, the Thing whose own page lists it:
    nothing for one directly in it, the whole path for one not in it at all. */
export function pathBelow(path: readonly ThingRef[], within?: string): readonly ThingRef[] {
  const at = within ? path.findIndex((step) => step.id === within) : -1
  return at < 0 ? path : path.slice(at + 1)
}

type PlaceTreeNode = Pick<PlaceNode, 'id' | 'name' | 'parent_id'>

/** A place picker's options, in the tree's order, each labelled with its path (`Garage › Rack`). */
export function placePathOptions(
  nodes: readonly PlaceTreeNode[],
): { label: string; value: string }[] {
  const byId = new Map(nodes.map((node) => [node.id, node]))
  const label = (id: string) => {
    const parts: string[] = []
    for (
      let node = byId.get(id);
      node;
      node = node.parent_id ? byId.get(node.parent_id) : undefined
    ) {
      parts.unshift(node.name)
    }
    return parts.join(' › ')
  }
  return nodes.map((node) => ({ label: label(node.id), value: node.id }))
}

type MakerModel = {
  manufacturer?: string | null
  model?: string | null
  /** The workspace's built-in fields its pages leave out. */
  hidden_fields?: readonly string[]
}

/** What a Thing is: maker and model, those the workspace shows. */
function makerModelText(thing: MakerModel): string {
  const hidden = thing.hidden_fields ?? []
  return (['manufacturer', 'model'] as const)
    .filter((column) => !hidden.includes(column))
    .map((column) => thing[column])
    .filter((part): part is string => !!part)
    .join(' · ')
}

/** How many, as a Thing's mark says it: ×3 for more than one, Out of stock
 * for none (the Thing stays where it is); one says nothing. */
export function quantityMark(quantity: number): string {
  if (quantity === 0) return 'Out of stock'
  return quantity > 1 ? `×${quantity}` : ''
}

/** The one line under a Thing's name in lists: what it is, or how many. */
export function thingSubtitle(thing: MakerModel & { quantity: number }): string {
  const what = makerModelText(thing)
  const mark = thing.quantity === 0 ? 'out of stock' : quantityMark(thing.quantity)
  if (!mark) return what
  return what ? `${what} · ${mark}` : quantityMark(thing.quantity)
}

/** "N incl. nested": every Thing below, at any depth, not just the direct ones. */
export function nestedText(count: number): string {
  return `${count} incl. nested`
}

export function insideText(count: number): string {
  return count ? `${count} inside` : ''
}

export const STATUS_NOTE_MAX = 500

/** What the "Why?" of a change of status suggests, by the status it changes to. */
export function statusNotePlaceholder(status: ThingStatus): string {
  if (status === 'gone') return 'Sold, given away, broke…'
  if (status === 'wanted') return 'Lost it, want a new one…'
  return 'Bought it, found it…'
}

export const DOCUMENT_KIND_LABELS: Record<string, string> = {
  manual: 'Manual',
  receipt: 'Receipt',
  warranty: 'Warranty',
  other: 'Other',
}

/** The `yyyy-MM-dd` of a moment on the page's zone's clock (the account's zone, else the browser's). */
export function zoneDayKey(at: Date): string {
  const parts = calendarParts(at, preferredTimeZone())
  return `${String(parts.year).padStart(4, '0')}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')}`
}

/**
 * A Recently added tile's badge: `Today`, else the short day (`24 Oct`);
 * today on the page's zone's clock, as `whenText` and the kit's headings count it.
 */
export function addedText(iso: string, now: Date = new Date()): string {
  const at = new Date(iso)
  if (!Number.isNaN(at.getTime()) && zoneDayKey(at) === todayKey(now)) return 'Today'
  return formatShortDay(iso)
}

/**
 * `14:05` (or `2:05 PM`, as the account writes times) today, `Yesterday`,
 * else the date; today and yesterday on the page's zone's clock (the
 * account's zone, else the browser's), the day the kit's headings call Today.
 */
export function whenText(iso: string, now: Date = new Date()): string {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return formatDate(iso)
  const day = zoneDayKey(at)
  const today = todayKey(now)
  if (day === today) return formatTime(at)
  if (day === addLocalDays(today, -1)) return 'Yesterday'
  return formatDate(iso)
}

/** The pieces there are now at the price of one, as a list's Price shows and sorts them.
 * Not what was paid: that is its purchases (the server's totals). */
export function thingTotal(thing: Pick<ThingSummary, 'price' | 'currency' | 'quantity'>): string {
  if (thing.price === null) return ''
  return formatMoney(lineTotal(thing.price, thing.quantity), thing.currency)
}
