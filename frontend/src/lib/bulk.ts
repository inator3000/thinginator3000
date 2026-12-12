import { requestFailureMessage } from '@inator3000/ui-kit/api'
import type { BulkResult } from '../api/contracts'

// The bulk routes take at most this many Things a request; more go in turns.
// An export of the picked takes as many, in one ZIP: it cannot go in turns.
export const BULK_MAX = 200

type Outcome = BulkResult['results'][number]

/** What came of a bulk action, each Thing named, whatever turn it went in. */
export interface BulkReport {
  done: string[]
  unchanged: string[]
  failed: { id: string; message: string }[]
}

/**
 * `send` for the ids in turns of at most `BULK_MAX`. A turn the server
 * refuses whole (a network failure, the role, a list deleted meanwhile)
 * fails each of its Things with that answer, and the turns after it are not
 * sent: they fail with it too, so nothing is reported done that was not.
 */
export async function inTurns(
  ids: readonly string[],
  send: (ids: string[]) => Promise<BulkResult>,
  fallback: string,
): Promise<BulkReport> {
  const report: BulkReport = { done: [], unchanged: [], failed: [] }
  for (let start = 0; start < ids.length; start += BULK_MAX) {
    const turn = ids.slice(start, start + BULK_MAX)
    let results: Outcome[]
    try {
      results = (await send(turn)).results
    } catch (error) {
      const message = requestFailureMessage(error, fallback)
      for (const id of ids.slice(start)) report.failed.push({ id, message })
      break
    }
    for (const one of results) {
      if (one.outcome === 'done') report.done.push(one.id)
      else if (one.outcome === 'unchanged') report.unchanged.push(one.id)
      else report.failed.push({ id: one.id, message: one.message || fallback })
    }
  }
  return report
}

function things(count: number): string {
  return `${count} ${count === 1 ? 'thing' : 'things'}`
}

// At most this many failures are named; the rest are counted.
const NAMED = 3

/**
 * The words for what came of it: `verb` past ("Moved"), `where` after the
 * count (" to Garage"). "Moved 5 things to Garage"; with failures "Moved 4 of
 * 5 to Garage; 1 failed: “Garage”: A thing cannot be moved into itself…".
 */
export function reportText(
  report: BulkReport,
  verb: string,
  names: ReadonlyMap<string, string>,
  {
    where = '',
    unchanged = (count) => `${count} ${count === 1 ? 'was' : 'were'} there already`,
  }: { where?: string; unchanged?: (count: number) => string } = {},
): string {
  const total = report.done.length + report.unchanged.length + report.failed.length
  const ok = report.done.length + report.unchanged.length
  const head =
    report.failed.length === 0
      ? `${verb} ${things(total)}${where}`
      : ok === 0
        ? `${verb} none of ${things(total)}${where}`
        : `${verb} ${ok} of ${things(total)}${where}`
  const parts = [head]
  if (report.unchanged.length) parts.push(unchanged(report.unchanged.length))
  if (report.failed.length) {
    const named = report.failed
      .slice(0, NAMED)
      .map((one) => `“${names.get(one.id) ?? 'A thing'}”: ${one.message}`)
    const more = report.failed.length - named.length
    parts.push(
      `${report.failed.length} failed: ${named.join('; ')}${more ? `; and ${more} more` : ''}`,
    )
  }
  return parts.join('; ')
}

/** The tone of its toast: success, some failed, or none went. */
export function reportTone(report: BulkReport): 'success' | 'warning' | 'error' {
  if (!report.failed.length) return 'success'
  return report.done.length + report.unchanged.length ? 'warning' : 'error'
}
