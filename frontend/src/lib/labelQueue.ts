import { isNotFoundFailure } from '@inator/ui-kit/api'
import { workspaceStore } from '../api/client'

// The Labels page's "To print", remembered on this device for each
// workspace: the ids it holds after every change (a Clear keeps it empty),
// so /labels opened bare shows it again, and a set arriving from elsewhere
// (Print labels on the Things page) asks before it is added or replaces it.
const KEY = 'thinginator.labels.queue.'
const keyOf = () => `${KEY}${workspaceStore.activeWorkspaceId ?? ''}`

/** Whether a `storage` event's key is this workspace's list (changed in another tab). */
export const isQueueKey = (key: string | null) => key === keyOf()

/** The ids remembered, in order; none when nothing (or nothing readable) is kept. */
export function rememberedQueue(): string[] {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(keyOf()) ?? '[]')
    return Array.isArray(kept)
      ? kept.filter((one): one is string => typeof one === 'string' && !!one)
      : []
  } catch {
    return []
  }
}

export function rememberQueue(ids: readonly string[]): void {
  try {
    localStorage.setItem(keyOf(), JSON.stringify(ids))
  } catch {
    // Kept for this visit only.
  }
}

/** Whether two lists name the same Things, in whatever order. */
export function sameThings(one: readonly string[], other: readonly string[]): boolean {
  const ids = new Set(one)
  const others = new Set(other)
  return ids.size === others.size && [...ids].every((id) => others.has(id))
}

/**
 * The Things `ids` name, a few at a time, in that order; one deleted since
 * (its 404) is left out, any other failure fails them all.
 */
export async function thingsNamed<T>(
  ids: readonly string[],
  get: (id: string) => Promise<T>,
): Promise<T[]> {
  const found: T[] = []
  for (let at = 0; at < ids.length; at += 6) {
    const batch = ids.slice(at, at + 6).map(async (id) => {
      try {
        return await get(id)
      } catch (error) {
        if (isNotFoundFailure(error)) return null
        throw error
      }
    })
    for (const one of await Promise.all(batch)) if (one !== null) found.push(one)
  }
  return found
}
