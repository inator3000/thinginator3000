<script setup lang="ts">
import { computed, ref } from 'vue'
import { AddOutline, EyeOffOutline, EyeOutline } from '@vicons/ionicons5'
import {
  AutoLoadMore,
  Card,
  CardContent,
  CardEmpty,
  CardHeader,
  CardRows,
  type CursorPager,
  InlineNotice,
  Row,
  RowTile,
} from '@inator/ui-kit/v2'
import type { Thing, ThingSummary } from '../api/contracts'
import { useEditMode } from '../lib/editMode'
import { type DraggedThing, dropZone, useThingDrag } from '../lib/thingDrag'
import { insideCountText } from '../lib/thingSpecs'
import { sortFigure, type StoredSort, type ThingView } from '../lib/view'
import SortControls from './SortControls.vue'
import ThingRow from './ThingRow.vue'
import ThingTile from './ThingTile.vue'
import ViewToggle from './ViewToggle.vue'

// The Inside card: the Things directly inside that are not in a slot, as rows
// or cards in the order picked, the gone ones behind a row at the end, and a
// row that adds one. The heading counts them all, gone ones too.
// The add row is edit mode's; the gone row shows either way. The view and
// sort it follows are the page's: their control is in its header unless a
// class's slots list Things above it, whose card has it then.
const edit = useEditMode()
const props = withDefaults(
  defineProps<{
    thing: Thing
    pager: CursorPager<ThingSummary>
    sort: StoredSort
    /** The gone Things inside, listed or not. */
    goneCount: number
    /** The page's view and sort control is in this card's header. */
    controls?: boolean
  }>(),
  { controls: true },
)
const emit = defineEmits<{
  add: []
  /** A Thing dragged here out of one of the slots: it stays inside, loose. */
  drop: [dragged: DraggedThing]
}>()
const view = defineModel<ThingView>('view', { required: true })
const showGone = defineModel<boolean>('showGone', { required: true })

// Inside takes a Thing dragged out of a slot; one loose already has nowhere
// else to go here. The card's outline says it can, stronger with the Thing over it.
const drag = useThingDrag()
const over = ref(false)
const takes = (dragged: DraggedThing) => edit.value && dragged.slotFieldId !== null
const targeted = computed(() => {
  const dragged = drag?.dragging.value
  return !!dragged && takes(dragged)
})
const zone = dropZone(drag, {
  zone: 'inside',
  takes,
  onOver: (isOver) => (over.value = isOver),
  onDrop: (dragged) => emit('drop', dragged),
})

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
  <Card :class="{ 't-inside--target': targeted, 't-inside--over': over }" v-bind="zone">
    <CardHeader
      title="Inside"
      :hint="targeted ? 'drop here to take it out of its slot' : insideCountText(thing)"
    >
      <template v-if="controls && children.length" #actions>
        <span class="t-list-controls">
          <SortControls v-if="sorted" :sort="sort" class="t-list-sort--inline" />
          <ViewToggle v-model="view" />
        </span>
      </template>
    </CardHeader>
    <!-- Too narrow for the heading's row: the sort gets one of its own. -->
    <div v-if="controls && children.length && sorted" class="t-list-sort--below">
      <SortControls :sort="sort" />
    </div>
    <CardRows v-if="children.length && view === 'rows'">
      <ThingRow
        v-for="child in children"
        :key="child.id"
        :thing="child"
        :figure="figure(child)"
        :draggable="edit"
      />
    </CardRows>
    <CardContent v-else-if="children.length">
      <div class="t-tiles">
        <ThingTile
          v-for="child in children"
          :key="child.id"
          :thing="child"
          :figure="figure(child)"
          :draggable="edit"
        />
      </div>
    </CardContent>
    <CardContent v-if="pager.loadError.value">
      <InlineNotice tone="error">{{ pager.loadError.value }}</InlineNotice>
    </CardContent>
    <AutoLoadMore :pager="pager" />
    <CardRows v-if="goneRow || edit">
      <Row v-if="goneRow" class="t-inside__gone" @activate="showGone = !showGone">
        <template #leading>
          <RowTile><EyeOffOutline v-if="showGone" /><EyeOutline v-else /></RowTile>
        </template>
        <span class="t-line t-muted">{{ goneText }}</span>
      </Row>
      <Row v-if="edit" class="t-inside__add" @activate="emit('add')">
        <template #leading>
          <RowTile dashed><AddOutline /></RowTile>
        </template>
        <span class="t-line t-brand">Add inside</span>
        <span v-if="!children.length && !goneCount && pager.loaded.value" class="t-meta">
          <span class="t-line">Nothing inside yet</span>
        </span>
      </Row>
    </CardRows>
    <CardEmpty
      v-else-if="!children.length && !goneCount && pager.loaded.value"
      :interactive="false"
    >
      Nothing inside yet
    </CardEmpty>
  </Card>
</template>

<style scoped>
.t-inside--target {
  outline: 1px dashed color-mix(in srgb, var(--color-brand) 55%, transparent);
  outline-offset: 2px;
}
.t-inside--over {
  outline: 2px solid var(--color-brand);
}
</style>
