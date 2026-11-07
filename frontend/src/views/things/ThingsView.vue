<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AddOutline, EllipsisVerticalOutline } from '@vicons/ionicons5'
import {
  ActionMenu,
  type ActionMenuOption,
  AutoLoadMore,
  EmptyState,
  firstQueryValue,
  InlineNotice,
  PageCard,
  PageHeader,
  PageShell,
  ResponsivePageAction,
  FilterField,
  FilterToolbar,
  useCursorPager,
} from '@inator/ui-kit'
import {
  Button,
  Card,
  CardContent,
  CardRows,
  ComboBox,
  Icon,
  Loading,
  Select,
  type SelectOption,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { Thing, ThingStatus, ThingSummary } from '../../api/contracts'
import ExportModal from '../../components/ExportModal.vue'
import ImportModal from '../../components/ImportModal.vue'
import SortControls from '../../components/SortControls.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import ThingRow from '../../components/ThingRow.vue'
import ThingTile from '../../components/ThingTile.vue'
import ViewToggle from '../../components/ViewToggle.vue'
import { hiddenColumns } from '../../lib/builtin'
import { placePathOptions } from '../../lib/things'
import { sortFigure, useThingSort, useThingView } from '../../lib/view'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const view = useThingView()
const sort = useThingSort()
const figure = (thing: ThingSummary) => sortFigure(sort.field.value, thing)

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
const filtersOpen = ref(false)

const statusOptions: SelectOption<'' | ThingStatus>[] = [
  { value: '', label: 'Any status' },
  { value: 'owned', label: 'Owned' },
  { value: 'wanted', label: 'Wanted' },
  { value: 'gone', label: 'Gone' },
]
const placeOptions = ref<{ value: string; label: string }[]>([{ value: '', label: 'Everywhere' }])
const tagOptions = ref<{ value: string; label: string }[]>([{ value: '', label: 'Any tag' }])
/** A ComboBox hands over one value, several, or nothing; a filter keeps one, '' for all. */
function pickedValue(value: string | string[] | null): string {
  return typeof value === 'string' ? value : ''
}

const activeFilters = computed(() => [status.value, place.value, tag.value].filter(Boolean).length)

function resetFilters() {
  status.value = ''
  place.value = ''
  tag.value = ''
}

const filtered = computed(() => !!(query.value.trim() || status.value || place.value || tag.value))

const pager = useCursorPager<ThingSummary>({
  fetchPage: (cursor, { signal }) =>
    api.listThings(
      {
        q: query.value.trim() || undefined,
        status: status.value ? [status.value] : undefined,
        within: place.value || undefined,
        tag: tag.value || undefined,
        sort: sort.field.value,
        direction: sort.direction.value,
        limit: 50,
        cursor: cursor ?? undefined,
      },
      { signal },
    ),
  errorMessage: (error, phase) =>
    requestFailureMessage(
      error,
      phase === 'reset' ? 'Things could not be loaded' : 'More things could not be loaded',
    ),
})
const { items, loading, loadError, total } = pager

async function loadChoices() {
  try {
    const [tree, tags, builtins] = await Promise.all([
      api.placeTree(),
      api.tags(),
      // Without them every sort stays offered.
      api.builtinClasses().catch(() => null),
    ])
    if (builtins) sort.leaveOut(hiddenColumns(builtins.items))
    placeOptions.value = [{ value: '', label: 'Everywhere' }, ...placePathOptions(tree.items)]
    tagOptions.value = [
      { value: '', label: 'Any tag' },
      ...tags.map((item) => ({ value: item.name, label: item.name })),
    ]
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
watch([status, place, tag, sort.field, sort.direction], reload)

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
    },
  })
  void pager.reset()
}

function added(thing: Thing) {
  void router.push(`/things/${thing.id}`)
}

const subtitle = computed(() => {
  if (total.value === null || total.value === undefined) return ''
  const count = `${total.value} ${total.value === 1 ? 'thing' : 'things'}`
  return filtered.value ? `${count} match` : count
})

onMounted(() => {
  void pager.reset()
  void loadChoices()
})
</script>

<template>
  <PageShell :padding-bottom="96">
    <PageHeader title="Things" :subtitle="subtitle">
      <template #mobile-actions>
        <ViewToggle v-model="view" />
        <ActionMenu
          v-if="pageMenu.length"
          :options="pageMenu"
          aria-label="More actions"
          @select="pageAction"
        >
          <template #trigger="{ ariaLabel }">
            <Button icon-only :aria-label="ariaLabel">
              <template #icon
                ><Icon><EllipsisVerticalOutline /></Icon></template
              >
            </Button>
          </template>
        </ActionMenu>
      </template>
      <template #actions>
        <ActionMenu
          v-if="pageMenu.length"
          :options="pageMenu"
          aria-label="More actions"
          @select="pageAction"
        >
          <template #trigger="{ ariaLabel }">
            <Button icon-only :aria-label="ariaLabel">
              <template #icon
                ><Icon><EllipsisVerticalOutline /></Icon></template
              >
            </Button>
          </template>
        </ActionMenu>
        <ResponsivePageAction label="Add thing" :floating-hidden="adding" @click="adding = true">
          <template #icon
            ><Icon><AddOutline /></Icon></template
          >
        </ResponsivePageAction>
      </template>
    </PageHeader>

    <div class="t-stack">
      <PageCard compact>
        <FilterToolbar
          v-model:search="query"
          v-model:show-filters="filtersOpen"
          search-placeholder="Search things…"
          search-aria-label="Search things"
          :search-input-props="{ enterkeyhint: 'search', autocomplete: 'off' }"
          :active-count="activeFilters"
          @reset="resetFilters"
        >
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
          <template #trailing>
            <SortControls :sort="sort" class="t-sort--inline" />
            <ViewToggle v-model="view" />
          </template>
        </FilterToolbar>
        <!-- Too narrow for one row (a phone, whose toolbar has no trailing part at all). -->
        <SortControls :sort="sort" class="t-sort--below" />
      </PageCard>

      <InlineNotice v-if="loadError" tone="error">{{ loadError }}</InlineNotice>

      <Loading v-if="loading && !items.length" label="Loading things…" />
      <PageCard v-else-if="!items.length && !loadError">
        <EmptyState
          v-if="filtered"
          title="Nothing matches"
          description="Try another word, or clear a filter."
          size="compact"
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
      </PageCard>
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
