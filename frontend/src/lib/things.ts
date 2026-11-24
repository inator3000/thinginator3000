import { parseLocalDate } from '@inator/ui-kit/v2'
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
 * The local calendar day an ISO value names. A pure date (`2026-02-03`) is
 * that day; a timestamp (`2026-02-02T22:30:00Z`) is the reader's day of that
 * moment, which east of UTC is often the day after its first ten characters.
 */
function localDay(value: string): Date | null {
  if (value.length > 10) {
    const at = new Date(value)
    if (!Number.isNaN(at.getTime())) {
      return new Date(at.getFullYear(), at.getMonth(), at.getDate())
    }
  }
  return parseLocalDate(value.slice(0, 10))
}

/** `3 Feb 2026` for an ISO date or timestamp, read as a local calendar day. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  const day = localDay(value)
  if (!day) return value
  return day.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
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
  let months = (today.getFullYear() - day.getFullYear()) * 12 + today.getMonth() - day.getMonth()
  if (today.getDate() < day.getDate()) months -= 1
  if (months < 1) return `${days}d ago`
  if (months < 12) return `${months}mo ago`
  return `${Math.floor(months / 12)}y ago`
}

/** Whole local days from `today` to the ISO date or timestamp; negative once it has passed. */
export function daysUntil(value: string, today: Date = new Date()): number {
  const day = localDay(value)
  if (!day) return Number.NaN
  const start = new Date(today.getFullYear(), today.getMonth(), today.getDate())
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

/** The one line under a Thing's name in lists: what it is, or how many. */
export function thingSubtitle(thing: MakerModel & { quantity: number }): string {
  const what = makerModelText(thing)
  if (thing.quantity <= 1) return what
  return what ? `${what} · ×${thing.quantity}` : `×${thing.quantity}`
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

/** `14:05` today, `Yesterday`, else the date. */
export function whenText(iso: string, now: Date = new Date()): string {
  const at = new Date(iso)
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  if (at.getTime() >= startOfToday) {
    return at.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
  }
  if (at.getTime() >= startOfToday - DAY_MS) return 'Yesterday'
  return at.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** What the Thing cost in all, as the totals count it: its price times its quantity. */
export function thingTotal(thing: Pick<ThingSummary, 'price' | 'currency' | 'quantity'>): string {
  if (thing.price === null) return ''
  return formatMoney(lineTotal(thing.price, thing.quantity), thing.currency)
}
