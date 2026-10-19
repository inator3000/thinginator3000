<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import { AddOutline } from '@vicons/ionicons5'
import {
  ActionButton,
  AutoLoadMore,
  EmptyState,
  firstQueryValue,
  InlineNotice,
  LoadingState,
  PageCard,
  PageHeader,
  PageShell,
  ResponsivePageAction,
  SearchInput,
  SelectChip,
  useCursorPager,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { Thing, ThingStatus, ThingSummary } from '../../api/contracts'
import ThingFormDrawer from '../../components/ThingFormDrawer.vue'
import ThingRow from '../../components/ThingRow.vue'
import ThingTile from '../../components/ThingTile.vue'
import ViewToggle from '../../components/ViewToggle.vue'
import { useThingView } from '../../lib/view'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const view = useThingView()

const query = ref(firstQueryValue(route.query.q) ?? '')
const status = ref<'' | ThingStatus>((firstQueryValue(route.query.status) as ThingStatus) ?? '')
const place = ref(firstQueryValue(route.query.place) ?? '')
const tag = ref(firstQueryValue(route.query.tag) ?? '')
const adding = ref(false)

const statusOptions = [
  { value: '', label: 'Any status' },
  { value: 'owned', label: 'Owned' },
  { value: 'wanted', label: 'Wanted' },
  { value: 'gone', label: 'Gone' },
] as const
const placeOptions = ref<{ value: string; label: string }[]>([{ value: '', label: 'Everywhere' }])
const tagOptions = ref<{ value: string; label: string }[]>([{ value: '', label: 'Any tag' }])

const filtered = computed(() => !!(query.value.trim() || status.value || place.value || tag.value))

const pager = useCursorPager<ThingSummary>({
  fetchPage: (cursor, { signal }) =>
    api.listThings(
      {
        q: query.value.trim() || undefined,
        status: status.value || undefined,
        within: place.value || undefined,
        tag: tag.value || undefined,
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
    const [tree, tags] = await Promise.all([api.placeTree(), api.tags()])
    const byId = new Map(tree.items.map((node) => [node.id, node]))
    const label = (id: string) => {
      const parts: string[] = []
      for (
        let node = byId.get(id);
        node;
        node = node.parent_id ? byId.get(node.parent_id) : undefined
      ) {
        parts.unshift(node.name)
      }
      return parts.join(' › ')
    }
    placeOptions.value = [
      { value: '', label: 'Everywhere' },
      ...tree.items.map((node) => ({ value: node.id, label: label(node.id) })),
    ]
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
watch([status, place, tag], reload)

function reload() {
  void router.replace({
    query: {
      ...route.query,
      q: query.value.trim() || undefined,
      status: status.value || undefined,
      place: place.value || undefined,
      tag: tag.value || undefined,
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
      <template #actions>
        <ResponsivePageAction label="Add thing" :floating-hidden="adding" @click="adding = true">
          <template #icon
            ><n-icon><AddOutline /></n-icon></template
          >
        </ResponsivePageAction>
      </template>
    </PageHeader>

    <div class="t-stack">
      <PageCard compact class="t-toolbar">
        <SearchInput
          v-model="query"
          placeholder="Search name, model, serial…"
          aria-label="Search things"
          class="t-toolbar__search"
        />
        <div class="t-toolbar__chips">
          <SelectChip v-model="status" :options="statusOptions" aria-label="Status" />
          <SelectChip v-model="place" :options="placeOptions" aria-label="Place" />
          <SelectChip v-model="tag" :options="tagOptions" aria-label="Tag" />
          <ViewToggle v-model="view" class="t-toolbar__view" />
        </div>
      </PageCard>

      <InlineNotice v-if="loadError" tone="error">{{ loadError }}</InlineNotice>

      <LoadingState v-if="loading && !items.length" label="Loading things…" />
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
            <ActionButton @click="adding = true">Add thing</ActionButton>
          </template>
        </EmptyState>
      </PageCard>
      <PageCard v-else-if="view === 'rows'" flush>
        <ThingRow
          v-for="(thing, index) in items"
          :key="thing.id"
          :thing="thing"
          meta="path"
          :last="index === items.length - 1"
        />
      </PageCard>
      <PageCard v-else>
        <div class="t-tiles">
          <ThingTile v-for="thing in items" :key="thing.id" :thing="thing" meta="path" />
        </div>
      </PageCard>
      <AutoLoadMore :pager="pager" />
    </div>

    <ThingFormDrawer v-model:show="adding" @saved="added" />
  </PageShell>
</template>

<style scoped>
.t-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.t-toolbar__search {
  flex: 1 1 240px;
  min-width: 0;
}
.t-toolbar__chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
@media (max-width: 767px) {
  .t-toolbar__search {
    flex-basis: 100%;
  }
  .t-toolbar__chips {
    flex: 1 1 100%;
  }
  .t-toolbar__view {
    margin-left: auto;
  }
}
</style>
