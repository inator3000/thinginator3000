import { ref } from 'vue'
import { api } from '../api/client'
import type { ThingSearch, ThingStatus } from '../api/contracts'
import { BULK_MAX } from './bulk'
import { STATUS_LABELS } from './things'

// "Also mark the N things inside as gone?": asked wherever a status changes on
// Things that hold others (the page's Mark as …, the Edit form, bulk Status),
// unticked each time, nothing remembered. N is what the server counts
// (`POST /things:inside`): inside at any depth, not named, not that status yet.

/** "Also mark the 3 things inside as gone", "Also mark the thing inside as wanted". */
export function insideQuestion(count: number, status: ThingStatus): string {
  const what = count === 1 ? 'the thing' : `the ${count} things`
  return `Also mark ${what} inside as ${STATUS_LABELS[status].toLowerCase()}`
}

/** The count behind the question, for the change asked last: an earlier answer
 * arriving late leaves it alone. A count that fails asks nothing (0): the
 * change itself still works, on the Things named. */
export function useInsideCount() {
  const count = ref(0)
  let asked = 0
  async function ask(ids: readonly string[], status: ThingStatus): Promise<number> {
    const mine = ++asked
    count.value = 0
    if (!ids.length) return 0
    try {
      // A bulk request's worth at a time; across turns a Thing named in a
      // later one may be counted inside an earlier one's: an overcount only.
      let total = 0
      for (let at = 0; at < ids.length; at += BULK_MAX) {
        total += (await api.insideCount(ids.slice(at, at + BULK_MAX), status)).count
      }
      if (mine !== asked) return 0
      count.value = total
      return total
    } catch {
      return 0
    }
  }
  /** The same over what a search finds but `excludeIds` ("Select all 312"). */
  async function askBySearch(
    search: ThingSearch,
    excludeIds: readonly string[],
    status: ThingStatus,
  ): Promise<number> {
    const mine = ++asked
    count.value = 0
    try {
      const total = (await api.insideCountBySearch(search, [...excludeIds], status)).count
      if (mine !== asked) return 0
      count.value = total
      return total
    } catch {
      return 0
    }
  }
  function forget() {
    asked += 1
    count.value = 0
  }
  return { count, ask, askBySearch, forget }
}
