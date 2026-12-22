<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import {
  IK_MOBILE_BREAKPOINT,
  Icon,
  InlineNotice,
  ListSection,
  LoadFailure,
  Loading,
  Row,
  SearchInput,
  ToneChip,
  useMediaQuery,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { PlaceNode, ThingRef, ThingSummary } from '../api/contracts'
import {
  canHold,
  placeRows,
  rankedFound,
  recentParents,
  recentRows,
  rememberParent,
} from '../lib/placePicker'
import { queryPhrase } from '../lib/thingQuery'
import ThingThumb from './ThingThumb.vue'
import ThingPath from './ThingPath.vue'

// Where a Thing goes: the top level, the Things picked lately, the tree of
// the Things that hold Things, or any Thing found by a search (the ones
// picked lately first, then those holding Things), with its whole path. The
// Move modal and the Add form's "Where it lives" share it. `moving` is the
// Thing being placed: neither it nor anything inside it is offered.
const props = defineProps<{
  /** Loads afresh each time it turns true. */
  open: boolean
  /** Where it is now ("here now"); null: the top level. */
  current: string | null
  moving?: string | null
  /** A choice is being saved: every row waits. */
  busy?: boolean
  failure?: string
  /** Of a Thing of several, how many go when fewer than all of them: where
   * it is now is then a choice too ("Split N here"), a split right there. */
  splitHere?: number
}>()
const emit = defineEmits<{ pick: [id: string | null, path: ThingRef[]] }>()

const query = ref('')
const tree = shallowRef<PlaceNode[]>([])
const found = shallowRef<ThingSummary[]>([])
// The Things holding Things inside `moving` (its first 200), left out of the
// tree. Past 200 the server refuses the move.
const inside = shallowRef<ReadonlySet<string>>(new Set())
// The Things picked lately, the latest first (this device, this workspace).
const recent = shallowRef<string[]>([])
const loading = ref(false)
const loadFailure = ref('')
let searchTimer: ReturnType<typeof setTimeout> | undefined
let generation = 0
// What the rows shown (or on their way) answer: the same search typed again,
// or the empty one the picker opens on, asks nothing more.
let asked: string | null = null

const searching = computed(() => query.value.trim() !== '')
const rows = computed(() => {
  const blocked = new Set(inside.value)
  if (props.moving) blocked.add(props.moving)
  return placeRows(tree.value, blocked)
})
const recentShown = computed(() => recentRows(rows.value, recent.value))
const results = computed(() =>
  rankedFound(
    found.value.filter((item) => canHold(item, props.moving ?? null)),
    recent.value,
  ),
)
// A press puts the Thing there, so each name is shown whole (`t-whole`).
// The tree's indent, a level a step; past the fourth on a phone the steps are
// small ones, so that a deep place keeps room for its name.
const narrow = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)
const FULL_STEPS = 4
const indentOf = (depth: number) =>
  narrow.value && depth > FULL_STEPS ? FULL_STEPS + (depth - FULL_STEPS) * 0.25 : depth
const count = computed(() => (searching.value ? results.value.length : rows.value.length))

async function load() {
  const mine = ++generation
  loading.value = true
  loadFailure.value = ''
  const q = query.value.trim()
  asked = q
  try {
    if (q) {
      // A name, not a query: `19" rack` or `R2:D2` is looked for as typed.
      const page = await api.listThings({ q: queryPhrase(q), limit: 50 })
      if (mine === generation) found.value = page.items
    } else {
      const places = await api.placeTree()
      if (mine === generation) tree.value = places.items
    }
  } catch (error) {
    if (mine === generation) {
      loadFailure.value = requestFailureMessage(error, 'Where it can go could not be loaded')
      // Typing it again tries again.
      asked = null
    }
  } finally {
    if (mine === generation) loading.value = false
  }
}

watch(
  () => props.open,
  async (open) => {
    if (!open) return
    clearTimeout(searchTimer)
    query.value = ''
    found.value = []
    inside.value = new Set()
    recent.value = recentParents()
    void load()
    const moving = props.moving
    if (!moving) return
    try {
      const page = await api.listThings({ within: moving, q: 'has:children', limit: 200 })
      if (props.moving === moving) inside.value = new Set(page.items.map((item) => item.id))
    } catch {
      // The server refuses a loop anyway.
    }
  },
  { immediate: true },
)

watch(query, () => {
  clearTimeout(searchTimer)
  if (query.value.trim() === asked) return
  searchTimer = setTimeout(load, 250)
})
onBeforeUnmount(() => clearTimeout(searchTimer))

// Where it is now (unless a split lands there) and every row while a choice
// saves are disabled buttons.
const splitting = computed(() => (props.splitHere ?? 0) > 0)
const closed = (id: string | null) => (id === props.current && !splitting.value) || props.busy
function pick(id: string | null, path: ThingRef[]) {
  if (id) rememberParent(id)
  emit('pick', id, path)
}
</script>

<template>
  <div class="t-place-picker">
    <SearchInput
      v-model="query"
      placeholder="Search any thing…"
      aria-label="Search where it goes"
    />
    <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="load" />
    <!-- One group to pick from; where it is now says so with the chip and takes no
         pick, unless fewer than all of them go: then it splits them off there. -->
    <ListSection>
      <Row :disabled="closed(null)" @activate="pick(null, [])">
        <template #leading>
          <span class="t-place-picker__top"><Icon name="up" :size="16" /></span></template
        >
        <span class="t-line t-strong">Top level</span>
        <span class="t-meta"><span class="t-line">Not inside anything</span></span>
        <template v-if="current === null" #trailing>
          <ToneChip v-if="splitting" compact tone="brand">Split {{ splitHere }} here</ToneChip>
          <ToneChip v-else compact>here now</ToneChip>
        </template>
      </Row>
      <template v-if="searching">
        <Row
          v-for="item in results"
          :key="item.id"
          :disabled="closed(item.id)"
          @activate="pick(item.id, [...item.path, { id: item.id, name: item.name }])"
        >
          <template #leading>
            <ThingThumb :name="item.name" :cover="item.cover" />
          </template>
          <span class="t-strong t-whole">{{ item.name }}</span>
          <span class="t-meta">
            <ThingPath v-if="item.path.length" :path="item.path" />
            <span v-else class="t-line">Top level</span>
          </span>
          <template v-if="item.id === current" #trailing>
            <ToneChip v-if="splitting" compact tone="brand">Split {{ splitHere }} here</ToneChip>
            <ToneChip v-else compact>here now</ToneChip>
          </template>
        </Row>
      </template>
      <template v-else>
        <Row
          v-for="row in recentShown"
          :key="`recent:${row.id}`"
          :disabled="closed(row.id)"
          @activate="pick(row.id, [...row.path, { id: row.id, name: row.name }])"
        >
          <template #leading>
            <ThingThumb :name="row.name" :cover="row.cover" />
          </template>
          <span class="t-strong t-whole">{{ row.name }}</span>
          <span class="t-meta">
            <ThingPath v-if="row.path.length" :path="row.path" />
            <span v-else class="t-line">Top level</span>
          </span>
          <template #trailing>
            <ToneChip v-if="row.id === current && splitting" compact tone="brand"
              >Split {{ splitHere }} here</ToneChip
            >
            <ToneChip v-else-if="row.id === current" compact>here now</ToneChip>
            <ToneChip v-else compact>recent</ToneChip>
          </template>
        </Row>
        <Row
          v-for="row in rows"
          :key="row.id"
          :indent="indentOf(row.depth)"
          :disabled="closed(row.id)"
          @activate="pick(row.id, [...row.path, { id: row.id, name: row.name }])"
        >
          <template #leading>
            <ThingThumb :name="row.name" :cover="row.cover" />
          </template>
          <span class="t-strong t-whole">{{ row.name }}</span>
          <template v-if="row.id === current" #trailing>
            <ToneChip v-if="splitting" compact tone="brand">Split {{ splitHere }} here</ToneChip>
            <ToneChip v-else compact>here now</ToneChip>
          </template>
        </Row>
      </template>
      <template v-if="!loading && !count && !loadFailure" #empty>
        {{
          searching
            ? 'Nothing else matches.'
            : 'Nothing holds things yet: search for any thing to put it inside.'
        }}
      </template>
    </ListSection>
    <Loading v-if="loading && !count" compact label="Looking…" />
  </div>
</template>

<style scoped>
.t-place-picker {
  display: grid;
  gap: 12px;
}
.t-place-picker__top {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 9px;
  background: var(--color-surface-2);
  color: var(--color-text-muted);
}
</style>
