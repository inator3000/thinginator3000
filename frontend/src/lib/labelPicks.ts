import type { LocationQuery } from 'vue-router'
import type { ThingSearch } from '../api/contracts'

// What the Labels page prints, as its address names it:
//
// - `ids=a,b,c`: those Things, in that order (the Things page's selection,
//   a Thing's Print label, and every change made on the page);
// - `within=<id>`: a place and everything anywhere in it;
// - `q=<search>`: what a search finds (a saved search, a link), or
//   `search=<JSON>` with `except=a,b`: a whole search less those let go (the
//   Things selection bar's "Select all 312").
//
// Searches load at most MAX_LABELS labels.

export const MAX_LABELS = 500

const first = (value: LocationQuery[string]) => (Array.isArray(value) ? value[0] : value) ?? null

const STATUSES = new Set(['owned', 'wanted', 'gone'])

/** The search the address names, or null; anything not a search's own is left out. */
export function searchOf(query: LocationQuery): ThingSearch | null {
  const raw = first(query.search)
  if (raw) {
    let read: unknown
    try {
      read = JSON.parse(raw)
    } catch {
      return null
    }
    if (typeof read !== 'object' || read === null || Array.isArray(read)) return null
    const given = read as Record<string, unknown>
    const search: ThingSearch = {}
    for (const key of ['q', 'tag', 'class_id', 'parent_id', 'within'] as const)
      if (typeof given[key] === 'string') search[key] = given[key] as string
    for (const key of ['is_place', 'slotted', 'top_level'] as const)
      if (typeof given[key] === 'boolean') search[key] = given[key] as boolean
    if (Array.isArray(given.status))
      search.status = given.status.filter(
        (one): one is NonNullable<ThingSearch['status']>[number] =>
          typeof one === 'string' && STATUSES.has(one),
      )
    return search
  }
  const q = first(query.q)
  return q?.trim() ? { q } : null
}

/** The ids `except` names: Things let go of a whole search. */
export function exceptOf(query: LocationQuery): Set<string> {
  return new Set((first(query.except) ?? '').split(',').filter(Boolean))
}

/** The address of a whole search less `except`, for the Labels page. */
export function searchQuery(search: ThingSearch, except: readonly string[] = []) {
  return {
    search: JSON.stringify(search),
    ...(except.length ? { except: except.join(',') } : {}),
  }
}

/** `list` with `more` after it, each Thing once, in the order first added. */
export function withAdded<T extends { id: string }>(list: readonly T[], more: readonly T[]): T[] {
  const seen = new Set(list.map((one) => one.id))
  const added = [...list]
  for (const one of more) {
    if (seen.has(one.id)) continue
    seen.add(one.id)
    added.push(one)
  }
  return added
}
