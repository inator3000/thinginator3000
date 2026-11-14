import type { SavedView, SavedViewInput, ThingStatus } from '../api/contracts'
import { DEFAULT_COLUMNS } from './thingTable'
import { apiSort, type ThingSortDirection, type ThingView } from './view'

/** What the Things page shows, as a saved view keeps it. */
export interface ThingsState {
  q: string
  status: '' | ThingStatus
  place: string
  tag: string
  view: ThingView
  columns: string[]
  /** A sort key: `name`, `price`, a column (`maker`) or a class field (`server.ram`). */
  sort: string
  direction: ThingSortDirection
}

// Where a sort starts when a view names no direction, as the server reads it.
const DESCENDING = new Set(['added', 'price', 'created_desc', 'updated_desc'])

/** A saved view as the page's state. */
export function stateOf(view: SavedView): ThingsState {
  const sort =
    view.sort === 'field'
      ? (view.sort_field ?? 'name')
      : view.sort === 'created_desc' || view.sort === 'updated_desc'
        ? 'added'
        : view.sort
  return {
    q: view.q,
    status: view.status ?? '',
    place: view.place_id ?? '',
    tag: view.tag ?? '',
    view: view.view,
    columns: view.columns.length ? [...view.columns] : [...DEFAULT_COLUMNS],
    sort,
    direction: view.direction ?? (DESCENDING.has(view.sort) ? 'desc' : 'asc'),
  }
}

/** The page's state as a saved view's body, under `name`. */
export function viewInput(name: string, state: ThingsState): SavedViewInput {
  const { sort, sort_field } = apiSort(state.sort)
  return {
    name,
    q: state.q.trim(),
    status: state.status || null,
    place_id: state.place || null,
    tag: state.tag || null,
    view: state.view,
    columns: state.columns,
    sort,
    sort_field: sort_field ?? null,
    direction: state.direction,
  }
}

/**
 * Whether the page shows what `view` saved: the same search (spaces at its
 * ends aside), filters, view and sort, and in a table the same columns in
 * the same order (rows and cards show no columns, so they do not count there).
 */
export function showsView(state: ThingsState, view: SavedView): boolean {
  const saved = stateOf(view)
  if (
    state.q.trim() !== saved.q.trim() ||
    state.status !== saved.status ||
    state.place !== saved.place ||
    state.tag !== saved.tag ||
    state.view !== saved.view ||
    state.sort !== saved.sort ||
    state.direction !== saved.direction
  ) {
    return false
  }
  return state.view !== 'table' || state.columns.join(',') === saved.columns.join(',')
}
