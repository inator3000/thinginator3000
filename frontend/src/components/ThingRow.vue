<script setup lang="ts">
import { computed, useSlots } from 'vue'
import { useRouter } from 'vue-router'
import { Icon, Row, ToneChip } from '@inator/ui-kit/v2'
import type { ThingSummary } from '../api/contracts'
import { useThingDrag } from '../lib/thingDrag'
import { insideText, STATUS_LABELS, thingSubtitle } from '../lib/things'
import ThingThumb from './ThingThumb.vue'
import ThingPath from './ThingPath.vue'

const props = withDefaults(
  defineProps<{
    thing: ThingSummary
    last?: boolean
    /** The second line: what it is, or where it lives. */
    meta?: 'sub' | 'path'
    /** A warning chip on the second line ("not a Memory module"). */
    flag?: string
    /** At the right edge, in place of how many are inside: what the list is sorted by. */
    figure?: string
    /** Nesting depth under a heading row (a slot's things under the slot). */
    indent?: number
    /** Can be dragged into a slot of the page's Thing, or out of one. */
    draggable?: boolean
    /** A line of its own under the meta: the Thing's note in a static list. */
    note?: string
    /**
     * One of a list to pick from (the Things page selecting): a ring at the
     * end, a check when picked. Left out, the row is not one to pick.
     */
    selected?: boolean
    /** A press is the page's (`press`), not the way to the Thing's page. */
    pickable?: boolean
  }>(),
  {
    last: false,
    meta: 'sub',
    flag: '',
    figure: '',
    indent: 0,
    draggable: false,
    note: '',
    selected: undefined,
    pickable: false,
  },
)
const emit = defineEmits<{ press: [event: MouseEvent] }>()
// The row's own buttons (a static list's ↑ ↓ ⋮), outside its link, as the kit's Row puts them.
defineSlots<{ actions?: () => unknown }>()
const slots = useSlots()
const router = useRouter()
const drag = useThingDrag()
// A photo dragged out of a row that is not draggable is the browser's own drag, not a Thing's.
function onDragStart(event: DragEvent) {
  if (props.draggable) drag?.start(event, props.thing, event.currentTarget as Element | null)
}
const away = computed(() => props.thing.status !== 'owned')
// Wanted is a wishlist: its chip says so, and only what is gone fades.
const gone = computed(() => props.thing.status === 'gone')
const sub = computed(() => thingSubtitle(props.thing))
// The path when asked for, or when there is nothing else to say.
const showsPath = computed(
  () => props.thing.path.length > 0 && (props.meta === 'path' || !sub.value),
)
const metaText = computed(() => (showsPath.value ? '' : sub.value))
function activate(event: MouseEvent) {
  if (props.pickable) emit('press', event)
  else void router.push(`/things/${props.thing.id}`)
}
</script>

<template>
  <Row
    class="t-thing-row"
    :indent="indent"
    :draggable="draggable || undefined"
    @dragstart="onDragStart"
    @dragend="drag?.end()"
    :selected="selected"
    @activate="activate"
  >
    <template #leading>
      <ThingThumb
        :name="thing.name"
        :place="thing.is_place"
        :cover="thing.cover"
        :dim="gone"
        class="t-row__thumb"
      />
    </template>
    <span class="t-line" :class="gone ? 't-muted' : 't-strong'">{{ thing.name }}</span>
    <span v-if="away || showsPath || metaText || flag || thing.asset_label" class="t-meta">
      <ToneChip v-if="away" :tone="thing.status === 'wanted' ? 'warning' : 'neutral'" compact>
        {{ STATUS_LABELS[thing.status].toLowerCase() }}
      </ToneChip>
      <ToneChip v-if="flag" tone="warning" compact>{{ flag }}</ToneChip>
      <span v-if="thing.asset_label" class="t-mono t-dim t-row__asset">{{
        thing.asset_label
      }}</span>
      <ThingPath v-if="showsPath" :path="thing.path" />
      <span v-else-if="metaText" class="t-line">{{ metaText }}</span>
    </span>
    <span v-if="note" class="t-line t-row__note">{{ note }}</span>
    <template #trailing>
      <span class="t-trail">
        <span v-if="figure" class="t-mono t-strong t-row__trailing t-row__total" :title="figure">{{
          figure
        }}</span>
        <span v-else-if="thing.children_count" class="t-mono t-muted t-row__trailing">
          {{ insideText(thing.children_count) }}
        </span>
        <Icon v-if="selected === undefined" name="forward" :size="16" class="t-dim" />
      </span>
    </template>
    <template v-if="slots.actions" #actions><slot name="actions" /></template>
  </Row>
</template>

<style scoped>
.t-row__note {
  color: var(--color-text-muted);
  font-size: 13px;
  font-style: italic;
}
</style>
