import { apiErrorCode } from '@inator3000/ui-kit/api'
import type { BulkSearchResult } from '../api/contracts'

/**
 * How many the search finds now, when an action by search was refused
 * because that is not the count the page said (409
 * thing.bulk_count_changed); null for any other answer.
 */
export function changedCount(error: unknown): number | null {
  if (apiErrorCode(error) !== 'thing.bulk_count_changed') return null
  const body = (error as { body?: { detail?: { params?: { count?: unknown } } } }).body
  const count = body?.detail?.params?.count
  return typeof count === 'number' ? count : null
}

/**
 * An action by search ("Select all 312"): `send` with the count the page
 * said. When the search finds another count now (a Thing added, changed or
 * deleted meanwhile) nothing was changed: `again(now)` asks whether to go on
 * with that count, and it is sent again if so. Null when the user said no,
 * or nothing is found now. Any other refusal is thrown.
 */
export async function bySearch(
  send: (count: number) => Promise<BulkSearchResult>,
  count: number,
  again: (now: number) => Promise<boolean>,
): Promise<BulkSearchResult | null> {
  let asked = count
  for (;;) {
    try {
      return await send(asked)
    } catch (error) {
      const now = changedCount(error)
      if (now === null) throw error
      if (now === 0 || now === asked || !(await again(now))) return null
      asked = now
    }
  }
}

export function thingsCount(count: number): string {
  return `${count} ${count === 1 ? 'thing' : 'things'}`
}
