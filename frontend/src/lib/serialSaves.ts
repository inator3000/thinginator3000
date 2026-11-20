import { type Ref, ref } from 'vue'

export interface SerialSaves<T> {
  /** Save `body` for `id` after those already on their way. */
  save: (id: string, body: T) => void
  /** Once every save asked for so far is done: whether each of them was. */
  idle: () => Promise<boolean>
  /** The saves still waiting for `id` are not sent (one before them failed). */
  drop: (id: string) => void
  /** Whether a save for `id` is waiting for its turn. */
  waiting: (id: string) => boolean
  /** Whether a save is on its way or waiting. */
  busy: Readonly<Ref<boolean>>
}

/**
 * Saves sent one at a time, in the order asked for, so the server ends with
 * the last. A save asked for while one is on its way waits; a later one for
 * the same `id` takes its place, so a burst of changes sends its first and
 * its last. `send` says whether its save went through.
 */
export function createSerialSaves<T>(
  send: (id: string, body: T) => Promise<boolean>,
): SerialSaves<T> {
  const queue: { id: string; body: T }[] = []
  const busy = ref(false)
  let running: Promise<boolean> | null = null

  async function drain(): Promise<boolean> {
    let ok = true
    try {
      for (let next = queue.shift(); next; next = queue.shift()) {
        if (!(await send(next.id, next.body))) ok = false
      }
    } finally {
      running = null
      busy.value = false
    }
    return ok
  }

  return {
    save(id, body) {
      const last = queue.at(-1)
      if (last?.id === id) last.body = body
      else queue.push({ id, body })
      busy.value = true
      running ??= drain()
    },
    idle: () => running ?? Promise.resolve(true),
    drop(id) {
      for (let at = queue.length - 1; at >= 0; at--) if (queue[at]?.id === id) queue.splice(at, 1)
    },
    waiting: (id) => queue.some((one) => one.id === id),
    busy,
  }
}
