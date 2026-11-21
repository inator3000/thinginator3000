<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardRows,
  EmptyState,
  Icon,
  IK_MOBILE_BREAKPOINT,
  InlineNotice,
  Loading,
  PageAction,
  PageHeader,
  PageShell,
  Row,
  useMediaQuery,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { PlaceNode, Thing } from '../../api/contracts'
import SubtitleLine from '../../components/SubtitleLine.vue'
import ThingThumb from '../../components/ThingThumb.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import { moneyText } from '../../lib/contentsValue'
import { nestedText } from '../../lib/things'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const router = useRouter()
const nodes = ref<PlaceNode[]>([])
const loading = ref(true)
const failure = ref('')
const adding = ref(false)
// A viewer of the workspace adds no place.
const canEdit = useSettingsStore().canEdit()
// A phone row has no room for the value after the counts: it gets a line.
const isPhone = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)

// The tree comes parents first, so a node's depth is its parent's plus one.
const rows = computed(() => {
  const depth = new Map<string, number>()
  return nodes.value.map((node) => {
    const level = node.parent_id ? (depth.get(node.parent_id) ?? 0) + 1 : 0
    depth.set(node.id, level)
    return { ...node, level }
  })
})
const topLevel = computed(() => rows.value.filter((row) => row.level === 0).length)

async function load() {
  loading.value = true
  failure.value = ''
  try {
    nodes.value = (await api.placeTree()).items
  } catch (error) {
    failure.value = requestFailureMessage(error, 'Places could not be loaded')
  } finally {
    loading.value = false
  }
}

function added(thing: Thing) {
  void router.push(`/things/${thing.id}`)
}

function countText(node: PlaceNode) {
  if (!node.descendants_count) return 'empty'
  if (node.descendants_count === node.children_count) return `${node.children_count} inside`
  return `${node.children_count} inside · ${nestedText(node.descendants_count)}`
}

onMounted(load)
</script>

<template>
  <PageShell>
    <PageHeader title="Places">
      <template #description>
        <SubtitleLine
          :text="nodes.length ? `${nodes.length} ${nodes.length === 1 ? 'place' : 'places'} · ${topLevel} top level` : ''"
        />
      </template>
      <template v-if="canEdit" #actions>
        <PageAction label="Add place" @click="adding = true">
          <template #icon><Icon name="add" /></template>
        </PageAction>
      </template>
    </PageHeader>

    <InlineNotice v-if="failure" tone="error">
      {{ failure }}
      <template #actions>
        <Button size="small" @click="load()">Try again</Button>
      </template>
    </InlineNotice>
    <Loading v-if="loading && !nodes.length" label="Loading places…" />
    <Card v-else-if="!nodes.length && !failure">
      <EmptyState
        title="No places yet"
        description="A room, a shelf, a box: anything that holds things. Places can hold places."
      >
        <template v-if="canEdit" #actions>
          <Button variant="primary" @click="adding = true">Add place</Button>
        </template>
      </EmptyState>
    </Card>
    <Card v-else>
      <CardRows>
        <Row
          v-for="(node, index) in rows"
          :key="node.id"
          :indent="node.level"
          class="t-place-row"
          :class="{ 't-place-row--top': node.level === 0 && index > 0 }"
          @activate="router.push(`/things/${node.id}`)"
        >
          <template #leading><ThingThumb :name="node.name" :cover="node.cover" place /></template>
          <span class="t-line" :class="node.level === 0 ? 't-strong' : ''">{{ node.name }}</span>
          <span class="t-meta"
            ><span class="t-line"
              >{{ countText(node)
              }}<template v-if="!isPhone && node.contents_value.total.length">
                ·
                <span class="t-num t-place-value">{{
                  moneyText(node.contents_value.total)
                }}</span></template
              ></span
            ></span
          >
          <span v-if="isPhone && node.contents_value.total.length" class="t-meta"
            ><span class="t-line t-num t-place-value">{{
              moneyText(node.contents_value.total)
            }}</span></span
          >
          <template #trailing>
            <Icon name="forward" :size="16" class="t-dim" />
          </template>
        </Row>
      </CardRows>
    </Card>

    <ThingFormModal
      v-model:show="adding"
      :initial="{ is_place: true }"
      @saved="added"
      @imported="load"
    />
  </PageShell>
</template>

<style scoped>
.t-place-value {
  font-weight: 500;
  color: inherit;
}
/* The kit draws no line between rows; one top-level place and what it holds
   is a group, so the next top-level row starts under a line. The line sits
   in a gap of its own, 6px clear of the rows above and below, so a hovered
   or selected row's underlay never touches it; the rows keep their height.
   The kit's underlay is the row's ::before, the line its ::after. */
.t-place-row--top {
  margin-top: 13px;
}
.t-place-row--top::after {
  position: absolute;
  top: -7px;
  right: var(--ik-row-underlay-inset, 0px);
  left: var(--ik-row-underlay-inset, 0px);
  height: 1px;
  background: var(--color-border);
  content: '';
  pointer-events: none;
}
</style>
