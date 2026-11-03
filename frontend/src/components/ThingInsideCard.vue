<script setup lang="ts">
import { computed } from 'vue'
import { NIcon } from 'naive-ui'
import { AddOutline, EyeOffOutline, EyeOutline } from '@vicons/ionicons5'
import {
  AutoLoadMore,
  InlineNotice,
  InteractiveRow,
  PageCard,
  SectionHeader,
  type CursorPager,
} from '@inator/ui-kit'
import type { Thing, ThingSummary } from '../api/contracts'
import { insideCountText } from '../lib/thingSpecs'
import { sortFigure, type StoredSort, type ThingView } from '../lib/view'
import SortControls from './SortControls.vue'
import ThingRow from './ThingRow.vue'
import ThingTile from './ThingTile.vue'
import ViewToggle from './ViewToggle.vue'

// The Inside card: the Things directly inside that are not in a slot, as rows
// or cards in the order picked, the gone ones behind a row at the end, and a
// row that adds one. The heading counts them all, gone ones too.
const props = defineProps<{
  thing: Thing
  pager: CursorPager<ThingSummary>
  sort: StoredSort
  /** The gone Things inside, listed or not. */
  goneCount: number
}>()
const emit = defineEmits<{ add: [] }>()
const view = defineModel<ThingView>('view', { required: true })
const showGone = defineModel<boolean>('showGone', { required: true })

const children = computed(() => props.pager.items.value)
const sorted = computed(() => children.value.length > 1)
const figure = (child: ThingSummary) => sortFigure(props.sort.field.value, child)
// At the end of the list: only once every page is in.
const goneRow = computed(
  () => props.goneCount > 0 && props.pager.loaded.value && !props.pager.hasMore.value,
)
const goneText = computed(() => (showGone.value ? 'Hide gone' : `Show ${props.goneCount} gone`))
</script>

<template>
  <PageCard flush>
    <SectionHeader title="Inside" :hint="insideCountText(thing)" :flush="false" size="sm">
      <template v-if="children.length" #actions>
        <span class="t-inside__controls">
          <SortControls v-if="sorted" :sort="sort" class="t-inside__sort--inline" />
          <ViewToggle v-model="view" />
        </span>
      </template>
    </SectionHeader>
    <!-- Too narrow for the heading's row: the sort gets one of its own. -->
    <div v-if="sorted" class="t-inside__sort--below">
      <SortControls :sort="sort" />
    </div>
    <template v-if="children.length && view === 'rows'">
      <ThingRow v-for="child in children" :key="child.id" :thing="child" :figure="figure(child)" />
    </template>
    <div v-else-if="children.length" class="t-inset">
      <div class="t-tiles">
        <ThingTile
          v-for="child in children"
          :key="child.id"
          :thing="child"
          :figure="figure(child)"
        />
      </div>
    </div>
    <div v-if="pager.loadError.value" class="t-inset">
      <InlineNotice tone="error">{{ pager.loadError.value }}</InlineNotice>
    </div>
    <AutoLoadMore :pager="pager" />
    <InteractiveRow v-if="goneRow" class="t-inside__gone" @activate="showGone = !showGone">
      <template #leading>
        <span class="t-inside__icon"
          ><n-icon :size="16"><EyeOffOutline v-if="showGone" /><EyeOutline v-else /></n-icon></span
        >
      </template>
      <span class="t-line t-muted">{{ goneText }}</span>
    </InteractiveRow>
    <InteractiveRow last class="t-inside__add" @activate="emit('add')">
      <template #leading>
        <span class="t-inside__plus"
          ><n-icon :size="16"><AddOutline /></n-icon></span
        >
      </template>
      <span class="t-line t-brand">Add inside</span>
      <span v-if="!children.length && !goneCount && pager.loaded.value" class="t-meta">
        <span class="t-line">Nothing inside yet</span>
      </span>
    </InteractiveRow>
  </PageCard>
</template>

<style scoped>
.t-inside__controls {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
}
.t-inside__sort--below {
  display: none;
  padding: 10px var(--inator-page-card-padding, 20px) 0;
}
@media (max-width: 1023px) {
  .t-inside__sort--inline {
    display: none;
  }
  .t-inside__sort--below {
    display: flex;
  }
}
.t-inside__icon {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  color: var(--color-text-muted);
}
.t-inside__plus {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px dashed var(--color-brand);
  border-radius: 9px;
  color: var(--color-brand);
}
</style>
