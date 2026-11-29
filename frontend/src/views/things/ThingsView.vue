<script setup lang="ts">
import {
  computed,
  nextTick,
  onBeforeUnmount,
  onMounted,
  ref,
  toRaw,
  useTemplateRef,
  watch,
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  AutoLoadMore,
  Button,
  Card,
  CardContent,
  Checkbox,
  ColumnPicker,
  ComboBox,
  DateInput,
  EmptyState,
  FilterColumn,
  FilterField,
  FilterToolbar,
  FormGrid,
  firstQueryValue,
  IK_MOBILE_BREAKPOINT,
  Icon,
  InlineNotice,
  Loading,
  NumberInput,
  PageAction,
  PageHeader,
  PageShell,
  SegmentedPicker,
  Select,
  type ListKeysOptions,
  type SegmentOption,
  type SelectOption,
  useCursorPager,
  useListKeys,
  useMediaQuery,
  useRowSelection,
  useSelectionMode,
  useToast,
} from '@inator/ui-kit/v2'
import { isApiError, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type {
  BulkEditResult,
  BuiltinClass,
  PlaceNode,
  Thing,
  ThingClass,
  ThingListItem,
  ThingRef,
  ThingSearch,
  ThingStatus,
} from '../../api/contracts'
import ListSwitcher from '../../components/ListSwitcher.vue'
import { DEFAULT_SEARCH_SETTING } from '../../lib/settingsLinks'
import ThingsSelectionBar from '../../components/ThingsSelectionBar.vue'
import ThingsTable from '../../components/ThingsTable.vue'
import ImportModal from '../../components/ImportModal.vue'
import SortControls from '../../components/SortControls.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import ThingQueryInput from '../../components/ThingQueryInput.vue'
import ThingTile from '../../components/ThingTile.vue'
import ThingTree from '../../components/ThingTree.vue'
import { slotNamesOf, slotOrderOf } from '../../lib/thingTree'
import ViewToggle from '../../components/ViewToggle.vue'
import { hiddenColumns } from '../../lib/builtin'
import { saveCsv } from '../../lib/csvExport'
import {
  type Layout,
  type PlacesShown,
  type QueryProblem,
  type QuerySort,
  type QueryVocabulary,
  keysAbout,
  queryClass,
  queryLayout,
  querySorts,
  withoutLayout,
  queryPlaces,
  queryProblem,
  queryTerm,
  builtinSections,
  refName,
  DEFAULT_SEARCH,
  QUERY_MAX_LENGTH,
  defaultFilters,
  hiddenByLabel,
  withDefaultSearch,
  withQueryAny,
  withQueryClass,
  withQueryLayout,
  withPlacesOnly,
  withQueryPlaces,
  withQuerySort,
  withQuerySorts,
  withQueryTerm,
} from '../../lib/thingQuery'
import { addPrefill, holderPath, holderSearch } from '../../lib/addPrefill'
import {
  type MaintenanceShown,
  type PhotoShown,
  type QueryRange,
  queryFlag,
  queryMaintenance,
  queryPhoto,
  queryRange,
  withQueryFlag,
  withQueryMaintenance,
  withQueryPhoto,
  withQueryRange,
} from '../../lib/queryFilters'
import { type ThingsState, withFilters } from '../../lib/lists'
import {
  type ClassColumns,
  classFieldColumns,
  contextOptions,
  fieldColumns,
  MAX_COLUMNS,
  pickedColumns,
  pickerOptions,
  type QueryColumns,
  queryColumns,
  shownColumns,
  shownPins,
  sortColumns,
  sortLine,
  storeClassColumns,
  storedClassColumns,
  storedShownFixed,
  storeShownFixed,
  useThingColumns,
  useThingPins,
} from '../../lib/thingTable'
import { placePathOptions } from '../../lib/things'
import {
  askedLayout,
  askedSort,
  layoutView,
  naturalDirection,
  offeredSorts,
  type SortModel,
  shownView,
  sortFigure,
  type ThingSortDirection,
  type ThingView,
  useStoredThingsView,
  useStoredTreeSweep,
  viewLayout,
} from '../../lib/view'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const figure = (thing: ThingListItem) => sortFigure(shownSort.value.key, thing)
// A sort no figure shows (a class field, Added, Maker): its value, named, on the second line.
const line = (thing: ThingListItem) =>
  figure(thing) ? '' : sortLine(thing, shownSort.value.key, fieldInfo.value)
// A saved search opened on the page (chosen in the list switcher, or
// `?list=`; one the page merely matches is not), until it is left: All
// things, its search cleared, or an address from outside (the menu's Things,
// Back). While one is, the view and the table's columns are its own, and a
// change of them is a change of it, saved by its Update; the page's own come
// back once it is left. `plain`: whether it searches for everything itself.
const opened = ref<{ plain: boolean } | null>(null)
const inSearch = computed(() => opened.value !== null && (opened.value.plain || !plainPage.value))
// The query sent is the one truth for the view too, as for the sort: the
// view switcher shows its last top-level `layout:` term (the default
// search's while what is typed says none) and writes the typed one. Picking
// the view the page has with nothing typed takes the typed term out. A
// search that names no layout shows the view last picked here, remembered
// between visits; one picked in a saved search is that search's alone.
const storedView = useStoredThingsView()
const searchLayout = computed(() => queryLayout(sentQuery.value))
const baseLayout = computed<Layout>(
  () => (overDefault.value ? queryLayout(baseSearch.value) : null) ?? viewLayout(storedView.value),
)
const view = computed<ThingView>({
  get: () =>
    searchLayout.value
      ? layoutView(searchLayout.value)
      : shownView(storedView.value, { tree: true }),
  set: (next) => {
    const layout = viewLayout(next)
    const typed = withQueryLayout(query.value, layout === baseLayout.value ? null : layout)
    if (!inSearch.value) storedView.value = next
    query.value = typed
  },
})
const {
  columns,
  query: columnsQuery,
  showOwn: showOwnColumns,
} = useThingColumns(
  () => inSearch.value,
  () => ({ pin: pinsQuery.value }),
)
// The columns pinned after Name (Columns' pin toggles), kept as the columns are.
const {
  pins,
  query: pinsQuery,
  showOwn: showOwnPins,
} = useThingPins(
  () => inSearch.value,
  () => ({ cols: columnsQuery.value }),
)
function leaveSearch() {
  if (opened.value === null) return
  opened.value = null
  showOwnColumns()
  showOwnPins()
}
// The workspace's classes (the search's names, the table's field columns) and
// the built-in fields its pages leave out (not offered as columns).
const classList = ref<ThingClass[]>([])
const hiddenBuiltins = ref<string[]>([])
// The fields the workspace added to Details and Purchase: columns like a class's.
const builtinList = ref<BuiltinClass[]>([])
// What the search suggests, and how it reads Details and Purchase over the default.
const vocabulary = ref<QueryVocabulary>({ classes: [], tags: [], places: [] })
const fieldInfo = computed(() => classFieldColumns(classList.value, builtinList.value))
const columnOptions = computed(() => pickerOptions(fieldInfo.value, hiddenBuiltins.value))
// The table as the query the list was loaded by shows it (not what is being
// typed): the one class it finds brings its first fields ("auto"), turned
// off or moved for that class alone; a column it fixes to one value (Status
// under status:owned) is left out, noted in Columns, unless turned on there.
// Class stays under the class, each cell its classes as applied, that one dimmed.
const STATUSES: readonly string[] = ['owned', 'wanted', 'gone']
function queryStatus(q: string): '' | ThingStatus {
  const value = queryTerm(q, 'status')?.value.toLowerCase() ?? ''
  return STATUSES.includes(value) ? (value as ThingStatus) : ''
}
const columnQuery = ref('')
const columnContext = computed<QueryColumns>(() =>
  queryColumns(queryClass(columnQuery.value), queryStatus(columnQuery.value), classList.value),
)
// The class's own choice, read where the context is (so the first request
// already asks for its fields), and again once one is made here.
const columnClass = computed(() => columnContext.value.classRef)
const choiceMade = ref(0)
const classChoice = computed<ClassColumns | null>(() => {
  void choiceMade.value
  return columnClass.value ? storedClassColumns(columnClass.value) : null
})
const shownFixed = ref(storedShownFixed())
const shown = computed<string[]>(() =>
  shownColumns(columns.value, columnContext.value, classChoice.value, shownFixed.value),
)
const shownOptions = computed(() =>
  contextOptions(columnOptions.value, columns.value, shown.value, columnContext.value),
)
// The pins the table shows (a pin an address or the page's own names but the
// columns lack is not held, and Columns does not count it).
const heldPins = computed(() => shownPins(shown.value, pins.value))
function pickColumns(next: string[]) {
  // Columns picked here are chosen, and so are the pins: one the table did not
  // show is let go, not held unasked once its column is added. A link's
  // columns are only shown, so they leave the page's own pins alone.
  if (heldPins.value.join(',') !== pins.value.join(',')) pins.value = heldPins.value
  const picked = pickedColumns(next, columns.value, columnContext.value, shownFixed.value)
  const ref = columnContext.value.classRef
  if (ref && picked.choice) {
    storeClassColumns(ref, picked.choice)
    choiceMade.value += 1
  }
  if (picked.shownFixed.join(',') !== shownFixed.value.join(',')) {
    storeShownFixed(picked.shownFixed)
    shownFixed.value = picked.shownFixed
  }
  if (picked.chosen.join(',') !== columns.value.join(',')) columns.value = picked.chosen
}
// The query sent is the one truth for the sort too, as for the filters: the Sort
// menu, its arrow and the table's header show its first `sort:` term (the
// default search's while what is typed says none; names A to Z without any)
// and write the typed ones. Its other terms stay, the ties' order (the table's
// headers show their arrows too), less the one picked. A pick of
// the order the page has with nothing typed takes the typed terms out.
const DEFAULT_SORT: QuerySort = { key: 'name', direction: 'asc' }
const searchSorts = computed(() => querySorts(sentQuery.value, vocabulary.value))
const shownSort = computed(() => searchSorts.value[0] ?? DEFAULT_SORT)
const baseSorts = computed(() => {
  const sorts = overDefault.value ? querySorts(baseSearch.value, vocabulary.value) : []
  return sorts.length ? sorts : [DEFAULT_SORT]
})
function sortTo(key: string, direction: ThingSortDirection) {
  const first = key.toLowerCase()
  const rest = searchSorts.value.slice(1).filter((one) => one.key !== first)
  const next = [{ key: first, direction }, ...rest]
  const base = baseSorts.value
  const asBase =
    next.length === base.length &&
    next.every((one, i) => one.key === base[i]?.key && one.direction === base[i]?.direction)
  query.value = asBase
    ? withQueryTerm(query.value, 'sort', null)
    : withQuerySorts(query.value, next)
}
const sort: SortModel = {
  field: computed(() => shownSort.value.key),
  direction: computed({
    get: () => shownSort.value.direction,
    set: (direction) => sortTo(shownSort.value.key, direction),
  }),
  offered: computed(() => offeredSorts(hiddenBuiltins.value)),
  // The base order's own field goes back to it; another starts at its natural direction.
  pick: (key) => {
    const base = baseSorts.value[0] as QuerySort
    sortTo(key, key === base.key ? base.direction : naturalDirection(key))
  },
}
// The columns the sorts add to the table after Name while they sort it, each sorted-by one it lacks.
const sortedColumns = computed(() =>
  sortColumns(
    searchSorts.value.map((one) => one.key),
    fieldInfo.value,
    hiddenBuiltins.value,
  ),
)
// The class fields the list asks values of: the table's, only while it shows.
const tableFields = computed<string[]>(() =>
  view.value === 'table' ? fieldColumns(shown.value) : [],
)
// Those the last first page was asked with: a change of the table's own
// (its query's class) needs no second load.
let askedTable = ''
// And first those the query `q` sorts by, for the cards' and rows' line and the table's column
// (a change of them is a change of the query, which loads the list anew).
const askedFields = (q: string): string[] =>
  [
    ...new Set([
      ...fieldColumns(querySorts(q, vocabulary.value).map((one) => one.key)),
      ...tableFields.value,
    ]),
  ].slice(0, MAX_COLUMNS)

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

// The query sent is the one truth for the class, the status, the tag, the
// place and whether places show: each filter beside the field shows its
// top-level term and writes it into what is typed. An address from before
// (`?status=wanted&tag=lab`, a tag's link on a Thing's page) comes in as
// those terms; a stale or hand-edited status is dropped, not sent.
// Things opens on the workspace's default search (Settings → General), the
// box empty: what is typed is laid over it (`withDefaultSearch`), a term
// about a key in place of the default's. So does an address that says
// nothing of what to find (the menu's Things), and one that says it is
// typed over the default (`?default=1`, the typed query as `q`). Any other
// query, the empty one of All things included, is searched by alone (`?q=`).
const initialStatus = firstQueryValue(route.query.status) ?? ''
// A dynamic list opened from the Lists page (`?list=<id>`): the list comes
// first and its search with it, so the first request is already the list's.
const listAsked = !!firstQueryValue(route.query.list)
function onDefault(): boolean {
  const saysWhatToFind = ['q', 'status', 'tag', 'place', 'list'].some(
    (key) => route.query[key] !== undefined,
  )
  return firstQueryValue(route.query.default) === '1' || !saysWhatToFind
}
const overDefault = ref(onDefault())
const query = ref(
  withFilters(
    firstQueryValue(route.query.q) ?? '',
    STATUSES.includes(initialStatus) ? initialStatus : null,
    (firstQueryValue(route.query.tag) ?? '').slice(0, 64) || null,
  ),
)
// An address from before `sort:` (`?sort=price&direction=desc`): a term in the search
// now, unless the search says its own, and in the address as a reload would write it.
const sortAsked = askedSort(route.query)
if (sortAsked && !querySorts(query.value).length) {
  query.value = withQuerySort(query.value, sortAsked.key, sortAsked.direction)
}
// And one from before `layout:` (`?view=table`) the same way.
const layoutAsked = askedLayout(route.query)
if (layoutAsked && !queryLayout(query.value)) {
  query.value = withQueryLayout(query.value, layoutAsked)
}
if (
  route.query.sort !== undefined ||
  route.query.direction !== undefined ||
  route.query.view !== undefined
) {
  const q = query.value.trim()
  void router.replace({
    query: {
      ...route.query,
      // As `reload` says them.
      q: overDefault.value ? q || undefined : q,
      default: overDefault.value && (q || route.query.place) ? '1' : undefined,
      sort: undefined,
      direction: undefined,
      view: undefined,
    },
  })
}
// Until the list asked for has come (or is known not to), nothing is asked of the server.
const holding = ref(listAsked)
// A place by its id, from an address or a view saved before the query took
// `place=`: searched within until the Place filter picks another.
const initialPlace = firstQueryValue(route.query.place) ?? ''
const place = ref(UUID.test(initialPlace) ? initialPlace : '')
const adding = ref(false)
const importing = ref(false)
const settings = useSettingsStore()
// What is asked of the server: the typed query, over the default search when the page is on it.
// A default the workspace can no longer search by (a class it names was
// renamed or deleted since it was saved) gives way to the built-in one, and
// the count line says so, so the page everyone lands on still loads.
const unreadableDefault = ref<{ text: string; message: string } | null>(null)
const baseSearch = computed(() =>
  unreadableDefault.value?.text === settings.defaultSearch
    ? DEFAULT_SEARCH
    : settings.defaultSearch,
)
const sentQuery = computed(() =>
  overDefault.value
    ? withDefaultSearch(baseSearch.value, query.value, vocabulary.value)
    : query.value.trim(),
)
const treeOn = computed(() => view.value === 'tree')
// The tree's "Places only": the places alone, every one with no search
// (the empty ones too, what the Places page showed), else those the search
// finds with the places they are in; a place's own page lists its Things.
// Off, the matches in only the places on the way to them. In the address
// (`places=all`, as All places had it before), so a link (the old /places,
// the dashboard's Places) opens it so.
const placesAsked = computed(() => firstQueryValue(route.query.places) === 'all')
const placesOnly = computed(() => treeOn.value && placesAsked.value)
// The tree's Places only: the list is the places the search finds, as with
// `is:place` (and none of the default's `-is:place`), though neither the box
// nor the filters say it. What is typed goes last as it was typed, so the
// server's complaint about it marks the box where it should (`typedProblem`).
const askedQuery = computed(() =>
  placesOnly.value
    ? withPlacesOnly(overDefault.value ? baseSearch.value : '', query.value, vocabulary.value)
    : sentQuery.value,
)
// Export CSV (the list switcher's menu): every Thing the list finds, as the
// search was sent (the default search in it) and in its order, with the
// table's columns as they show.
const toast = useToast()
const csvBusy = ref(false)
async function exportCsv() {
  csvBusy.value = true
  try {
    await saveCsv(
      await api.exportThingsCsv({
        q: askedQuery.value || undefined,
        within: place.value || undefined,
        columns: shown.value,
      }),
    )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The CSV could not be made'))
  } finally {
    csvBusy.value = false
  }
}
// The server reads at most QUERY_MAX_LENGTH of what is sent: the default and
// what is typed together, and under the tree's Places only its `is:place` too.
// The box holds what is left.
const typedRoom = computed(() => {
  const typed = query.value.trim()
  const asked = askedQuery.value
  const kept = asked.length - typed.length - (typed && asked !== typed ? 1 : 0)
  return QUERY_MAX_LENGTH - (kept ? kept + 1 : 0)
})
// A filter cleared over the default search undoes the default's term on its
// key too (`key:any`); otherwise it takes the typed term out.
function cleared(text: string, key: string): string {
  return overDefault.value && keysAbout(baseSearch.value, vocabulary.value).has(key)
    ? withQueryAny(text, key)
    : withQueryTerm(text, key, null)
}
const canEdit = settings.canEdit()
// Import and Export live in Settings → General → Contents. Only owners
// import: they also get "Import from a file" where things are added (the
// empty page here; the Add thing dialog has its own), which opens the same dialog.
const owner = ref(settings.isOwner())
// Closed on arrival, whatever the address filters (a tag on a Thing's page,
// a shared link): on a phone the panel is a sheet over the very results the
// link was for. The Filters button counts what is applied; the panel opens
// from it to clear it.
const filtersOpen = ref(false)

const statusOptions: SelectOption<'' | ThingStatus>[] = [
  { value: '', label: 'Any status' },
  { value: 'owned', label: 'Owned' },
  { value: 'wanted', label: 'Wanted' },
  { value: 'gone', label: 'Gone' },
]
const placesOptions: SelectOption<PlacesShown>[] = [
  { value: '', label: 'With places' },
  { value: 'without', label: 'Without places' },
  { value: 'only', label: 'Only places' },
]
const placesShown = computed(() => queryPlaces(sentQuery.value))
// The other `is:` terms go with the pick (`is:any` among them); Incomplete stays.
function pickPlaces(value: PlacesShown) {
  const keep = queryFlag(query.value, 'is', 'incomplete')
  const rest = withQueryFlag(withQueryTerm(query.value, 'is', null), 'is', 'incomplete', keep)
  query.value = letGo(withQueryPlaces(rest, value), 'is')
}
// A filter turned off: a term of the default search on its key goes too
// (`key:any`), unless what is typed still says something of the key, which
// already takes the default's place.
function letGo(text: string, key: string): string {
  return keysAbout(text, vocabulary.value).has(key) ? text : cleared(text, key)
}
// The Filters panel's other keys, each its own top-level term of the query as
// the class, status and tag are: Incomplete (`is:incomplete`), Photo (Any,
// With `has:photo`, Without `-has:photo`), Maintenance, and From/To for Price
// and the four dates.
const incomplete = computed(() => queryFlag(sentQuery.value, 'is', 'incomplete'))
// `is:` is one key: typed, is:incomplete lets the default search's -is:place
// go. The Places filter keeps what it showed, either way.
function pickIncomplete(on: boolean) {
  const places = placesShown.value
  const next = withQueryFlag(withQueryFlag(query.value, 'is', 'any', false), 'is', 'incomplete', on)
  query.value = letGo(withQueryPlaces(next, places), 'is')
}
const photoOptions: SegmentOption<PhotoShown>[] = [
  { value: '', label: 'Any' },
  { value: 'with', label: 'With' },
  { value: 'without', label: 'Without' },
]
const photo = computed(() => queryPhoto(sentQuery.value))
function pickPhoto(shown: PhotoShown) {
  query.value = letGo(withQueryPhoto(query.value, shown), 'has')
}
const maintenanceOptions: SelectOption<MaintenanceShown>[] = [
  { value: '', label: 'Any' },
  { value: 'planned', label: 'Planned' },
  { value: 'due', label: 'Due in 30 days' },
  { value: 'overdue', label: 'Overdue' },
  { value: 'none', label: 'None planned' },
]
const maintenance = computed(() => queryMaintenance(sentQuery.value))
function pickMaintenance(value: MaintenanceShown) {
  query.value = letGo(withQueryMaintenance(query.value, value), 'maintenance')
}
const RANGE_FILTERS = [
  { key: 'price', label: 'Price' },
  { key: 'bought', label: 'Bought' },
  { key: 'warranty', label: 'Warranty' },
  { key: 'added', label: 'Added' },
  { key: 'changed', label: 'Changed' },
] as const
type RangeKey = (typeof RANGE_FILTERS)[number]['key']
const DATE_FILTERS = RANGE_FILTERS.filter((one) => one.key !== 'price')
const ranges = computed(
  () =>
    Object.fromEntries(
      RANGE_FILTERS.map(({ key }) => [key, queryRange(sentQuery.value, key)]),
    ) as Record<RangeKey, QueryRange>,
)
// One end picked keeps the other the panel shows: one term says both.
function pickRange(key: RangeKey, side: keyof QueryRange, value: string | number | null) {
  const range = { ...ranges.value[key], [side]: value === null ? '' : String(value) }
  query.value = letGo(withQueryRange(query.value, key, range), key)
}
const priceEnd = (side: keyof QueryRange) => {
  const value = ranges.value.price[side]
  return value ? Number(value) : null
}
const placeOptions = ref<{ value: string; label: string }[]>([{ value: '', label: 'Everywhere' }])
const placeNames = ref(new Map<string, string>())
const tagOptions = ref<{ value: string; label: string }[]>([{ value: '', label: 'Any tag' }])
const classOptions = computed(() => [
  { value: '', label: 'Any class' },
  ...vocabulary.value.classes.map((item) => ({ value: refName(item.name), label: item.name })),
])
// The query is the one truth for the class: the selector shows its top-level
// class:x and writes class:x into it.
const queryClassRef = computed(() => {
  const ref = queryClass(sentQuery.value)
  return ref ? refName(ref) : ''
})
function pickClass(value: string) {
  query.value = value ? withQueryClass(query.value, value) : cleared(query.value, 'class')
}
const status = computed<'' | ThingStatus>(() => queryStatus(sentQuery.value))
function pickStatus(value: '' | ThingStatus) {
  query.value = value ? withQueryTerm(query.value, 'status', value) : cleared(query.value, 'status')
}
// A tag matches its whole name in any case, as the server reads it.
const tag = computed(() => {
  const value = queryTerm(sentQuery.value, 'tag')?.value.toLowerCase()
  return tagOptions.value.find((o) => o.value && o.value.toLowerCase() === value)?.value ?? ''
})
function pickTag(value: string) {
  query.value = value ? withQueryTerm(query.value, 'tag', value) : cleared(query.value, 'tag')
}
// The place the query's `place=` names by its whole name (`place:` finds
// every place whose name holds the value, so it shows no one place); the
// first of several of that name, which the query finds all of.
const placePicked = computed(() => {
  if (place.value) return place.value
  const term = queryTerm(sentQuery.value, 'place')
  if (term?.op !== '=') return ''
  const value = term.value.toLowerCase()
  if (!value) return ''
  for (const [id, name] of placeNames.value) if (name.toLowerCase() === value) return id
  return ''
})
// A place is written as `place=<its name>`, unless another place has that
// name too: then it is searched by its id (`within`), as the path picked says.
function pickPlace(id: string) {
  const name = placeNames.value.get(id)?.toLowerCase()
  const namesakes = name
    ? [...placeNames.value.values()].filter((other) => other.toLowerCase() === name).length
    : 0
  place.value = namesakes > 1 ? id : ''
  const named = namesakes === 1 ? (placeNames.value.get(id) ?? null) : null
  query.value = named
    ? withQueryTerm(query.value, 'place', named, '=')
    : id
      ? withQueryTerm(query.value, 'place', null)
      : cleared(query.value, 'place')
}
// The server's complaint about the query it was sent; shown while the field still holds it.
const sentProblem = ref<(QueryProblem & { query: string }) | null>(null)
const problem = computed<QueryProblem | null>(() => {
  const found = sentProblem.value
  if (!found || found.query !== query.value.trim()) return null
  const lead = query.value.length - query.value.trimStart().length
  return { message: found.message, start: found.start + lead, end: found.end + lead }
})
function problemOf(error: unknown, q: string): QueryProblem | null {
  return isApiError(error) && error.status === 422 ? queryProblem(q, error.body) : null
}
// The server read `sent`, the default search's terms before what was typed:
// a complaint about the typed part points into the field, one about the
// default's says so.
function typedProblem(found: QueryProblem, sent: string, typed: string): QueryProblem {
  const lead = sent.length - typed.length
  if (found.start >= lead) return { ...found, start: found.start - lead, end: found.end - lead }
  return { message: `In the default search: ${found.message}`, start: 0, end: 0 }
}
/** A ComboBox hands over one value, several, or nothing; a filter keeps one, '' for all. */
function pickedValue(value: string | string[] | null): string {
  return typeof value === 'string' ? value : ''
}

// The class counts once it names one of the workspace's classes.
const knownClass = computed(() =>
  classOptions.value.some((option) => option.value && option.value === queryClassRef.value),
)
const activeFilters = computed(
  () =>
    [
      status.value,
      placePicked.value,
      tag.value,
      knownClass.value,
      placesShown.value,
      incomplete.value,
      photo.value,
      maintenance.value,
      ...RANGE_FILTERS.map(({ key }) => ranges.value[key].from || ranges.value[key].to),
    ].filter(Boolean).length,
)
// Back to the default search's filters, or none without it.
function resetFilters() {
  place.value = ''
  let next = query.value
  for (const key of ['class', 'status', 'tag', 'place']) next = withQueryTerm(next, key, null)
  for (const { key } of RANGE_FILTERS) next = withQueryRange(next, key, { from: '', to: '' })
  next = withQueryMaintenance(withQueryPhoto(next, ''), '')
  query.value = withQueryPlaces(withQueryTerm(next, 'is', null), '')
}

const filtered = computed(() => !!(withQueryLayout(query.value, null) || place.value))
const workspaceEmpty = ref(false)

// A search over the default that finds nothing: what the default's filters
// hide of it. For each filter, how many the same search finds without it
// (`key:any` typed for its keys), and without all of them when there are
// several; a count each (one Thing asked for, its total read). A link puts
// the `key:any` terms into the box, where they show and can be taken out.
interface HiddenLink {
  label: string
  count: number
  /** The box's text that shows them. */
  text: string
  added: string
}
const hidden = ref<{ each: HiddenLink[]; all: HiddenLink | null } | null>(null)
async function hiddenByDefault(
  typed: string,
  signal: AbortSignal,
): Promise<{ each: HiddenLink[]; all: HiddenLink | null } | null> {
  const filters = defaultFilters(baseSearch.value, typed, vocabulary.value)
  if (!filters.length) return null
  const link = async (label: (count: number) => string, keys: string[]) => {
    const text = keys.reduce((next, key) => withQueryAny(next, key), typed)
    const page = await api.listThings(
      {
        q: withDefaultSearch(baseSearch.value, text, vocabulary.value),
        within: place.value || undefined,
        sort: 'name',
        direction: 'asc',
        limit: 1,
      },
      { signal },
    )
    const added = keys.map((key) => `${key}:any`).join(' ')
    return { label: label(page.total), count: page.total, text, added }
  }
  const allKeys = [...new Set(filters.flatMap((one) => one.keys))]
  const [all, ...each] = await Promise.all([
    filters.length > 1 ? link(() => 'Search without defaults', allKeys) : null,
    ...filters.map((one) => link((count) => hiddenByLabel(one.terms, count), one.keys)),
  ])
  const shown = each.filter((one): one is HiddenLink => !!one?.count)
  const wider = all?.count ? all : null
  return shown.length || wider ? { each: shown, all: wider } : null
}

// The search the list now shown was asked with ("Select all 312" acts by it).
const listedSearch = ref<ThingSearch | null>(null)

// After a bulk action the list comes again as long as it was (at most a
// request's worth), so what failed is still there, picked.
const PAGE = 50
let refill = PAGE
// The lists a page more made (its first page has none before it): the tree
// draws one of them on from what it drew, and any other list anew.
const pagedOn = new WeakSet<readonly ThingListItem[]>()
const appended = (list: readonly ThingListItem[]) => pagedOn.has(toRaw(list))
const pager = useCursorPager<ThingListItem>({
  mergeItems: (current, incoming) => {
    const merged = [...current, ...incoming]
    if (current.length) pagedOn.add(merged)
    return merged
  },
  fetchPage: async (cursor, { signal }) => {
    const limit = cursor ? PAGE : refill
    refill = PAGE
    // The first request already carries the workspace's own default search.
    if (overDefault.value) await settings.load()
    const typed = query.value.trim()
    if (!cursor) loadedFinds = finds(query.value)
    // A next page goes on from the search its first page was asked with: the
    // box may be typed on (or its view switched) before the list loads anew.
    // (A change of place loads it anew at once.)
    const listed = cursor ? listedSearch.value : null
    let q = listed ? (listed.q ?? '') : askedQuery.value
    // A class's own columns need the classes: a first page under `class:`
    // waits for them, so that it asks for those columns itself.
    if (!cursor && !classesKnown && queryClass(q)) await classesLoad
    const tableFor = (asked: string) => {
      if (cursor) return
      columnQuery.value = asked
      askedTable = tableFields.value.join(',')
    }
    tableFor(q)
    try {
      const ask = () =>
        api.listThings(
          {
            q: q || undefined,
            within: place.value || undefined,
            // The query's `sort:` terms order the list; without them, names A to Z.
            sort: 'name',
            direction: 'asc',
            fields: askedFields(q).length ? askedFields(q) : undefined,
            limit,
            cursor: cursor ?? undefined,
          },
          { signal },
        )
      let page: Awaited<ReturnType<typeof ask>>
      try {
        page = await ask()
      } catch (error) {
        const found = problemOf(error, q)
        if (cursor || !found || !overDefault.value || baseSearch.value === DEFAULT_SEARCH) {
          throw error
        }
        if (found.start >= q.length - typed.length) throw error
        unreadableDefault.value = { text: settings.defaultSearch, message: found.message }
        q = askedQuery.value
        tableFor(q)
        page = await ask()
      }
      sentProblem.value = null
      // What an action over the whole search sends: the search as asked.
      if (!cursor) listedSearch.value = { q: q || undefined, within: place.value || undefined }
      // Nothing owned outside the places on arrival: is there anything at
      // all? An empty workspace offers its first Thing and the import.
      workspaceEmpty.value =
        !cursor && !page.items.length && overDefault.value && !typed && !place.value
          ? !(await api.listThings({ limit: 1 }, { signal })).items.length
          : false
      if (!cursor) {
        hidden.value = null
        if (!page.items.length && overDefault.value && (typed || place.value)) {
          // Only a hint: a count that fails leaves the plain "Nothing matches".
          const found = await hiddenByDefault(typed, signal).catch(() => null)
          if (!signal.aborted) hidden.value = found
        }
      }
      return page
    } catch (error) {
      const found = problemOf(error, q)
      if (found) sentProblem.value = { ...typedProblem(found, q, typed), query: typed }
      throw error
    }
  },
  // A query the server cannot read is said under the field, not over the list.
  errorMessage: (error, phase) =>
    isApiError(error) && error.status === 422 && sentProblem.value
      ? ''
      : requestFailureMessage(
          error,
          phase === 'reset' ? 'Things could not be loaded' : 'More things could not be loaded',
        ),
})
const { items, loading, loadError, total, loaded } = pager
// A query the server refused has no results: until one it reads is answered,
// the page shows neither the Things of an earlier search nor "Nothing
// matches", only the complaint under the field.
const refused = computed(() => !!sentProblem.value)

// Selection, as in the kit's settings lists: Select (or a shift-click, or a
// long press on a phone) enters it; a click or Enter/Space then picks a
// Thing, a shift-click the run since the last one; Done or Esc leaves it.
// "Select all 312" is every Thing the search finds, loaded or not (the page
// loads them 50 at a time): Move, Status, Add class and Delete go to the
// server by the search, less the Things let go. A new search ends it. Owners
// and editors only: a viewer changes nothing, lists included, so has no Select.
const phone = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)
const found = computed(() => (refused.value ? [] : (items.value as ThingListItem[])))
const sel = useRowSelection(found, found, () => canEdit, {
  total,
  matchAll: true,
  search: () => `${askedQuery.value}\n${place.value}`,
})
const { selecting, toggleSelecting, onRow, onRowKey, press, unpress, listKeys } = useSelectionMode(
  sel,
  phone,
  (thing) => void router.push(`/things/${thing.id}`),
)
// The tree names a slot's Things by their slot (CPU, RAM) and puts them first, in the class's order.
const slotNames = computed(() => slotNamesOf(classList.value))
const slotOrder = computed(() => slotOrderOf(classList.value))
const placeNodes = ref<PlaceNode[]>([])
// Every place, not only those the search finds: Places only with no search
// (an order alone is none).
const allPlaces = computed(
  () =>
    placesOnly.value &&
    !withQueryTerm(withQueryLayout(query.value, null), 'sort', null) &&
    !place.value,
)
const thingTree = useTemplateRef<InstanceType<typeof ThingTree>>('thingTree')
// The keys over the list, the same on the cards, the table and the tree
// (the kit's `useListKeys`): from anywhere on the page outside a field, the
// first arrow puts the focus on the Thing worked on last if it is in view
// (Back from its page comes back to it), else on the first in view; ↓ from
// the search goes into the list, ↑ from its first Thing and Esc come back,
// "/" goes to the search. Enter opens a Thing; an owner's or an editor's
// Space picks it (entering selection) and Shift with an arrow picks the run.
const queryField = useTemplateRef('queryField')
const thingOf = (item: HTMLElement) => {
  const key = item.closest<HTMLElement>('[data-key]')?.dataset.key
  return found.value.find((one) => one.id === key)
}
const listKeyOptions: Partial<ListKeysOptions> = {
  page: { search: queryField, remember: 'things' },
  open: (item) => {
    const thing = thingOf(item)
    if (thing) void router.push(`/things/${thing.id}`)
  },
  ...listKeys(thingOf),
  pickable: canEdit,
}
// The tiles as the grid lays them out: one in the Tab order, the arrows by its columns.
useListKeys(useTemplateRef<HTMLElement>('tilesGrid'), {
  ...listKeyOptions,
  items: '.t-tile',
  layout: 'grid',
})
const openAllLabel = computed(() => (thingTree.value?.allOpen ? 'Close all' : 'Open all'))
// The tree's last Open all or Close all, remembered: every level open before
// either was picked. A new search draws the tree so again; the same one in
// another order (`treeSearch` the same) keeps what is open as it is, and a
// node's contents come in the page's order (`treeOrder`) too.
const treeSweep = useStoredTreeSweep()
function sweepTree() {
  const tree = thingTree.value
  if (!tree) return
  treeSweep.value = tree.allOpen ? 'closed' : 'open'
  if (tree.allOpen) tree.closeAll()
  else tree.openAll()
}
const treeSearch = computed(
  () => `${withQueryTerm(askedQuery.value, 'sort', null)}\n${place.value}`,
)
// By name, the tree's own way (`10` after `9`), unless the page sorts otherwise.
const treeOrder = computed(() => {
  const sorts = searchSorts.value
  const byName = sorts.length === 1 && sorts[0]?.key === 'name' && sorts[0].direction === 'asc'
  return sorts.length && !byName ? withQuerySorts('', sorts) : ''
})
function togglePlacesOnly() {
  void router.replace({
    query: { ...route.query, places: placesAsked.value ? undefined : 'all' },
  })
}
// One Add dialog: a Thing, or one inside a place (the tree's Add inside).
const addParent = ref<ThingRef | null>(null)
// The Thing the search's `in:` or `parent:` names, looked up as Add opens.
const addHolder = ref<ThingRef[]>([])
async function addThing(parent: ThingRef | null = null) {
  addParent.value = parent
  addHolder.value = parent ? [] : await lookUpHolder()
  adding.value = true
}
async function lookUpHolder(): Promise<ThingRef[]> {
  const q = holderSearch(sentQuery.value, place.value)
  if (!q) return []
  try {
    const { items } = await api.listThings({ q, limit: 2 })
    const [one] = items
    return items.length === 1 && one ? holderPath(one) : []
  } catch {
    // Not found out: the dialog starts with no place, as it always could.
    return []
  }
}
// It starts as the search shown pins it: wanted under `status:wanted`, with
// the search's one tag, class and place (a dynamic list's search included).
const addStart = computed(() =>
  addPrefill(sentQuery.value, {
    status: status.value,
    tag: tag.value,
    classes: classList.value,
    places: placeNodes.value,
    within: place.value,
    holder: addHolder.value,
  }),
)
function treePress(event: MouseEvent | KeyboardEvent, thing: ThingListItem) {
  if (event instanceof MouseEvent) onRow(event, thing)
  else onRowKey(thing)
}
function pickedState(thing: ThingListItem): boolean | undefined {
  return selecting.value ? sel.picked.value.has(thing.id) : undefined
}
// A shift-click picks; it does not select the text of the rows between.
function noTextRun(event: MouseEvent) {
  if (event.shiftKey && canEdit) event.preventDefault()
}
// A bulk action is running: selection stays until it has finished, so its
// result reaches the page (`bulkFinished`) and the list loads again.
const bulkBusy = ref(false)
// Esc leaves selection unless a dialog over the page takes it.
function onKey(event: KeyboardEvent) {
  if (event.key !== 'Escape' || !selecting.value || event.defaultPrevented) return
  if (bulkBusy.value) return
  if (document.querySelector('dialog[open]')) return
  toggleSelecting()
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
// A bulk action ran: what failed stays picked, the rest is let go of (all
// done: selecting ends), and the list loads again as long as it was.
function bulkFinished(failed: string[]) {
  sel.pickAll(false)
  sel.picked.value = new Set(failed)
  if (!failed.length) selecting.value = false
  refill = Math.min(200, Math.max(PAGE, items.value.length))
  void pager.reset()
}

// Edit N things applied: said, with Undo, which puts every one of them back
// (all or none, as the edit went) and loads the list again.
function bulkEdited(result: BulkEditResult) {
  const edited = `Edited ${result.changing} ${result.changing === 1 ? 'thing' : 'things'}`
  const editId = result.edit_id
  if (!editId) {
    toast.success(edited)
    return
  }
  // Undo is the only way back, so the toast stays until dismissed: a
  // keyboard user reaches its button last (the column ends the body).
  toast.success(edited, {
    duration: 0,
    action: { label: 'Undo', run: () => void undoEdit(editId) },
  })
}
async function undoEdit(editId: string) {
  try {
    const undone = await api.undoBulkEdit(editId)
    const gone = undone.gone ? `; ${undone.gone} deleted since stay deleted` : ''
    toast.success(
      `Put back ${undone.restored} ${undone.restored === 1 ? 'thing' : 'things'}${gone}`,
    )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The edit could not be undone'))
  }
  reloadList()
}

// The search finds another count than the bar said: the list as it is now.
function reloadList() {
  refill = Math.min(200, Math.max(PAGE, items.value.length))
  void pager.reset()
}

async function loadChoices() {
  try {
    const [tree, tags, builtins, lists] = await Promise.all([
      api.placeTree(),
      api.tags(),
      // Without them every sort stays offered.
      api.builtinClasses().catch(() => null),
      // Without them list: suggests no names; it still searches.
      api.lists().catch(() => null),
    ])
    if (builtins) {
      hiddenBuiltins.value = hiddenColumns(builtins.items)
      builtinList.value = builtins.items
    }
    placeOptions.value = [{ value: '', label: 'Everywhere' }, ...placePathOptions(tree.items)]
    placeNames.value = new Map(tree.items.map((item) => [item.id, item.name]))
    placeNodes.value = tree.items
    tagOptions.value = [
      { value: '', label: 'Any tag' },
      ...tags.map((item) => ({ value: item.name, label: item.name })),
    ]
    vocabulary.value = {
      ...vocabulary.value,
      tags: tags.map((item) => item.name),
      places: [...new Set(tree.items.map((item) => item.name))],
      lists: lists ? lists.items.map((item) => item.name) : [],
      sections: builtins ? builtinSections(builtins.items) : {},
    }
  } catch {
    // The filters keep their defaults; the list itself reports its own failure.
  }
}

let searchTimer: ReturnType<typeof setTimeout> | undefined
// What the typed query finds, as the list was last loaded by it: a change of
// its `layout:` terms alone changes how the list shows, not what it finds,
// and asks nothing of the server (unless it refused the query).
const finds = (q: string) => withoutLayout(q) ?? q
let loadedFinds: string | null = null
watch(query, (next) => {
  clearTimeout(searchTimer)
  if (finds(next) === loadedFinds && !sentProblem.value) {
    if (!holding.value && router.currentRoute.value.path === '/things') replaceAddress()
    return
  }
  searchTimer = setTimeout(reload, 250)
})
// Typed and tapped a row at once: the search must not land on the next page.
onBeforeUnmount(() => clearTimeout(searchTimer))
// Back or forward to another query of this page; the address without one is the default search.
watch(
  () => {
    const q = firstQueryValue(route.query.q)
    return `${onDefault() ? 1 : 0}${q ?? ''}`
  },
  (next) => {
    if (route.path !== '/things') return
    const over = next.startsWith('1')
    const q = next.slice(1)
    if (over === overDefault.value && q === query.value.trim()) return
    // Not the search's own state: the address says the columns too (`useThingColumns`).
    opened.value = null
    overDefault.value = over
    query.value = q
  },
)
// An older address's `?view=` reached on this page: its term in the box, as on arrival.
watch(
  () => route.query.view,
  () => {
    const asked = askedLayout(route.query)
    if (route.path !== '/things' || !asked) return
    const next = withQueryLayout(query.value, asked)
    if (next !== query.value) query.value = next
    else replaceAddress()
  },
)
// The default search saved in Settings (a dialog over this page) applies at once.
watch(
  () => settings.defaultSearchSaved,
  () => {
    if (overDefault.value) reload()
  },
)
// On or off it at once, not once the typing pause has passed: one request.
watch(overDefault, () => {
  clearTimeout(searchTimer)
  reload()
})
watch(place, reload)
// Places only on or off, or the tree left with it on: another list, at once.
watch(placesOnly, () => {
  clearTimeout(searchTimer)
  reload()
})
watch(
  () => tableFields.value.join(','),
  (next) => {
    if (next !== askedTable) reload()
  },
)

// What an import brought shows at once, with its places and tags in the filters.
function imported() {
  void pager.reset()
  void loadChoices()
}

function reload() {
  if (holding.value) return
  // Under a dialog with an address of its own (Settings over this page, where
  // the default search is saved) only the list loads again: replacing the
  // address would close the dialog, and nothing the address says changed.
  if (router.currentRoute.value.path === '/things') replaceAddress()
  void pager.reset()
}

function replaceAddress() {
  const q = query.value.trim()
  void router.replace({
    path: '/things',
    query: {
      ...route.query,
      // Over the default search: what is typed, said to be over it unless
      // nothing else is said. Without it: the query, even an empty one.
      q: overDefault.value ? q || undefined : q,
      default: overDefault.value && (q || place.value) ? '1' : undefined,
      // In the query now, where an older link had them.
      status: undefined,
      tag: undefined,
      place: place.value || undefined,
      // In the query now, where an older link had them.
      sort: undefined,
      direction: undefined,
      // In the query now (`layout:`), where an older link had it.
      view: undefined,
      // Said here too: a list changes these at once, and each replace
      // starts from the address as it was before any of them.
      cols: columnsQuery.value,
      pin: pinsQuery.value,
      // A list opened from the Lists page is applied once; the address then says its state.
      list: undefined,
    },
  })
}

// What a dynamic list keeps of the page, and what picking one does to it.
const pageState = computed<ThingsState>(() => ({
  q: sentQuery.value,
  place: place.value,
  view: view.value,
  columns: columns.value,
  pins: pins.value,
  sort: shownSort.value.key,
  direction: shownSort.value.direction,
}))
// All things: nothing in the search box and no place, the default search or none.
// A `layout:` term finds every Thing: the page with one alone is All things too.
const plainPage = computed(() => !withQueryLayout(query.value, null) && !place.value)
// The opened search's own cleared from the box: the page's own columns again.
watch(inSearch, (now) => {
  if (!now) leaveSearch()
})
// A list's query is searched by alone, as All things' empty one.
function applyState(next: ThingsState) {
  opened.value = { plain: !withQueryLayout(next.q, null) && !UUID.test(next.place) }
  // First: the columns' own replace of the address (`useThingColumns`) then
  // goes before the page's whole one, which off the default search is at
  // once, and does not undo it.
  columns.value = next.columns
  pins.value = next.pins
  overDefault.value = false
  // Its sort and its view are in its query (`stateOf`).
  query.value = next.q
  place.value = UUID.test(next.place) ? next.place : ''
}
// All things: the list's search, place and columns go.
function resetPage() {
  leaveSearch()
  overDefault.value = false
  query.value = ''
  place.value = ''
}

function added(thing: Thing) {
  void router.push(`/things/${thing.id}`)
}

// "12 things"; under the tree's Places only, where the list is the places, "6 places".
function counted(count: number, matching: boolean, noun = 'thing'): string {
  const words = `${count} ${count === 1 ? noun : `${noun}s`}`
  return matching ? `${words} match` : words
}
// Over a default search that filters: the count says so, its query in the
// link's tooltip, the link to where it is set (Settings → General).
const defaultShown = computed(() => overDefault.value && !!baseSearch.value.trim())
// The default search's own reading failure, if the one set is what failed.
const defaultUnreadable = computed(() =>
  unreadableDefault.value?.text === settings.defaultSearch ? unreadableDefault.value : null,
)
const defaultTitle = computed(() =>
  defaultUnreadable.value
    ? `The default search ${settings.defaultSearch} can no longer be read (${defaultUnreadable.value.message}): showing ${DEFAULT_SEARCH} until it is changed in Settings → General`
    : `Default search: ${settings.defaultSearch}`,
)
const subtitle = computed(() =>
  typeof total.value === 'number'
    ? counted(total.value, filtered.value, placesOnly.value ? 'place' : 'thing')
    : '',
)
// The count on a narrow screen: the number alone, "248", "2 match".
const shortSubtitle = computed(() =>
  typeof total.value === 'number' ? `${total.value}${filtered.value ? ' match' : ''}` : '',
)
// Until the count comes (on arrival, and while a new search or filter loads)
// the results' head shows a placeholder where it will stand.
// A query the server could not read brings no count, so nothing waits for
// one; the head shows none, as it does when the list fails to load.
const countPending = computed(
  () =>
    total.value === null && !loadError.value && !problem.value && (loading.value || !loaded.value),
)

// The classes the search suggests, on their own: the other filters do not wait for them.
let classesKnown = false
let classesLoad: Promise<void> = Promise.resolve()
async function loadClasses() {
  try {
    const classes = await api.classes()
    vocabulary.value = {
      ...vocabulary.value,
      classes: classes.items.map((item) => ({ name: item.name, fields: item.fields })),
    }
    classList.value = classes.items
  } catch {
    // The search suggests no class names; it still searches.
  } finally {
    classesKnown = true
  }
}

// The list asked for has been applied, or is not there: the page asks for what it now shows.
async function listSettled() {
  if (!holding.value) return
  // The watchers of what the list changed run first; the one request is this.
  await nextTick()
  holding.value = false
  clearTimeout(searchTimer)
  reload()
}

onMounted(() => {
  // First: a first page under `class:` waits for them.
  classesLoad = loadClasses()
  if (!holding.value) void pager.reset()
  void loadChoices()
})
</script>

<template>
  <PageShell>
    <PageHeader title="Things">
      <template #actions>
        <!-- Scan: a label's QR code or number to its Thing (views/things/ScanView.vue). -->
        <!-- Its icon alone, quiet as the header's icon buttons are: Add thing stays
             the page's one primary action (a phone's floating one). -->
        <Button v-if="!selecting" to="/scan" icon-only aria-label="Scan" title="Scan a label">
          <template #icon><Icon name="scan" /></template>
        </Button>
        <PageAction v-if="canEdit && !selecting" label="Add thing" @click="addThing()">
          <template #icon><Icon name="add" /></template>
        </PageAction>
      </template>
    </PageHeader>

    <div class="t-stack">
      <Card>
        <CardContent padding="compact">
          <FilterToolbar
            v-model:show-filters="filtersOpen"
            :active-count="activeFilters"
            @reset="resetFilters"
          >
            <template #search>
              <ThingQueryInput
                ref="queryField"
                v-model="query"
                :vocabulary="vocabulary"
                :problem="problem"
                :max-length="typedRoom"
              />
            </template>
            <!-- Two columns on a desktop, the keyboard down the first, then the
               second: what narrows the Things down, then their numbers and
               dates. The phone's sheet is one column. -->
            <FilterColumn>
              <FilterField label="Class">
                <ComboBox
                  :model-value="queryClassRef"
                  :options="classOptions"
                  aria-label="Class"
                  @update:model-value="pickClass(pickedValue($event))"
                />
              </FilterField>
              <FilterField label="Status">
                <Select
                  :model-value="status"
                  :options="statusOptions"
                  aria-label="Status"
                  @update:model-value="pickStatus($event ?? '')"
                />
              </FilterField>
              <FilterField label="Places">
                <Select
                  :model-value="placesShown"
                  :options="placesOptions"
                  aria-label="Places"
                  @update:model-value="pickPlaces($event ?? '')"
                />
              </FilterField>
              <FilterField label="Place">
                <ComboBox
                  :model-value="placePicked"
                  :options="placeOptions"
                  aria-label="Place"
                  @update:model-value="pickPlace(pickedValue($event))"
                />
              </FilterField>
              <FilterField label="Tag">
                <ComboBox
                  :model-value="tag"
                  :options="tagOptions"
                  aria-label="Tag"
                  @update:model-value="pickTag(pickedValue($event))"
                />
              </FilterField>
              <FilterField label="Only" group>
                <Checkbox
                  :model-value="incomplete"
                  aria-label="Incomplete"
                  description="A class misses a required field or a slot"
                  @update:model-value="pickIncomplete($event)"
                  >Incomplete</Checkbox
                >
              </FilterField>
              <FilterField label="Photo" group>
                <SegmentedPicker
                  :model-value="photo"
                  :options="photoOptions"
                  aria-label="Photo"
                  @update:model-value="pickPhoto($event)"
                />
              </FilterField>
            </FilterColumn>
            <FilterColumn>
              <FilterField label="Price" group>
                <FormGrid>
                  <NumberInput
                    :model-value="priceEnd('from')"
                    :min="0"
                    :max="priceEnd('to') ?? undefined"
                    placeholder="From"
                    aria-label="Price from"
                    @update:model-value="pickRange('price', 'from', $event)"
                  />
                  <NumberInput
                    :model-value="priceEnd('to')"
                    :min="priceEnd('from') ?? 0"
                    placeholder="To"
                    aria-label="Price to"
                    @update:model-value="pickRange('price', 'to', $event)"
                  />
                </FormGrid>
              </FilterField>
              <!-- Two dates side by side fill the panel's line: no × beside each (Reset,
                 or the date's own keys, clear one). -->
              <FilterField v-for="one in DATE_FILTERS" :key="one.key" :label="one.label" group>
                <FormGrid>
                  <DateInput
                    :model-value="ranges[one.key].from || null"
                    :max="ranges[one.key].to || undefined"
                    placeholder="From"
                    :aria-label="`${one.label} from`"
                    @update:model-value="pickRange(one.key, 'from', $event)"
                  />
                  <DateInput
                    :model-value="ranges[one.key].to || null"
                    :min="ranges[one.key].from || undefined"
                    placeholder="To"
                    :aria-label="`${one.label} to`"
                    @update:model-value="pickRange(one.key, 'to', $event)"
                  />
                </FormGrid>
              </FilterField>
              <FilterField label="Maintenance">
                <Select
                  :model-value="maintenance"
                  :options="maintenanceOptions"
                  aria-label="Maintenance"
                  @update:model-value="pickMaintenance($event ?? '')"
                />
              </FilterField>
            </FilterColumn>
            <!-- A desktop's line holds them all; on a phone they are the second
               line, the view as its icons alone so the two fit it. -->
            <template #trailing>
              <SortControls :sort="sort" />
              <ViewToggle v-model="view" table tree icon-only="phone" />
            </template>
          </FilterToolbar>
        </CardContent>
      </Card>

      <InlineNotice v-if="loadError" tone="error">
        {{ loadError }}
        <template #actions>
          <Button size="small" @click="reload">Try again</Button>
        </template>
      </InlineNotice>

      <!-- The results under one head, the same in each view: the list shown
           (a switcher), the count, and the table's Columns. -->
      <Card class="t-results">
        <div class="t-results__head">
          <ListSwitcher
            :state="pageState"
            :can-edit="canEdit"
            :plain="plainPage"
            :open="inSearch"
            :exportable="!!found.length && !refused && !csvBusy"
            @export="exportCsv"
            @apply="applyState"
            @reset="resetPage"
            @settled="listSettled"
          />
          <span class="t-results__count">
            <span v-if="countPending" class="t-count-pending" aria-hidden="true" />
            <!-- A refused query has no count; that it is over the default
                 search still holds, and is said. -->
            <!-- Under 390 the words go short, "248 · default": in full they ran
                 into Select as "default s…". The full words stay for a screen
                 reader; the link keeps its name and title. -->
            <template v-else-if="subtitle || refused"
              ><span v-if="subtitle" class="t-count-words" :data-short="shortSubtitle"
                ><span class="t-count-full">{{ subtitle }}</span></span
              ><template v-if="defaultShown"
                ><template v-if="subtitle"> · </template
                ><RouterLink
                  class="t-default-search"
                  :to="DEFAULT_SEARCH_SETTING"
                  :title="defaultTitle"
                  :aria-label="`${defaultTitle}. Change it in Settings`"
                  ><span
                    class="t-count-words"
                    :data-short="defaultUnreadable ? 'default unreadable' : 'default'"
                    ><span class="t-count-full">{{
                      defaultUnreadable ? 'default search unreadable' : 'default search'
                    }}</span></span
                  ></RouterLink
                ></template
              ></template
            >
          </span>
          <ColumnPicker
            v-if="view === 'table'"
            :model-value="shown"
            :options="shownOptions"
            :pinned="heldPins"
            @update:model-value="pickColumns"
            @update:pinned="pins = $event"
          />
          <!-- The tree's map: the matches in their places, or the places alone. Ghosts, as the
               switcher at the line's start: triggers in a head, not a row's
               actions (quiet's frame is for those). -->
          <Button
            v-if="treeOn"
            size="small"
            variant="ghost"
            class="t-places-only"
            :icon-only="phone"
            :aria-pressed="placesAsked"
            :aria-label="phone ? 'Places only' : undefined"
            title="Only the places, the empty ones too, each with how many Things it holds"
            @click="togglePlacesOnly"
          >
            <template #icon><Icon name="places" /></template>
            Places only
          </Button>
          <!-- Every level opened at once, down to what holds nothing; again, all closed. -->
          <Button
            v-if="treeOn && thingTree?.canOpenAll"
            size="small"
            variant="ghost"
            class="t-open-all"
            :icon-only="phone"
            :aria-label="phone ? openAllLabel : undefined"
            :title="thingTree?.allOpen ? 'Close every level' : 'Open every level, down to the last part'"
            @click="sweepTree"
          >
            <!-- Close all: the arrow turned up, the way the rows fold. -->
            <template #icon>
              <Icon name="expand" :class="{ 't-open-all__icon--close': thingTree?.allOpen }" />
            </template>
            {{ openAllLabel }}
          </Button>
          <!-- Select acts on the list, so it ends the list's head: its icon
               alone, as quiet as the count beside it; selecting, the same
               button is Done in the same place. -->
          <Button
            v-if="canEdit"
            size="small"
            variant="quiet"
            icon-only
            class="t-select-toggle"
            :aria-label="selecting ? 'Done' : 'Select'"
            :title="selecting ? 'Done selecting (Esc)' : 'Select things (or shift-click one)'"
            :aria-pressed="selecting"
            :disabled="selecting ? bulkBusy : !found.length"
            @click="toggleSelecting"
          >
            <template #icon><Icon :name="selecting ? 'done' : 'tasks'" /></template>
          </Button>
        </div>
        <Loading v-if="(holding || loading) && !found.length" label="Loading things…" />
        <template v-else-if="refused" />
        <template
          v-else-if="!found.length && !loadError && !(treeOn && allPlaces && placeNodes.length)"
        >
          <EmptyState
            v-if="filtered && !workspaceEmpty"
            title="Nothing matches"
            :description="
              hidden ? 'Try another word, or clear a default filter:' : 'Try another word, or clear a filter.'
            "
            compact
          >
            <template v-if="hidden" #default>
              <ul class="t-hidden" aria-label="Hidden by the default search">
                <li v-for="one in hidden.each" :key="one.added">
                  {{ one.label }}
                  ·
                  <button
                    type="button"
                    class="t-hidden__show"
                    :title="`Adds ${one.added} to the search`"
                    @click="query = one.text"
                  >
                    {{ one.count === 1 ? 'Show it' : 'Show them' }}
                  </button>
                </li>
                <li v-if="hidden.all">
                  <button
                    type="button"
                    class="t-hidden__show"
                    :title="`Adds ${hidden.all.added} to the search`"
                    @click="query = hidden.all.text"
                  >
                    {{ hidden.all.label }}
                  </button>
                  ({{ hidden.all.count }})
                </li>
              </ul>
            </template>
          </EmptyState>
          <EmptyState
            v-else
            title="No things yet"
            description="Add the first one: a room, a box, or anything you own."
          >
            <template #actions>
              <Button v-if="canEdit" variant="primary" @click="addThing()">Add thing</Button>
              <Button v-if="owner" variant="quiet" @click="importing = true">
                Import from a file
              </Button>
            </template>
          </EmptyState>
        </template>
        <ThingsTable
          v-else-if="view === 'table'"
          :columns="shown"
          :pins="heldPins"
          :items="found"
          :options="shownOptions"
          @update:columns="pickColumns"
          :fields="fieldInfo"
          :left-out-class="columnContext.leftOut?.id"
          :sort="shownSort"
          :then-by="searchSorts.slice(1)"
          :sorted="sortedColumns"
          :picked="selecting ? sel.picked.value : undefined"
          :column-picker="false"
          :pickable="canEdit"
          :keys="listKeyOptions"
          @sort="sortTo($event.key, $event.direction)"
          @press="onRow"
          @hold="(event, thing) => press(thing, event)"
          @release="unpress"
        />
        <ThingTree
          v-else-if="treeOn && (found.length || (allPlaces && placeNodes.length))"
          ref="thingTree"
          :matches="found"
          :slot-names="slotNames"
          :slot-order="slotOrder"
          :places="placeNodes"
          :all-places="allPlaces"
          :places-only="placesOnly"
          :browse="!filtered"
          :can-add="canEdit"
          :picked="selecting ? sel.picked.value : undefined"
          :pickable="canEdit"
          :keys="listKeyOptions"
          :figure="figure"
          :sorted="line"
          :appended="appended"
          :search="treeSearch"
          :order="treeOrder"
          :swept="treeSweep"
          @add-inside="addThing"
          @press="treePress"
          @hold="(event, thing) => press(thing, event)"
          @release="unpress"
        />
        <CardContent v-else-if="found.length" padding="even">
          <div ref="tilesGrid" class="t-tiles">
            <ThingTile
              v-for="thing in found"
              :key="thing.id"
              :thing="thing"
              :figure="figure(thing) || line(thing)"
              :selected="pickedState(thing)"
              :pickable="canEdit"
              @press="onRow($event, thing)"
              @mousedown="noTextRun"
              @hold="press(thing, $event)"
              @release="unpress"
            />
          </div>
        </CardContent>
      </Card>
      <AutoLoadMore :pager="pager" />
      <ThingsSelectionBar
        v-if="selecting"
        v-model:busy="bulkBusy"
        :picked="sel.pickedItems.value"
        :all-picked="sel.allPicked.value"
        :count="sel.count.value"
        :all-count="sel.allCount.value"
        :scope="sel.scope.value"
        :search="listedSearch"
        :columns="shown"
        @pick-all="sel.pickAll"
        @done="toggleSelecting"
        @finish="bulkFinished"
        @stale="reloadList"
        @edited="bulkEdited"
      />
    </div>

    <ThingFormModal
      v-model:show="adding"
      :parent="addParent"
      :initial="addStart.initial"
      :initial-place="addStart.place"
      :initial-classes="addStart.classIds"
      @saved="added"
      @added-another="imported"
      @imported="imported"
    />
    <ImportModal v-if="owner" v-model:show="importing" @imported="imported" />
  </PageShell>
</template>

<style scoped>
/* A phone: the second line is the sort at its left, the view at its right. */
@media (max-width: 767px) {
  .t-stack :deep(.t-sort) {
    margin-right: auto;
  }
}

/* The results' head: one line at any width. The switcher keeps its room up
   to half the line (a longer name ends in an ellipsis), Columns its own; the
   count gives way. */
.t-results__head {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 48px;
  padding: 6px 12px 6px 6px;
  border-bottom: 1px solid var(--color-border);
}
.t-places-only[aria-pressed='true'] {
  background: color-mix(in srgb, var(--color-brand) 16%, transparent);
  color: var(--color-text-strong);
}
.t-open-all__icon--close {
  transform: rotate(180deg);
}
.t-results__count {
  flex: 0 1 auto;
  min-width: 0;
  margin-left: auto;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-results__head :deep(.ik-column-picker) {
  flex: none;
}
/* Select in the head: a 28px square at the line's end; on a phone, and on
   a touch tablet as wide as a desktop, a 36px target around it, the head's
   padding holding the overhang. */
.t-results__head .t-select-toggle {
  flex: none;
  margin-right: -4px;
}
@media (max-width: 767px), (pointer: coarse) {
  .t-results__head .t-select-toggle {
    position: relative;
  }
  .t-results__head .t-select-toggle::before {
    position: absolute;
    top: 50%;
    left: 50%;
    width: 36px;
    height: 36px;
    translate: -50% -50%;
    content: '';
  }
}

/* Under 390 the count's words go short ("248 · default"), drawn from their
   `data-short`; the full words stay, hidden, for a screen reader. */
@media (max-width: 389.98px) {
  .t-count-words {
    position: relative;
  }
  .t-count-words::before {
    content: attr(data-short) / '';
  }
  .t-count-full {
    position: absolute;
    top: 0;
    left: 0;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
}

/* The count's "default search": quiet as the line, a link on a closer look. */
.t-default-search {
  color: inherit;
  text-decoration: underline dotted;
  text-underline-offset: 0.2em;
}
.t-default-search:hover {
  color: var(--color-text-strong);
  text-decoration-style: solid;
}

/* What the default search hides of an empty result: a line each, the link at its end. */
.t-hidden {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-hidden__show {
  padding: 0;
  border: 0;
  background: none;
  color: var(--color-text-strong);
  font: inherit;
  text-decoration: underline;
  text-underline-offset: 0.2em;
  cursor: pointer;
}
.t-hidden__show:hover {
  color: var(--color-brand);
}

.t-count-pending {
  display: inline-block;
  width: 5.5em;
  height: 0.9em;
  vertical-align: middle;
}
.t-count-pending {
  border-radius: 4px;
  background: var(--color-surface-2);
  animation: t-count-pending 1.2s ease-in-out infinite alternate;
}
@keyframes t-count-pending {
  to {
    opacity: 0.45;
  }
}
@media (prefers-reduced-motion: reduce) {
  .t-count-pending {
    animation: none;
  }
}
</style>
