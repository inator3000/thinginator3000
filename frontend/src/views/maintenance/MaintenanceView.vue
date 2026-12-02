<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardContent,
  CardRows,
  ComboBox,
  DateInput,
  EmptyState,
  FilterField,
  FilterToolbar,
  Icon,
  InlineNotice,
  Loading,
  PageAction,
  PageHeader,
  PageShell,
  Row,
  SegmentedPicker,
  Select,
  ToneChip,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type {
  PlaceSummary,
  Tag,
  WorkspaceMaintenance,
  WorkspaceMaintenanceQuery,
} from '../../api/contracts'
import MaintenanceModal from '../../components/MaintenanceModal.vue'
import MaintenanceRules from './MaintenanceRules.vue'
import ThingThumb from '../../components/ThingThumb.vue'
import { dayKey, dueState, entryMeta, scheduledText, spentText } from '../../lib/maintenance'
import { maintenanceViewBadges, refreshMaintenanceSummary } from '../../lib/maintenanceSummary'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

// The workspace's maintenance across its Things. Upcoming: what is open, the
// overdue first. History: what was done or skipped, with what it cost. The
// filters live in the address, so `/maintenance?due=overdue` opens on those.
// As on Things: one toolbar, the search first, the filters behind its funnel
// (which counts the ones set), the view after them.
const route = useRoute()
const router = useRouter()
const canEdit = useSettingsStore().canEdit()
// The Rules list, whose New rule the header opens.
const rulesList = ref<InstanceType<typeof MaintenanceRules> | null>(null)

type Filters = {
  view: 'upcoming' | 'history' | 'rules'
  due: NonNullable<WorkspaceMaintenanceQuery['due']>
  q: string
  place_id: string | null
  tag: string | null
  repeating: 'any' | 'yes' | 'no'
  from: string | null
  to: string | null
}

const DUE = ['overdue', '7', '30', '90', 'all'] as const
function fromRoute(): Filters {
  const one = (key: string) => {
    const value = route.query[key]
    return typeof value === 'string' && value ? value : null
  }
  const due = one('due')
  const repeating = one('repeating')
  return {
    view: one('view') === 'history' ? 'history' : one('view') === 'rules' ? 'rules' : 'upcoming',
    due: DUE.includes(due as (typeof DUE)[number]) ? (due as Filters['due']) : 'all',
    q: one('q') ?? '',
    place_id: one('place_id'),
    tag: one('tag'),
    repeating: repeating === 'yes' || repeating === 'no' ? repeating : 'any',
    from: one('from'),
    to: one('to'),
  }
}

const filters = ref<Filters>(fromRoute())
const items = ref<WorkspaceMaintenance[]>([])
// The header's line under the title, for the view whose first page said it:
// History's spend, Upcoming's counts. Another view's words are not shown while
// its own first page loads; a filter's reload keeps the last until it answers.
const subtitle = ref<{ view: Filters['view']; text: string }>({ view: 'upcoming', text: '' })
const cursor = ref<string | null>(null)
const loading = ref(true)
const more = ref(false)
const failure = ref('')
const places = ref<PlaceSummary[]>([])
const tags = ref<Tag[]>([])
const doneOpen = ref(false)
const marking = ref<WorkspaceMaintenance | null>(null)

// Upcoming and Rules badge what wants doing there, the nav's count split
// between them, named for what it is ("Upcoming, 2 overdue"); History none.
const views = computed(() => {
  const badges = maintenanceViewBadges()
  return [
    {
      label: 'Upcoming',
      value: 'upcoming',
      badge: badges.upcoming,
      badgeLabel: `${badges.upcoming} overdue`,
    },
    { label: 'Rules', value: 'rules', badge: badges.rules, badgeLabel: `${badges.rules} found` },
    { label: 'History', value: 'history' },
  ]
})
// Rules: the rule a notification links to (`?rule=`), and a search to make a
// new rule of (`?new_rule=`, Create maintenance rule on Things).
const focusRule = typeof route.query.rule === 'string' ? route.query.rule : null
const newRuleQuery = ref(typeof route.query.new_rule === 'string' ? route.query.new_rule : null)
function ruleQueryConsumed() {
  newRuleQuery.value = null
  if (route.query.new_rule !== undefined) {
    const { new_rule: _gone, ...rest } = route.query
    void router.replace({ query: rest })
  }
}
const dueOptions = [
  { label: 'Overdue', value: 'overdue' },
  { label: 'Next 7 days', value: '7' },
  { label: 'Next 30 days', value: '30' },
  { label: 'Next 90 days', value: '90' },
  { label: 'All', value: 'all' },
]
const repeatingOptions = [
  { label: 'Repeating or not', value: 'any' },
  { label: 'Repeating', value: 'yes' },
  { label: 'One-off', value: 'no' },
]
const placeOptions = computed(() => [
  { label: 'Any place', value: '' },
  ...places.value.map((place) => ({ label: place.name, value: place.id })),
])
const tagOptions = computed(() => [
  { label: 'Any tag', value: '' },
  ...tags.value.map((tag) => ({ label: tag.name, value: tag.name })),
])

function query(next: string | null): WorkspaceMaintenanceQuery {
  const f = filters.value
  return {
    view: f.view === 'history' ? 'history' : 'upcoming',
    due: f.view === 'upcoming' ? f.due : undefined,
    q: f.q.trim() || undefined,
    place_id: f.place_id || undefined,
    tag: f.tag || undefined,
    repeating: f.repeating === 'any' ? undefined : f.repeating === 'yes',
    from: f.view === 'history' ? f.from || undefined : undefined,
    to: f.view === 'history' ? f.to || undefined : undefined,
    today: dayKey(new Date()),
    cursor: next ?? undefined,
    limit: 50,
  }
}

let asked = 0
async function load(next: string | null = null) {
  if (filters.value.view === 'rules') return
  const ask = ++asked
  if (next) more.value = true
  else loading.value = true
  failure.value = ''
  const view = filters.value.view
  const narrowedAsked = narrowed.value
  try {
    const page = await api.workspaceMaintenance(query(next))
    if (ask !== asked) return
    items.value = next ? [...items.value, ...page.items] : page.items
    cursor.value = page.has_more ? page.next_cursor : null
    if (!next) {
      const text = page.spent
        ? spentText(page.spent)
        : page.scheduled
          ? scheduledText(page.scheduled, narrowedAsked)
          : ''
      subtitle.value = { view, text }
    }
  } catch (error) {
    if (ask === asked)
      failure.value = requestFailureMessage(error, 'Maintenance could not be loaded')
  } finally {
    if (ask === asked) {
      loading.value = false
      more.value = false
    }
  }
}

/** The address of these filters: only what differs from the defaults. */
function toQuery(f: Filters): Record<string, string> {
  const next: Record<string, string> = {}
  if (f.view !== 'upcoming') next.view = f.view
  if (f.view === 'upcoming' && f.due !== 'all') next.due = f.due
  if (f.q.trim()) next.q = f.q.trim()
  if (f.place_id) next.place_id = f.place_id
  if (f.tag) next.tag = f.tag
  if (f.repeating !== 'any') next.repeating = f.repeating
  if (f.view === 'history' && f.from) next.from = f.from
  if (f.view === 'history' && f.to) next.to = f.to
  return next
}
const sameAddress = (a: Filters, b: Filters) =>
  JSON.stringify(toQuery(a)) === JSON.stringify(toQuery(b))

// Each filter goes into the address, and the list reads again.
watch(
  filters,
  (f) => {
    void router.replace({ query: toQuery(f) })
    void load()
  },
  { deep: true },
)

// Search reads after a pause in typing, as on Things; the other filters at once.
const search = ref(filters.value.q)
let searchTimer: ReturnType<typeof setTimeout> | undefined
watch(search, (text) => {
  clearTimeout(searchTimer)
  searchTimer = setTimeout(() => {
    filters.value.q = text
  }, 250)
})
onBeforeUnmount(() => clearTimeout(searchTimer))

// Another address of this page (the menu's Maintenance, a link, Back): the
// filters follow it, as a reload of that address would show.
watch(
  () => route.query,
  () => {
    if (route.path !== '/maintenance') return
    if (typeof route.query.new_rule === 'string') newRuleQuery.value = route.query.new_rule
    const next = fromRoute()
    if (sameAddress(next, filters.value)) return
    clearTimeout(searchTimer)
    filters.value = next
    search.value = next.q
  },
)

onMounted(async () => {
  void load()
  const [loadedPlaces, loadedTags] = await Promise.allSettled([api.places(), api.tags()])
  if (loadedPlaces.status === 'fulfilled') places.value = loadedPlaces.value.items
  if (loadedTags.status === 'fulfilled') tags.value = loadedTags.value
})

function pick(key: 'due' | 'place_id' | 'tag' | 'repeating', value: string | string[] | null) {
  const text = typeof value === 'string' ? value : ''
  if (key === 'due') filters.value.due = (text || 'all') as Filters['due']
  else if (key === 'repeating') filters.value.repeating = (text || 'any') as Filters['repeating']
  else filters.value[key] = text || null
}

function markDone(entry: WorkspaceMaintenance) {
  marking.value = entry
  doneOpen.value = true
}

async function marked() {
  await load()
  void refreshMaintenanceSummary()
}

// Closed on arrival, whatever the address filters, as on Things: the funnel's
// count says what is applied, and the panel opens from it to clear it.
const filtersOpen = ref(false)
const activeFilters = computed(() => {
  const f = filters.value
  const set = f.view === 'upcoming' ? [f.due !== 'all'] : [!!f.from, !!f.to]
  return [...set, !!f.place_id, !!f.tag, f.repeating !== 'any'].filter(Boolean).length
})
// Reset clears the filters; the view and what is typed stay.
function resetFilters() {
  filters.value = {
    ...filters.value,
    due: 'all',
    place_id: null,
    tag: null,
    repeating: 'any',
    from: null,
    to: null,
  }
}

// A search or a filter that finds nothing says so, as on Things: "Nothing is
// due" there would be untrue while entries are due outside it.
const narrowed = computed(() => !!filters.value.q.trim() || activeFilters.value > 0)
const empty = computed(() => {
  if (narrowed.value) return 'Nothing matches'
  return filters.value.view === 'history' ? 'Nothing done yet' : 'Nothing is due'
})
</script>

<template>
  <PageShell>
    <PageHeader
      title="Maintenance"
      :description="subtitle.view === filters.view ? subtitle.text : ''"
      reserve-description
    >
      <!-- Rules: the page's primary action, as New list is on Lists. -->
      <template v-if="canEdit && filters.view === 'rules'" #actions>
        <PageAction label="New rule" @click="rulesList?.create()">
          <template #icon><Icon name="add" /></template>
        </PageAction>
      </template>
    </PageHeader>
    <div class="t-stack">
      <Card>
        <CardContent padding="compact">
          <!-- Rules have the search alone: no filter applies to them. -->
          <FilterToolbar
            v-if="filters.view === 'rules'"
            v-model:search="search"
            search-placeholder="Search a rule or its search"
          >
            <template #trailing>
              <SegmentedPicker
                v-model="filters.view"
                :options="views"
                size="small"
                fit="content"
                aria-label="Maintenance view"
              />
            </template>
          </FilterToolbar>
          <FilterToolbar
            v-else
            v-model:search="search"
            v-model:show-filters="filtersOpen"
            :active-count="activeFilters"
            search-placeholder="Search a thing or an entry"
            @reset="resetFilters"
          >
            <FilterField v-if="filters.view === 'upcoming'" label="Due">
              <Select
                :model-value="filters.due"
                :options="dueOptions"
                aria-label="Due"
                @update:model-value="pick('due', $event)"
              />
            </FilterField>
            <template v-else>
              <FilterField label="From">
                <DateInput v-model="filters.from" clearable aria-label="From" />
              </FilterField>
              <FilterField label="To">
                <DateInput v-model="filters.to" clearable aria-label="To" />
              </FilterField>
            </template>
            <FilterField label="Place">
              <ComboBox
                :model-value="filters.place_id ?? ''"
                :options="placeOptions"
                filterable
                aria-label="Place"
                @update:model-value="(value: string | string[] | null) => pick('place_id', value)"
              />
            </FilterField>
            <FilterField label="Tag">
              <ComboBox
                :model-value="filters.tag ?? ''"
                :options="tagOptions"
                filterable
                aria-label="Tag"
                @update:model-value="(value: string | string[] | null) => pick('tag', value)"
              />
            </FilterField>
            <FilterField label="Repeating">
              <Select
                :model-value="filters.repeating"
                :options="repeatingOptions"
                aria-label="Repeating"
                @update:model-value="pick('repeating', $event)"
              />
            </FilterField>
            <!-- Upcoming or History where Things has Rows, Cards or Table. -->
            <template #trailing>
              <SegmentedPicker
                v-model="filters.view"
                :options="views"
                size="small"
                fit="content"
                aria-label="Maintenance view"
              />
            </template>
          </FilterToolbar>
        </CardContent>
      </Card>
      <MaintenanceRules
        v-if="filters.view === 'rules'"
        ref="rulesList"
        :can-edit="canEdit"
        :focus="focusRule"
        :query="newRuleQuery"
        :search="filters.q"
        @consumed="ruleQueryConsumed"
      />
      <Card v-else>
        <CardContent v-if="loading && !items.length"><Loading compact /></CardContent>
        <CardContent v-else-if="failure">
          <InlineNotice tone="error">
            {{ failure }}
            <template #actions>
              <Button size="small" @click="load()">Try again</Button>
            </template>
          </InlineNotice>
        </CardContent>
        <EmptyState
          v-else-if="!items.length"
          :title="empty"
          :description="narrowed ? 'Try another word, or clear a filter.' : undefined"
        />
        <CardRows v-else>
          <Row v-for="entry in items" :key="entry.id" :to="`/things/${entry.thing.id}`">
            <template #leading>
              <ThingThumb
                :name="entry.thing.name"
                :place="entry.thing.is_place"
                :cover="entry.thing.cover"
              />
            </template>
            <span class="t-strong t-clamp-2">{{ entry.title }}</span>
            <span class="t-meta t-maint-row__meta">
              <ToneChip v-if="dueState(entry)" :tone="dueState(entry)?.tone" compact>{{
                dueState(entry)?.text
              }}</ToneChip>
              <ToneChip v-if="entry.series_id" tone="info" compact>↻</ToneChip>
              <span>{{ entry.thing.name }} · {{ entryMeta(entry) }}</span>
            </span>
            <span v-if="entry.notes" class="t-line t-note-line">{{ entry.notes }}</span>
            <template v-if="canEdit && entry.state === 'planned'" #actions>
              <Button size="small" @click.stop="markDone(entry)">Done</Button>
            </template>
          </Row>
        </CardRows>
        <CardContent v-if="cursor">
          <Button :loading="more" @click="load(cursor)">Show more</Button>
        </CardContent>
      </Card>
    </div>
    <MaintenanceModal
      v-model:show="doneOpen"
      :thing-id="marking?.thing.id ?? ''"
      :entry="marking"
      :series="marking?.series ?? null"
      mode="done"
      @saved="marked"
    />
  </PageShell>
</template>

<style scoped>
.t-maint-row__meta {
  flex-wrap: wrap;
}
</style>
