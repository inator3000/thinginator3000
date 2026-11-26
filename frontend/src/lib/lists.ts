import type { ListInput, ListPatch, ThingList } from '../api/contracts'
import {
  queryLayout,
  querySorts,
  sumKey,
  withQueryLayout,
  withQuerySort,
  withQueryTerm,
} from './thingQuery'
import { DEFAULT_COLUMNS, parsePins, shownPins } from './thingTable'
import {
  apiSort,
  askedSort,
  layoutView,
  savedView,
  shownView,
  type ThingSortDirection,
  type ThingView,
  viewLayout,
} from './view'

/** What the Things page shows, as a dynamic list keeps it. */
export interface ThingsState {
  /** The search, status and tag included (`status:wanted`, `tag:lab`). */
  q: string
  /** A place's id from an address or a list saved before the query took
   * `place=`; '' for none. */
  place: string
  view: ThingView
  columns: string[]
  /** The columns pinned after Name, held at the table's left edge; none for a list saved before pins. */
  pins: string[]
  /** A sort key: `name`, `price`, a column (`maker`) or a class field (`server.ram`). */
  sort: string
  direction: ThingSortDirection
}

/** A static list's own order: the one its Things were put in and moved to. */
export const MANUAL = 'manual'

// Where a sort starts when a list names no direction, as the server reads it.
const DESCENDING = new Set(['added', 'price', 'created_desc', 'updated_desc'])

/** A search with a status and a tag that came beside it (an older list or
 * link) written into it as the Status and Tag filters write them: added at
 * the end, so it still finds what both did (the space is "and", and binds
 * looser than OR). */
export function withFilters(q: string, status: string | null, tag: string | null): string {
  const terms = [q.trim()]
  if (status) terms.push(withQueryTerm('', 'status', status))
  if (tag) terms.push(withQueryTerm('', 'tag', tag))
  return terms.filter(Boolean).join(' ')
}

/** A list's sort as a page's sort key (`manual` for a static list's own order). */
function sortKey(list: Pick<ThingList, 'sort' | 'sort_field'>): string {
  if (list.sort === 'field') return list.sort_field ?? 'name'
  if (list.sort === 'created_desc' || list.sort === 'updated_desc') return 'added'
  return list.sort
}

/** A list as the page's state. */
export function stateOf(list: ThingList): ThingsState {
  const q = withFilters(list.q, list.status, list.tag)
  const direction = list.direction ?? (DESCENDING.has(list.sort) ? 'desc' : 'asc')
  // A list saved with `total(price)` shows the one `sum(price)` column.
  const columns = list.columns.length
    ? [...new Set(list.columns.map(sumKey))]
    : [...DEFAULT_COLUMNS]
  const state = {
    q,
    place: list.place_id ?? '',
    // Saved as rows, as every list keeps the first view; the Things page's is the tree.
    view: shownView(list.view, { tree: true }),
    columns,
    // Only those among its columns (one saved otherwise is not held).
    pins: shownPins(columns, parsePins((list.pins ?? []).join(','))),
    sort: sortKey(list),
    direction,
  }
  if (list.kind !== 'dynamic') return state
  return withLayout(withSortTerm(state, direction), list.view)
}

/** A search's sort is its first `sort:` term; one saved beside it, from
 * before `sort:`, reads as a term in it (unless it says its own). */
function withSortTerm(state: ThingsState, direction: ThingSortDirection): ThingsState {
  const first = querySorts(state.q)[0]
  if (first) return { ...state, sort: first.key, direction: first.direction }
  const kept = askedSort({ sort: state.sort, direction })
  return kept
    ? {
        ...state,
        q: withQuerySort(state.q, kept.key, kept.direction),
        sort: kept.key,
        direction: kept.direction,
      }
    : { ...state, sort: 'name', direction: 'asc' }
}

/** A search's view is its `layout:` term; one saved beside it (by a list
 * saved before the term, or whose search names none) reads as a term in it,
 * last, so the list opens as it was saved. */
function withLayout(state: ThingsState, saved: ThingList['view']): ThingsState {
  const layout = queryLayout(state.q)
  return layout
    ? { ...state, view: layoutView(layout) }
    : { ...state, q: withQueryLayout(state.q, viewLayout(saved)) }
}

/** A sort key as a list's body keeps it: `manual`, or a sort with its field and direction. */
export function listSort(
  key: string,
  direction: ThingSortDirection,
): Pick<ListPatch, 'sort' | 'sort_field' | 'direction'> {
  if (key === MANUAL) return { sort: MANUAL, sort_field: null, direction: null }
  const { sort, sort_field } = apiSort(key)
  return { sort, sort_field: sort_field ?? null, direction }
}

/** The Things page's state as a dynamic list's body, under `name`. */
export function listInput(name: string, state: ThingsState): ListInput {
  return {
    kind: 'dynamic',
    name,
    q: state.q.trim(),
    status: null,
    place_id: state.place || null,
    tag: null,
    view: savedView(state.view),
    columns: state.columns,
    // Only the shown ones: a pin the columns lack is not saved.
    pins: shownPins(state.columns, state.pins),
    ...listSort(state.sort, state.direction),
  }
}

/**
 * Whether the page shows what dynamic `list` saved: the same search (spaces
 * at its ends and its `layout:` terms aside: the view shown is what counts),
 * filters, view and sort, and in a table the same columns in the same order
 * with the same pins among them (rows and cards show no columns, so they do not count there).
 */
export function showsList(state: ThingsState, list: ThingList): boolean {
  if (list.kind !== 'dynamic') return false
  const saved = stateOf(list)
  if (
    withQueryLayout(state.q, null) !== withQueryLayout(saved.q, null) ||
    state.place !== saved.place ||
    state.view !== saved.view ||
    state.sort !== saved.sort ||
    state.direction !== saved.direction
  ) {
    return false
  }
  return (
    state.view !== 'table' ||
    (state.columns.join(',') === saved.columns.join(',') &&
      shownPins(state.columns, state.pins).join(',') === saved.pins.join(','))
  )
}

/** Where a list opens: a dynamic one is the Things page with its state, a static one its own page. */
export function listPath(list: Pick<ThingList, 'id' | 'kind'>): string {
  return list.kind === 'static' ? `/lists/${list.id}` : `/things?list=${list.id}`
}

/** `ids` with the one at `from` moved to `to`. */
export function moved<T>(ids: readonly T[], from: number, to: number): T[] {
  const next = [...ids]
  if (from < 0 || from >= next.length || to < 0 || to >= next.length) return next
  const [one] = next.splice(from, 1)
  next.splice(to, 0, one as T)
  return next
}

/** Lists by name, any case, as the server orders them. */
export function byName<T extends { name: string }>(lists: readonly T[]): T[] {
  return [...lists].sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }))
}

/** A list's line on the Lists page: how many it holds, or what it searches for.
 * Its view is said once, by its `layout:` word: a term in its search (the
 * server keeps `view` to it) is left out of the search shown and said so;
 * the first view (rows; a saved search's tree) goes unsaid unless named. */
export function listSummary(list: ThingList): string {
  const named = list.kind === 'dynamic' && queryLayout(list.q) !== null
  const shown = list.view === 'rows' && !named ? [] : [viewLayout(list.view)]
  if (list.kind === 'static') {
    const count = list.item_count ?? 0
    return [`${count} ${count === 1 ? 'thing' : 'things'}`, ...shown].join(' · ')
  }
  const found = [
    withQueryLayout(list.q, null).trim(),
    list.status ?? '',
    list.tag ? `#${list.tag}` : '',
    list.place_id ? 'in a place' : '',
  ].filter(Boolean)
  return [found.length ? found.join(' ') : 'All things', ...shown].join(' · ')
}

/** A public link's address on this app's origin, from the `/l/<token>` path the API gives. */
export function publicListLink(path: string, origin = window.location.origin): string {
  return `${origin}${path}`
}

/**
 * The question before a Thing is taken out of a static list. Taking it out
 * cannot be undone: its note, its place and every visitor's reservation of it
 * go with the list item, and adding it again puts it last without them.
 */
export function takeOutQuestion(thing: string, list: string) {
  return {
    title: `Take “${thing}” out of “${list}”?`,
    content:
      'Its note, its place in the list and any reservations of it go. Adding it again puts it last, without them.',
    confirmLabel: 'Take out',
    tone: 'danger' as const,
  }
}
