import { useStoredChoice } from '@inator/ui-kit'
import { firstQueryValue } from '@inator/ui-kit/v2'
import { computed, ref, watch } from 'vue'
import { type LocationQuery, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import type { ThingSummary } from '../api/contracts'
import { formatDate, thingTotal } from './things'

export type ThingView = 'rows' | 'cards'
const THING_VIEWS: readonly ThingView[] = ['rows', 'cards']

/**
 * The rows/cards choice of every Things list: remembered between visits, and
 * `?view=cards` in the address (a shared link opens as it was sent).
 */
export function useThingView() {
  const route = useRoute()
  const router = useRouter()
  const view = useStoredChoice<ThingView>('thinginator.view', THING_VIEWS, 'rows')
  const fromQuery = () => {
    const value = route.query.view
    if (value === 'rows' || value === 'cards') view.value = value
  }
  fromQuery()
  watch(() => route.query.view, fromQuery)
  watch(view, (next) => {
    const shown = next === 'rows' ? undefined : next
    if (route.query.view !== shown) {
      void router.replace({ query: { ...route.query, view: shown } })
    }
  })
  return view
}

export type ThingSortField = 'name' | 'added' | 'price' | 'warranty'
export type ThingSortDirection = 'asc' | 'desc'
const SORT_FIELDS: readonly ThingSortField[] = ['name', 'added', 'price', 'warranty']
const SORT_DIRECTIONS: readonly ThingSortDirection[] = ['asc', 'desc']
// Where a field starts when it is picked: A–Z, the newest, the dearest, the one ending soonest.
const NATURAL_DIRECTION: Record<ThingSortField, ThingSortDirection> = {
  name: 'asc',
  added: 'desc',
  price: 'desc',
  warranty: 'asc',
}
// The built-in field a sort goes by, where the workspace may hide it (price always shows).
const SORT_COLUMNS: Partial<Record<ThingSortField, string>> = { warranty: 'warranty_until' }

function isOneOf<T extends string>(choices: readonly T[], value: string | null | undefined) {
  return (choices as readonly (string | null | undefined)[]).includes(value)
}

/**
 * A sort of Things remembered between visits under `key` (`<key>.field`,
 * `<key>.direction`), offering only the fields whose column the workspace shows.
 */
export function useStoredSort(key: string) {
  const field = useStoredChoice<ThingSortField>(`${key}.field`, SORT_FIELDS, 'name')
  const direction = useStoredChoice<ThingSortDirection>(`${key}.direction`, SORT_DIRECTIONS, 'asc')
  const pick = (next: ThingSortField) => {
    field.value = next
    direction.value = NATURAL_DIRECTION[next]
  }
  /** The fields offered: not one whose column the workspace's pages leave out. */
  const hidden = ref<readonly string[]>([])
  const offered = computed(() =>
    SORT_FIELDS.filter((one) => {
      const column = SORT_COLUMNS[one]
      return !column || !hidden.value.includes(column)
    }),
  )
  /** Leaves out the sorts by these `columns`; a list sorted by one goes back to names. */
  const leaveOut = (columns: readonly string[]) => {
    hidden.value = columns
    if (!offered.value.includes(field.value)) pick('name')
  }
  return { field, direction, pick, offered, leaveOut }
}

/** What a price or warranty sort goes by, where a list can show it beside the Thing. */
export function sortFigure(field: ThingSortField, thing: ThingSummary): string {
  if (field === 'price') return thingTotal(thing)
  if (field === 'warranty') return formatDate(thing.warranty_until)
  return ''
}

/** What SortControls changes. */
export type StoredSort = ReturnType<typeof useStoredSort>

/**
 * How the Things list is sorted: remembered between visits, and `?sort=price&direction=asc`
 * in the address (a shared link opens as it was sent). A stale or hand-edited value is dropped.
 */
export function useThingSort() {
  const route = useRoute()
  const sort = useStoredSort('thinginator.sort')
  const { field, direction, pick } = sort

  const askedField = firstQueryValue(route.query.sort)
  const askedDirection = firstQueryValue(route.query.direction)
  if (isOneOf(SORT_FIELDS, askedField)) pick(askedField as ThingSortField)
  if (isOneOf(SORT_DIRECTIONS, askedDirection))
    direction.value = askedDirection as ThingSortDirection

  /** For the address: nothing while the list is sorted as it is by default. */
  const query = computed(() =>
    field.value === 'name' && direction.value === 'asc'
      ? { sort: undefined, direction: undefined }
      : { sort: field.value, direction: direction.value },
  )
  // The address says how the list is sorted on a return visit too, and a menu link that would
  // drop it stays where it is instead of adding an entry the same as this one. A replace, because
  // the same guard sees a Back onto an older entry: redirected by a push, Back would never leave.
  const agrees = (asked: LocationQuery) =>
    asked.sort === query.value.sort && asked.direction === query.value.direction
  const page = route.path
  onBeforeRouteUpdate((to) => {
    if (to.path === page && !agrees(to.query)) {
      return { path: to.path, query: { ...to.query, ...query.value }, replace: true }
    }
  })
  if (!agrees(route.query)) {
    void useRouter().replace({ query: { ...route.query, ...query.value } })
  }
  return { ...sort, query }
}
