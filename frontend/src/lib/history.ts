import type { ThingEvent } from '../api/contracts'
import {
  describeEvent,
  type EventView,
  editView,
  fieldEditLines,
  isEdit,
  isFieldEdit,
} from './thingEvents'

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
}

export type HistoryRows = { rows: HistoryRow[]; hiddenEdits: number }

/**
 * History's rows, newest first as the entries come. Field edits written by one
 * save (one `save_id`) are one row where the newest of them stands; an entry
 * without one is a row of its own. With `showEdits` off the edit rows (field
 * edits, photos' and documents' entries) are left out and counted.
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
    const base = { id: first.id, ids: group.map((event) => event.id), at: first.created_at }
    if (!isFieldEdit(first)) {
      rows.push({ ...base, ...describeEvent(first, { idsAreWriteTimes }), lines: [] })
      continue
    }
    // Oldest first within the save, as it was written.
    const lines = [...group].reverse().flatMap((event) => lineViews(event))
    rows.push({
      ...base,
      ...editView(lines),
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
