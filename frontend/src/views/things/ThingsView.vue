<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AddOutline } from '@vicons/ionicons5'
import {
  ActionMenu,
  type ActionMenuOption,
  AutoLoadMore,
  Button,
  Card,
  CardContent,
  CardRows,
  ComboBox,
  EmptyState,
  FilterField,
  FilterToolbar,
  firstQueryValue,
  Icon,
  InlineNotice,
  Loading,
  PageAction,
  PageHeader,
  PageShell,
  Select,
  type SelectOption,
  useCursorPager,
} from '@inator/ui-kit/v2'
import { isApiError, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { Thing, ThingClass, ThingListItem, ThingStatus } from '../../api/contracts'
import ExportModal from '../../components/ExportModal.vue'
import ListsBar from '../../components/ListsBar.vue'
import ThingsTable from '../../components/ThingsTable.vue'
import ImportModal from '../../components/ImportModal.vue'
import SortControls from '../../components/SortControls.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import ThingQueryInput from '../../components/ThingQueryInput.vue'
import ThingRow from '../../components/ThingRow.vue'
import ThingTile from '../../components/ThingTile.vue'
import ViewToggle from '../../components/ViewToggle.vue'
import { hiddenColumns } from '../../lib/builtin'
import {
  type QueryProblem,
  type QueryVocabulary,
  queryClass,
  queryProblem,
  refName,
  withQueryClass,
} from '../../lib/thingQuery'
import type { ThingsState } from '../../lib/lists'
import {
  classFieldColumns,
  fieldColumns,
  pickerOptions,
  tableColumns,
  useThingColumns,
} from '../../lib/thingTable'
import { placePathOptions } from '../../lib/things'
import { sortFigure, type ThingSortDirection, useThingSort, useThingView } from '../../lib/view'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const view = useThingView()
const sort = useThingSort()
const figure = (thing: ThingListItem) => sortFigure(sort.key.value, thing)
const { columns, query: columnsQuery } = useThingColumns()
// The workspace's classes (the search's names, the table's field columns) and
// the built-in fields its pages leave out (not offered as columns).
const classList = ref<ThingClass[]>([])
const hiddenBuiltins = ref<string[]>([])
const fieldInfo = computed(() => classFieldColumns(classList.value))
const columnOptions = computed(() => pickerOptions(fieldInfo.value, hiddenBuiltins.value))
const tableSort = computed(() => ({ key: sort.key.value, direction: sort.direction.value }))
const sortLabel = computed(() =>
  sort.column.value ? (tableColumns([sort.column.value], fieldInfo.value)[0]?.label ?? '') : '',
)
// The class fields the list asks values of: the table's, only while it shows.
const askedFields = computed(() => (view.value === 'table' ? fieldColumns(columns.value) : []))

const STATUSES: readonly string[] = ['owned', 'wanted', 'gone']
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

// Filters come from the address too; a stale or hand-edited value is dropped, not sent.
const query = ref(firstQueryValue(route.query.q) ?? '')
const initialStatus = firstQueryValue(route.query.status) ?? ''
const status = ref<'' | ThingStatus>(
  STATUSES.includes(initialStatus) ? (initialStatus as ThingStatus) : '',
)
const initialPlace = firstQueryValue(route.query.place) ?? ''
const place = ref(UUID.test(initialPlace) ? initialPlace : '')
const tag = ref((firstQueryValue(route.query.tag) ?? '').slice(0, 64))
const adding = ref(false)
const importing = ref(false)
const settings = useSettingsStore()
// Only owners import; owners and editors export. A viewer has no ⋮ menu here.
const owner = ref(settings.isOwner())
const canExport = ref(settings.canEdit())
const exporting = ref(false)
const pageMenu = computed<ActionMenuOption[]>(() => [
  ...(owner.value ? [{ label: 'Import…', key: 'import' }] : []),
  ...(canExport.value ? [{ label: 'Export…', key: 'export' }] : []),
])

function pageAction(key: string | number) {
  if (key === 'import') importing.value = true
  else if (key === 'export') exporting.value = true
}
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
const placeOptions = ref<{ value: string; label: string }[]>([{ value: '', label: 'Everywhere' }])
const tagOptions = ref<{ value: string; label: string }[]>([{ value: '', label: 'Any tag' }])
const vocabulary = ref<QueryVocabulary>({ classes: [], tags: [], places: [] })
const classOptions = computed(() => [
  { value: '', label: 'Any class' },
  ...vocabulary.value.classes.map((item) => ({ value: refName(item.name), label: item.name })),
])
// The query is the one truth for the class: the selector shows its top-level
// class:x and writes class:x into it.
const queryClassRef = computed(() => {
  const ref = queryClass(query.value)
  return ref ? refName(ref) : ''
})
function pickClass(value: string) {
  query.value = withQueryClass(query.value, value || null)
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
/** A ComboBox hands over one value, several, or nothing; a filter keeps one, '' for all. */
function pickedValue(value: string | string[] | null): string {
  return typeof value === 'string' ? value : ''
}

// The class counts once it names one of the workspace's classes.
const knownClass = computed(() =>
  classOptions.value.some((option) => option.value && option.value === queryClassRef.value),
)
const activeFilters = computed(
  () => [status.value, place.value, tag.value, knownClass.value].filter(Boolean).length,
)

function resetFilters() {
  status.value = ''
  place.value = ''
  tag.value = ''
  if (queryClassRef.value) pickClass('')
}

const filtered = computed(() => !!(query.value.trim() || status.value || place.value || tag.value))

const pager = useCursorPager<ThingListItem>({
  fetchPage: async (cursor, { signal }) => {
    const q = query.value.trim()
    try {
      const page = await api.listThings(
        {
          q: q || undefined,
          status: status.value ? [status.value] : undefined,
          within: place.value || undefined,
          tag: tag.value || undefined,
          ...sort.api.value,
          fields: askedFields.value.length ? askedFields.value : undefined,
          limit: 50,
          cursor: cursor ?? undefined,
        },
        { signal },
      )
      sentProblem.value = null
      return page
    } catch (error) {
      const found = problemOf(error, q)
      if (found) sentProblem.value = { ...found, query: q }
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

async function loadChoices() {
  try {
    const [tree, tags, builtins] = await Promise.all([
      api.placeTree(),
      api.tags(),
      // Without them every sort stays offered.
      api.builtinClasses().catch(() => null),
    ])
    if (builtins) {
      hiddenBuiltins.value = hiddenColumns(builtins.items)
      sort.leaveOut(hiddenBuiltins.value)
    }
    placeOptions.value = [{ value: '', label: 'Everywhere' }, ...placePathOptions(tree.items)]
    tagOptions.value = [
      { value: '', label: 'Any tag' },
      ...tags.map((item) => ({ value: item.name, label: item.name })),
    ]
    vocabulary.value = {
      ...vocabulary.value,
      tags: tags.map((item) => item.name),
      places: [...new Set(tree.items.map((item) => item.name))],
    }
  } catch {
    // The filters keep their defaults; the list itself reports its own failure.
  }
}

let searchTimer: ReturnType<typeof setTimeout> | undefined
watch(query, () => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(reload, 250)
})
// Typed and tapped a row at once: the search must not land on the next page.
onBeforeUnmount(() => clearTimeout(searchTimer))
// Back or forward to another query of this page.
watch(
  () => firstQueryValue(route.query.q) ?? '',
  (next) => {
    if (route.path === '/things' && next !== query.value.trim()) query.value = next
  },
)
watch([status, place, tag, sort.field, sort.direction, sort.column], reload)
watch(() => askedFields.value.join(','), reload)

// What an import brought shows at once, with its places and tags in the filters.
function imported() {
  void pager.reset()
  void loadChoices()
}

function reload() {
  void router.replace({
    path: '/things',
    query: {
      ...route.query,
      q: query.value.trim() || undefined,
      status: status.value || undefined,
      place: place.value || undefined,
      tag: tag.value || undefined,
      ...sort.query.value,
      // Said here too: a list changes these at once, and each replace
      // starts from the address as it was before any of them.
      view: view.value === 'rows' ? undefined : view.value,
      cols: columnsQuery.value,
      // A list opened from the Lists page is applied once; the address then says its state.
      list: undefined,
    },
  })
  void pager.reset()
}

// What a dynamic list keeps of the page, and what picking one does to it.
const canEdit = settings.canEdit()
const pageState = computed<ThingsState>(() => ({
  q: query.value,
  status: status.value,
  place: place.value,
  tag: tag.value,
  view: view.value,
  columns: columns.value,
  sort: sort.key.value,
  direction: sort.direction.value,
}))
const plainPage = computed(
  () =>
    !query.value.trim() &&
    !status.value &&
    !place.value &&
    !tag.value &&
    sort.key.value === 'name' &&
    sort.direction.value === 'asc',
)
function applyState(next: ThingsState) {
  query.value = next.q
  status.value = next.status
  place.value = UUID.test(next.place) ? next.place : ''
  tag.value = next.tag
  view.value = next.view
  columns.value = next.columns
  sortTo(next.sort, next.direction)
}
function sortTo(key: string, direction: ThingSortDirection) {
  sort.sortBy(key, direction)
}
function resetPage() {
  applyState({
    ...pageState.value,
    q: '',
    status: '',
    place: '',
    tag: '',
    sort: 'name',
    direction: 'asc',
  })
}

function added(thing: Thing) {
  void router.push(`/things/${thing.id}`)
}

function counted(count: number, matching: boolean): string {
  const words = `${count} ${count === 1 ? 'thing' : 'things'}`
  return matching ? `${words} match` : words
}
// The last count the server gave, held while it gives none for a query it
// cannot read; arriving with such a query, the count without the query (the
// other filters kept). A change of those filters lets go of both: they
// counted another set.
const lastCount = ref<{ total: number; filtered: boolean } | null>(null)
const queryFreeCount = ref<{ total: number; filtered: boolean } | null>(null)
let queryFreeAsked = 0
watch(total, (now) => {
  if (typeof now === 'number') lastCount.value = { total: now, filtered: filtered.value }
})
watch([status, place, tag], () => {
  lastCount.value = null
  queryFreeCount.value = null
  queryFreeAsked += 1
})
watch(problem, async (now) => {
  if (!now || lastCount.value || queryFreeCount.value) return
  const asked = ++queryFreeAsked
  const narrowed = !!(status.value || place.value || tag.value)
  try {
    const page = await api.listThings({
      status: status.value ? [status.value] : undefined,
      within: place.value || undefined,
      tag: tag.value || undefined,
      limit: 1,
    })
    if (asked === queryFreeAsked && typeof page.total === 'number')
      queryFreeCount.value = { total: page.total, filtered: narrowed }
  } catch {
    // The line stays, empty.
  }
})
const subtitle = computed(() => {
  if (typeof total.value === 'number') return counted(total.value, filtered.value)
  if (!problem.value) return ''
  const held = lastCount.value ?? queryFreeCount.value
  return held ? counted(held.total, held.filtered) : ''
})
// Until the count comes (on arrival, and while a new search or filter loads)
// its line holds a placeholder of its height, so the filters under the
// header stay where they are.
// A query the server could not read brings no count, so nothing waits for
// one; the line keeps the last count, or holds its height empty, as it does
// when the list fails to load.
const countPending = computed(
  () =>
    total.value === null && !loadError.value && !problem.value && (loading.value || !loaded.value),
)

// The classes the search suggests, on their own: the other filters do not wait for them.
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
  }
}

onMounted(() => {
  void pager.reset()
  void loadChoices()
  void loadClasses()
})
</script>

<template>
  <PageShell>
    <PageHeader title="Things" :description="subtitle">
      <template #description>
        <span v-if="countPending" class="t-count-pending" aria-hidden="true" />
        <template v-else-if="subtitle">{{ subtitle }}</template>
        <span v-else class="t-count-reserve" aria-hidden="true" />
      </template>
      <template #actions>
        <ActionMenu
          v-if="pageMenu.length"
          :options="pageMenu"
          aria-label="More actions"
          @select="pageAction"
        />
        <PageAction label="Add thing" @click="adding = true">
          <template #icon
            ><Icon><AddOutline /></Icon></template
          >
        </PageAction>
      </template>
    </PageHeader>

    <div class="t-stack">
      <ListsBar
        :state="pageState"
        :can-edit="canEdit"
        :plain="plainPage"
        @apply="applyState"
        @reset="resetPage"
      />
      <Card>
        <CardContent padding="compact">
          <FilterToolbar
            v-model:show-filters="filtersOpen"
            :active-count="activeFilters"
            @reset="resetFilters"
          >
            <template #search>
              <ThingQueryInput v-model="query" :vocabulary="vocabulary" :problem="problem" />
            </template>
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
                @update:model-value="status = $event ?? ''"
              />
            </FilterField>
            <FilterField label="Place">
              <ComboBox
                :model-value="place"
                :options="placeOptions"
                aria-label="Place"
                @update:model-value="place = pickedValue($event)"
              />
            </FilterField>
            <FilterField label="Tag">
              <ComboBox
                :model-value="tag"
                :options="tagOptions"
                aria-label="Tag"
                @update:model-value="tag = pickedValue($event)"
              />
            </FilterField>
            <!-- The kit's trailing group wraps on its own: the toggle goes under
               the sort where a phone's line has no room for both. -->
            <template #trailing>
              <SortControls :sort="sort" :column-label="sortLabel" />
              <ViewToggle v-model="view" table />
            </template>
          </FilterToolbar>
        </CardContent>
      </Card>

      <InlineNotice v-if="loadError" tone="error">{{ loadError }}</InlineNotice>

      <Loading v-if="loading && !items.length" label="Loading things…" />
      <Card v-else-if="!items.length && !loadError">
        <EmptyState
          v-if="filtered"
          title="Nothing matches"
          description="Try another word, or clear a filter."
          compact
        />
        <EmptyState
          v-else
          title="No things yet"
          description="Add the first one: a room, a box, or anything you own."
        >
          <template #actions>
            <Button variant="primary" @click="adding = true">Add thing</Button>
          </template>
        </EmptyState>
      </Card>
      <Card v-else-if="view === 'table'">
        <ThingsTable
          v-model:columns="columns"
          :items="items"
          :options="columnOptions"
          :fields="fieldInfo"
          :sort="tableSort"
          @sort="sortTo($event.key, $event.direction)"
        />
      </Card>
      <Card v-else-if="view === 'rows'">
        <CardRows>
          <ThingRow
            v-for="thing in items"
            :key="thing.id"
            :thing="thing"
            meta="path"
            :figure="figure(thing)"
          />
        </CardRows>
      </Card>
      <Card v-else>
        <CardContent>
          <div class="t-tiles">
            <ThingTile
              v-for="thing in items"
              :key="thing.id"
              :thing="thing"
              meta="path"
              :figure="figure(thing)"
            />
          </div>
        </CardContent>
      </Card>
      <AutoLoadMore :pager="pager" />
    </div>

    <ThingFormModal v-model:show="adding" @saved="added" />
    <ImportModal v-if="owner" v-model:show="importing" @imported="imported" />
    <ExportModal v-if="canExport" v-model:show="exporting" />
  </PageShell>
</template>

<style scoped>
.t-count-pending,
.t-count-reserve {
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
