import { ref } from 'vue'
import { ApiError, apiErrorCode } from '@inator3000/ui-kit/api'
import { usePolling } from '@inator3000/ui-kit/v2'
import { api } from '../../../api/client'
import type { ScanSession, ThingListItem } from '../../../api/contracts'

// Scan several's selection, kept on the server for the account and the
// workspace: the same on each of its devices, there again after a reload,
// over after a day left alone. The app has no channel that tells of a
// change, so while the page shows it (Scan several, the page in view) it is
// read again every few seconds, one read at a time (the kit's usePolling: a
// slow answer is never overtaken by a later read), and at once when the page
// comes back into view: a Thing scanned on the phone shows up on the
// computer. Changes go one after another, each answered with the selection as
// it is then; no read is asked while one runs, and one asked before a change
// began is not taken (it may not have it yet), nor one while the bar acts on
// the selection (`holding`).

/** How often the selection is read again while it is in view. */
const POLL_MS = 4000

/** What came of a Thing scanned; `{ most }`: the selection is full, at `most`. */
export type Added = 'added' | 'already' | 'failed' | { most: number }

export function useScanSession(active: () => boolean, holding: () => boolean) {
  const selection = ref<ThingListItem[]>([])
  let begun = 0
  let running = 0
  let queue: Promise<unknown> = Promise.resolve()

  function take(session: ScanSession) {
    selection.value = session.items.map((one) => one.thing)
  }

  async function refresh() {
    // Not asked while a change runs: the server may answer from before it.
    if (holding() || running) return
    const before = begun
    try {
      const session = await api.scanSession()
      if (before === begun && running === 0 && !holding()) take(session)
    } catch {
      // Kept as it is; the next read tries again.
    }
  }

  function change<T>(send: () => Promise<T>, apply: (answer: T) => void): Promise<T> {
    begun += 1
    running += 1
    const done = queue
      .then(send)
      .then((answer) => {
        apply(answer)
        return answer
      })
      .finally(() => {
        running -= 1
      })
    queue = done.catch(() => undefined)
    return done
  }
  async function add(thingId: string): Promise<Added> {
    try {
      const answer = await change(
        () => api.addToScanSession(thingId),
        (one) => take(one.session),
      )
      return answer.added ? 'added' : 'already'
    } catch (error) {
      resync()
      if (apiErrorCode(error) !== 'scan.item_limit' || !(error instanceof ApiError)) return 'failed'
      const body = error.body as { detail?: { params?: { most?: unknown } } } | undefined
      const most = Number(body?.detail?.params?.most)
      return Number.isFinite(most) ? { most } : 'failed'
    }
  }
  function drop(thingId: string) {
    selection.value = selection.value.filter((one) => one.id !== thingId)
    change(() => api.removeFromScanSession(thingId), take).catch(resync)
  }
  function clear() {
    selection.value = []
    change(
      () => api.clearScanSession(),
      () => {},
    ).catch(resync)
  }
  /** An action was done to `thingIds`: they leave it, on every device. */
  function done(thingIds: string[]) {
    const gone = new Set(thingIds)
    selection.value = selection.value.filter((one) => !gone.has(one.id))
    if (thingIds.length) change(() => api.removeManyFromScanSession(thingIds), take).catch(resync)
    else resync()
  }

  usePolling(refresh, { intervalMs: POLL_MS, enabled: active })
  /** A change refused or lost: the selection as the server has it, read at
   * once, past a poll in flight (begun before the change, its answer is
   * dropped): a read sent after the change is not overtaken by a stale one. */
  function resync() {
    void refresh()
  }

  return { selection, add, drop, clear, done }
}
