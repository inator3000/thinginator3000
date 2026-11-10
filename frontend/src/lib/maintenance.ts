import { localDateKey } from '@inator/ui-kit/v2'
import type { MaintenanceEntry, MaintenanceSpent } from '../api/contracts'
import { formatMoney } from './currency'
import { daysUntil, formatDate } from './things'

/** The browser's calendar day, `YYYY-MM-DD`. */
function dayKey(day: Date): string {
  return localDateKey(day) ?? ''
}

/** A cost the form takes: `149.99` or `149,99`. */
const COST = /^\d{1,12}([.,]\d{1,2})?$/

export type DueState = {
  days: number
  text: string
  tone: 'danger' | 'warning' | 'info'
}

function dayCount(days: number): string {
  return `${days} ${days === 1 ? 'day' : 'days'}`
}

/**
 * How a planned entry's day reads: red once it has passed ("overdue 3 days"),
 * amber within 30 days ("due in 5 days"), blue further out. None for a done
 * entry or one planned without a day.
 */
export function dueState(
  entry: Pick<MaintenanceEntry, 'scheduled_on' | 'done_on'>,
  today?: Date,
): DueState | null {
  if (entry.done_on || !entry.scheduled_on) return null
  const days = daysUntil(entry.scheduled_on, today)
  if (Number.isNaN(days)) return null
  if (days < 0) return { days, text: `overdue ${dayCount(-days)}`, tone: 'danger' }
  if (days === 0) return { days, text: 'due today', tone: 'warning' }
  return { days, text: `due in ${dayCount(days)}`, tone: days <= 30 ? 'warning' : 'info' }
}

/**
 * The dashboard's chip for an entry planned for `day`: short, counted on the
 * browser's calendar like the Thing page's `dueState`.
 */
export function dueChip(day: string, today?: Date): { text: string; tone: 'danger' | 'warning' } {
  const days = daysUntil(day, today)
  if (days < 0) return { text: `overdue ${dayCount(-days)}`, tone: 'danger' }
  if (days === 0) return { text: 'today', tone: 'warning' }
  return { text: `in ${dayCount(days)}`, tone: 'warning' }
}

/** The row's line under the title: when, and what it cost. */
export function entryMeta(entry: MaintenanceEntry): string {
  const when = entry.done_on
    ? `Done ${formatDate(entry.done_on)}`
    : entry.scheduled_on
      ? formatDate(entry.scheduled_on)
      : 'Planned, no date'
  const cost = formatMoney(entry.cost, entry.currency)
  return cost ? `${when} · ${cost}` : when
}

/** `₴1,500 · $80 spent`: what the done entries cost, one amount per currency. */
export function spentText(spent: readonly MaintenanceSpent[]): string {
  if (!spent.length) return ''
  return `${spent.map((line) => formatMoney(line.total, line.currency)).join(' · ')} spent`
}

export type MaintenanceDraft = {
  title: string
  done: boolean
  scheduled_on: string | null
  done_on: string | null
  cost: string
  currency: string
  notes: string
}

/** A new entry's draft (planned), an entry's own, or a planned one about to be marked done today. */
export function maintenanceDraft(
  entry: MaintenanceEntry | null,
  defaultCurrency: string,
  markDone = false,
  today: Date = new Date(),
): MaintenanceDraft {
  return {
    title: entry?.title ?? '',
    done: markDone || !!entry?.done_on,
    scheduled_on: entry?.scheduled_on ?? null,
    done_on: entry?.done_on ?? (markDone ? dayKey(today) : null),
    cost: entry?.cost ?? '',
    currency: entry?.currency ?? defaultCurrency,
    notes: entry?.notes ?? '',
  }
}

export function draftErrors(draft: MaintenanceDraft): { title?: string; cost?: string } {
  const errors: { title?: string; cost?: string } = {}
  if (!draft.title.trim()) errors.title = 'Give it a name'
  const cost = draft.cost.trim()
  if (cost && !COST.test(cost)) errors.cost = 'A cost like 49.90'
  return errors
}

export type MaintenanceBody = {
  title: string
  notes: string | null
  cost: string | null
  currency: string | null
  scheduled_on: string | null
  done_on: string | null
}

/**
 * What the form saves. A done entry keeps the day it was planned for; a
 * planned one has no done day (so un-marking it makes it planned again).
 */
export function draftBody(draft: MaintenanceDraft, today: Date = new Date()): MaintenanceBody {
  const cost = draft.cost.trim()
  return {
    title: draft.title.trim(),
    notes: draft.notes.trim() || null,
    cost: cost ? cost.replace(',', '.') : null,
    currency: cost ? draft.currency : null,
    scheduled_on: draft.scheduled_on,
    done_on: draft.done ? (draft.done_on ?? dayKey(today)) : null,
  }
}

/** Whether the form holds anything the entry (or an empty new one) does not. */
export function draftChanged(draft: MaintenanceDraft, start: MaintenanceDraft): boolean {
  return (
    draft.title.trim() !== start.title.trim() ||
    draft.done !== start.done ||
    draft.scheduled_on !== start.scheduled_on ||
    (draft.done && draft.done_on !== start.done_on) ||
    draft.cost.trim() !== start.cost.trim() ||
    (!!draft.cost.trim() && draft.currency !== start.currency) ||
    draft.notes.trim() !== start.notes.trim()
  )
}
