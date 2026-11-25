import { onBeforeUnmount, ref, watch } from 'vue'
import { apiErrorCode } from '@inator/ui-kit/api'
import { api } from '../../../api/client'
import type { ScanSession, ThingListItem } from '../../../api/contracts'

// Scan several's selection, kept on the server for the account and the
// workspace: the same on each of its devices, there again after a reload,
// over after a day left alone. The app has no channel that tells of a
// change, so while the page shows it (Scan several, the page in view) it is
// read again every few seconds, and at once when the page comes back into
// view: a Thing scanned on the phone shows up on the computer. Changes go
// one after another, each answered with the selection as it is then; a read
// asked before a change began, or while one runs, is not taken (it may not
// have it yet), nor one while the bar acts on the selection (`holding`).

/** How often the selection is read again while it is in view. */
const POLL_MS = 4000

export type Added = 'added' | 'already' | 'full' | 'failed'

export function useScanSession(active: () => boolean, holding: () => boolean) {
  const selection = ref<ThingListItem[]>([])
  let begun = 0
  let running = 0
  let queue: Promise<unknown> = Promise.resolve()

  function take(session: ScanSession) {
    selection.value = session.items.map((one) => one.thing)
  }

  async function refresh() {
    if (holding()) return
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
  /** A change refused or lost: the selection as the server has it. */
  const resync = () => void refresh()

  async function add(thingId: string): Promise<Added> {
    try {
      const answer = await change(
        () => api.addToScanSession(thingId),
        (one) => take(one.session),
      )
      return answer.added ? 'added' : 'already'
    } catch (error) {
      resync()
      return apiErrorCode(error) === 'scan.item_limit' ? 'full' : 'failed'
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

  let timer: ReturnType<typeof setInterval> | undefined
  const shown = () => active() && document.visibilityState === 'visible'
  function schedule() {
    if (shown() && !timer) timer = setInterval(() => void refresh(), POLL_MS)
    else if (!shown() && timer) {
      clearInterval(timer)
      timer = undefined
    }
  }
  function onVisibility() {
    schedule()
    if (shown()) void refresh()
  }
  document.addEventListener('visibilitychange', onVisibility)
  watch(active, onVisibility, { immediate: true })
  onBeforeUnmount(() => {
    document.removeEventListener('visibilitychange', onVisibility)
    if (timer) clearInterval(timer)
    timer = undefined
  })

  return { selection, add, drop, clear, done }
}
