import { localDateKey } from '@inator/ui-kit/v2'
import type {
  MaintenanceEntry,
  MaintenanceScheduled,
  MaintenanceSeries,
  MaintenanceSpent,
} from '../api/contracts'
import { formatMoney } from './currency'
import { nextOn, type RepeatAnchor, type RepeatUnit } from './recurrence'
import { daysUntil, formatDate } from './things'

/** The browser's calendar day, `YYYY-MM-DD`. */
export function dayKey(day: Date): string {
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
  entry: Pick<MaintenanceEntry, 'scheduled_on' | 'done_on'> & { skipped_on?: string | null },
  today?: Date,
): DueState | null {
  if (entry.done_on || entry.skipped_on || !entry.scheduled_on) return null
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
    : entry.skipped_on
      ? `Skipped ${formatDate(entry.skipped_on)}`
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

/**
 * `3 scheduled · 1 overdue`: Upcoming's open entries over every page. Under a
 * search or a filter, `2 of 5 scheduled`, the overdue among the 2.
 */
export function scheduledText(counts: MaintenanceScheduled, narrowed: boolean): string {
  if (!counts.total) return 'Nothing scheduled'
  const shown = narrowed ? `${counts.matching} of ${counts.total}` : `${counts.total}`
  return counts.overdue ? `${shown} scheduled · ${counts.overdue} overdue` : `${shown} scheduled`
}

/**
 * The card's two tabs: what is still to do (Scheduled) and what was done or
 * skipped (History, the latest first). It opens on Scheduled while anything
 * is open, else on History.
 */
export function splitEntries(entries: readonly MaintenanceEntry[]) {
  const scheduled = entries.filter((entry) => entry.state === 'planned')
  const history = entries.filter((entry) => entry.state !== 'planned')
  const opensOn: 'scheduled' | 'history' =
    scheduled.length || !history.length ? 'scheduled' : 'history'
  return { scheduled, history, opensOn }
}

export type RepeatDraft = {
  /** Off: a one-off entry. */
  on: boolean
  every: string
  unit: RepeatUnit
  anchor: RepeatAnchor
}

export const REPEAT_OFF: RepeatDraft = { on: false, every: '1', unit: 'month', anchor: 'done' }

export type MaintenanceDraft = {
  title: string
  done: boolean
  scheduled_on: string | null
  done_on: string | null
  cost: string
  currency: string
  notes: string
  repeat: RepeatDraft
}

/** A whole number of units, 1 to 999. */
const EVERY = /^[1-9]\d{0,2}$/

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
    repeat: { ...REPEAT_OFF },
  }
}

/** A series' own rule and template, for Edit repeat. */
export function seriesDraft(series: MaintenanceSeries, defaultCurrency: string): MaintenanceDraft {
  return {
    title: series.title,
    done: false,
    scheduled_on: null,
    done_on: null,
    cost: series.cost ?? '',
    currency: series.currency ?? defaultCurrency,
    notes: series.notes ?? '',
    repeat: { on: true, every: String(series.every), unit: series.unit, anchor: series.anchor },
  }
}

export type DraftErrors = { title?: string; cost?: string; every?: string; repeat?: string }

export function draftErrors(draft: MaintenanceDraft): DraftErrors {
  const errors: DraftErrors = {}
  if (!draft.title.trim()) errors.title = 'Give it a name'
  const cost = draft.cost.trim()
  if (cost && !COST.test(cost)) errors.cost = 'A cost like 49.90'
  if (draft.repeat.on) {
    if (!EVERY.test(draft.repeat.every.trim())) errors.every = '1 to 999'
    // A calendar counts from a day: the planned one, or the day it was done.
    const day = draft.done ? draft.done_on : draft.scheduled_on
    if (draft.repeat.anchor === 'calendar' && !day) errors.repeat = 'Pick a day to count from'
  }
  return errors
}

export type RepeatBody = { every: number; unit: RepeatUnit; anchor: RepeatAnchor }

/** The rule a repeat draft asks for; none while repeat is off. */
function repeatBody(repeat: RepeatDraft): RepeatBody | null {
  if (!repeat.on) return null
  return { every: Number(repeat.every.trim()), unit: repeat.unit, anchor: repeat.anchor }
}

export type MaintenanceBody = {
  title: string
  notes: string | null
  cost: string | null
  currency: string | null
  scheduled_on: string | null
  done_on: string | null
  repeat?: RepeatBody
}

/**
 * What the form saves. A done entry keeps the day it was planned for; a
 * planned one has no done day (so un-marking it makes it planned again).
 */
export function draftBody(draft: MaintenanceDraft, today: Date = new Date()): MaintenanceBody {
  const cost = draft.cost.trim()
  const repeat = repeatBody(draft.repeat)
  return {
    title: draft.title.trim(),
    notes: draft.notes.trim() || null,
    cost: cost ? cost.replace(',', '.') : null,
    currency: cost ? draft.currency : null,
    scheduled_on: draft.scheduled_on,
    done_on: draft.done ? (draft.done_on ?? dayKey(today)) : null,
    ...(repeat ? { repeat } : {}),
  }
}

/** Edit repeat: the series' rule and the template its next entries copy. */
export function seriesBody(draft: MaintenanceDraft) {
  const cost = draft.cost.trim()
  return {
    title: draft.title.trim(),
    notes: draft.notes.trim() || null,
    cost: cost ? cost.replace(',', '.') : null,
    currency: cost ? draft.currency : null,
    ...(repeatBody({ ...draft.repeat, on: true }) as RepeatBody),
  }
}

/** Mark done: the day, and the cost and notes it ended up with. */
export function doneBody(draft: MaintenanceDraft, today: Date = new Date()) {
  const cost = draft.cost.trim()
  return {
    done_on: draft.done_on ?? dayKey(today),
    notes: draft.notes.trim() || null,
    cost: cost ? cost.replace(',', '.') : null,
    currency: cost ? draft.currency : null,
  }
}

/** `Next: 17 Feb 2027`: where Mark done on `doneOn` puts the series' next entry. */
export function nextPreview(
  entry: Pick<MaintenanceEntry, 'scheduled_on'>,
  series: MaintenanceSeries | null | undefined,
  doneOn: string | null,
): string {
  if (!series || !doneOn) return ''
  const next = nextOn(series, series.starts_on, entry.scheduled_on, doneOn)
  return next ? `Next: ${formatDate(next)}` : ''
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
    draft.notes.trim() !== start.notes.trim() ||
    draft.repeat.on !== start.repeat.on ||
    (draft.repeat.on &&
      (draft.repeat.every.trim() !== start.repeat.every.trim() ||
        draft.repeat.unit !== start.repeat.unit ||
        draft.repeat.anchor !== start.repeat.anchor))
  )
}
