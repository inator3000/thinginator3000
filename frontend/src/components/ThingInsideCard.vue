<script setup lang="ts">
import { computed } from 'vue'
import { NIcon } from 'naive-ui'
import { AddOutline } from '@vicons/ionicons5'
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
import type { ThingView } from '../lib/view'
import ThingRow from './ThingRow.vue'
import ThingTile from './ThingTile.vue'
import ViewToggle from './ViewToggle.vue'

// The Inside card: the Things directly inside that are not in a slot, as rows
// or cards, and a row that adds one.
const props = defineProps<{ thing: Thing; pager: CursorPager<ThingSummary> }>()
const emit = defineEmits<{ add: [] }>()
const view = defineModel<ThingView>('view', { required: true })

const children = computed(() => props.pager.items.value)
</script>

<template>
  <PageCard flush>
    <SectionHeader title="Inside" :hint="insideCountText(thing)" :flush="false" size="sm">
      <template v-if="children.length" #actions>
        <ViewToggle v-model="view" />
      </template>
    </SectionHeader>
    <template v-if="children.length && view === 'rows'">
      <ThingRow v-for="child in children" :key="child.id" :thing="child" />
    </template>
    <div v-else-if="children.length" class="t-inset">
      <div class="t-tiles">
        <ThingTile v-for="child in children" :key="child.id" :thing="child" />
      </div>
    </div>
    <div v-if="pager.loadError.value" class="t-inset">
      <InlineNotice tone="error">{{ pager.loadError.value }}</InlineNotice>
    </div>
    <AutoLoadMore :pager="pager" />
    <InteractiveRow last class="t-inside__add" @activate="emit('add')">
      <template #leading>
        <span class="t-inside__plus"
          ><n-icon :size="16"><AddOutline /></n-icon></span
        >
      </template>
      <span class="t-line t-brand">Add inside</span>
      <span v-if="!children.length && pager.loaded.value" class="t-meta">
        <span class="t-line">Nothing inside yet</span>
      </span>
    </InteractiveRow>
  </PageCard>
</template>

<style scoped>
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
