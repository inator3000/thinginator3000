import { addLocalDays, todayKey } from '@inator3000/ui-kit/v2'
import type { MaintenanceEntry, ThingEvent } from '../api/contracts'
import {
  describeEvent,
  type EventView,
  editView,
  fieldEditLines,
  filledBecause,
  isEdit,
  isFieldEdit,
} from './thingEvents'
import { formatDate, whenText, zoneDayKey } from './things'

/** A row of the History card: one entry, or the field edits of one save. */
type HistoryRow = EventView & {
  /** The first entry's id: the row's key. */
  id: string
  /** Every entry the row shows; deleting the row deletes them all. */
  ids: string[]
  /** The newest entry's time. */
  at: string
  /** Field edits of several fields: a line per field, shown on demand. */
  lines: { title: string; meta: string }[]
  /** A done maintenance entry: edited and deleted as maintenance, not as a history entry. */
  maintenance: MaintenanceEntry | null
}

export type HistoryRows = { rows: HistoryRow[]; hiddenEdits: number }

/**
 * History's rows, newest first as the entries come. Field edits written by one
 * save (one `save_id`) are one row where the newest of them stands; an entry
 * without one is a row of its own. With `showEdits` off (History's Important
 * tab) the edit rows (field edits, photos' and documents' entries, classes)
 * are left out and counted.
 */
export function historyRows(events: readonly ThingEvent[], showEdits: boolean): HistoryRows {
  const order: ThingEvent[][] = []
  const saves = new Map<string, ThingEvent[]>()
  for (const event of events) {
    const save = isFieldEdit(event) ? event.save_id : null
    const group = save ? saves.get(save) : undefined
    if (group) {
      group.push(event)
      continue
    }
    const fresh = [event]
    if (save) saves.set(save, fresh)
    order.push(fresh)
  }
  const rows: HistoryRow[] = []
  let hiddenEdits = 0
  // Newest first: once the oldest entries are in, so is an import that
  // replayed them (its own `imported` entry is newer than all of them).
  const idsAreWriteTimes = !events.some((event) => event.event_type === 'imported')
  for (const group of order) {
    const [first] = group as [ThingEvent, ...ThingEvent[]]
    if (isEdit(first) && !showEdits) {
      hiddenEdits += 1
      continue
    }
    const base = {
      id: first.id,
      ids: group.map((event) => event.id),
      at: first.created_at,
      maintenance: first.maintenance ?? null,
    }
    if (!isFieldEdit(first)) {
      rows.push({ ...base, ...describeEvent(first, { idsAreWriteTimes }), lines: [] })
      continue
    }
    // Oldest first within the save, as it was written.
    const lines = [...group].reverse().flatMap((event) => lineViews(event))
    const view = editView(lines)
    // Why values changed untyped (a default, a renamed option), beside what changed.
    const why = [...new Set(group.map((event) => filledBecause(event)).filter(Boolean))]
    rows.push({
      ...base,
      ...view,
      meta: [view.meta, ...why].filter(Boolean).join(' · '),
      lines: lines.length > 1 ? lines.map(({ title, meta }) => ({ title, meta })) : [],
    })
  }
  return { rows, hiddenEdits }
}

function lineViews(event: ThingEvent) {
  try {
    return fieldEditLines(event) ?? []
  } catch {
    // An imported entry may hold anything: it reads as an edit of no field.
    return []
  }
}

/**
 * When a row happened, short. A done maintenance entry has a day, not a
 * moment: "Yesterday" or "3 Mar 2026", and today the time it was logged at
 * (where it stands in History) when that is today too.
 */
export function rowWhen(
  row: Pick<HistoryRow, 'at' | 'maintenance'>,
  now: Date = new Date(),
): string {
  const day = row.maintenance?.done_on
  if (!day) return whenText(row.at, now)
  const today = todayKey(now)
  if (day === today) {
    const at = new Date(row.at)
    return !Number.isNaN(at.getTime()) && zoneDayKey(at) === day ? whenText(row.at, now) : 'Today'
  }
  return day === addLocalDays(today, -1) ? 'Yesterday' : formatDate(day)
}
